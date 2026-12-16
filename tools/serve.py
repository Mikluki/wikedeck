#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
# ABOUTME: Serves the viewer (site/) on 127.0.0.1 and rebuilds data/ into graph.json on every load of it.
# ABOUTME: Entry point: `tools/serve.py [what]` (free port, opens the browser on `what`: a page id, its file, `id#heading-slug`, or a hash), `--port N`, `--no-browser`.
"""Serve the viewer and rebuild on reload.

`tools/serve.py berkeley-pass` opens that page, `tools/serve.py berkeley-pass#the-single-chip`
that heading, and a file path such as data/pages/reference/berkeley-pass.md works the same (the
file's stem is the id). Anything with an `=` in it is a URL hash passed through:
`tools/serve.py 'p=berkeley-pass&h=the-single-chip'`. No argument opens the index.

Every request for data/graph.js or data/graph.json runs the build first, so editing a page
file and refreshing the browser shows the change. The build runs as build.py in a fresh Python
process each time, so an edit to the build code itself (build.py or a module it imports) also
shows on the next reload; importing it once and reloading the module in place would miss the
modules it imports and keep their module-level state. The fresh process costs some tens of
milliseconds per reload. A build error, a crash of the build, or a build.py that does not even
parse does not stop the server: graph.js then sets `window.GRAPH_ERRORS` and keeps the last
good graph, and the viewer shows the errors over it.

Binds 127.0.0.1 and serves GET only, so nothing on the network can reach it.
"""

import argparse
import functools
import http.server
import json
import pathlib
import shutil
import socketserver
import subprocess
import sys
import threading
import webbrowser

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
GRAPH_ROUTES = ("/data/graph.js", "/data/graph.json")

# Builds write site/data/; two reloads at once must not interleave their writes.
BUILD_LOCK = threading.Lock()


def rebuild(root: pathlib.Path = ROOT) -> tuple[dict | None, list[str]]:
    """Run root's tools/build.py as on disk now; on success it writes site/data/ and this returns the graph, else the errors."""
    with BUILD_LOCK:
        run = subprocess.run([sys.executable, str(root / "tools" / "build.py")], capture_output=True, text=True)
        if run.returncode == 0:
            graph = last_good(root / "site")
            return (graph, []) if graph is not None else (None, ["the build passed but wrote no readable site/data/graph.json"])
        lines = run.stderr.splitlines()
        errors = [line.removeprefix("error: ") for line in lines if line.startswith("error: ")]
        # No error lines: build.py crashed or does not parse, and stderr is its traceback.
        return None, errors or ["build crashed:", *lines]


def last_good(site_root: pathlib.Path = SITE) -> dict | None:
    path = site_root / "data" / "graph.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def hash_for(what: str, graph: dict | None) -> str:
    """The URL hash that opens `what`: a hash as given, or a page id (or its file), with an optional #heading-slug."""
    text = what.lstrip("#")
    if "=" in text:
        return text
    target, _, heading = text.partition("#")
    stem = pathlib.Path(target).stem
    if graph is not None and not any(page["id"] == stem for page in graph["pages"]):
        raise SystemExit(f"{what!r} is no page id (the index lists them; ids are the file names under data/pages/)")
    return "p=" + stem + ("&h=" + heading if heading else "")


def open_browser(url: str) -> None:
    """Open `url` detached: a browser started here must not log into this terminal for as long as it lives."""
    xdg_open = shutil.which("xdg-open")
    if xdg_open is None:
        webbrowser.open(url)
        return
    subprocess.Popen([xdg_open, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


class Handler(http.server.SimpleHTTPRequestHandler):
    """Serves site/, with the two graph files built on demand."""

    def do_GET(self):
        route = self.path.split("?", 1)[0].split("#", 1)[0]
        if route in GRAPH_ROUTES:
            return self.send_graph(route)
        return super().do_GET()

    def send_graph(self, route: str):
        graph, errors = rebuild()
        if errors:
            print(f"build failed: {len(errors)} error(s)", file=sys.stderr)
            for err in errors:
                print(f"  {err}", file=sys.stderr)
            graph = last_good()
        else:
            counts = graph["meta"]["counts"]
            print("built: " + ", ".join(f"{count} {name}" for name, count in counts.items()), flush=True)
        if route.endswith(".json"):
            body = json.dumps(graph if not errors else {"errors": errors, "graph": graph}, ensure_ascii=False)
            return self.send_bytes(body.encode(), "application/json; charset=utf-8", 500 if errors else 200)
        text = f"window.GRAPH = {json.dumps(graph, ensure_ascii=False)};\n"
        text += f"window.GRAPH_ERRORS = {json.dumps(errors, ensure_ascii=False)};\n"
        return self.send_bytes(text.encode(), "text/javascript; charset=utf-8")

    def send_bytes(self, body: bytes, content_type: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        # Every response, static files too: a reload must pick up an edited script or stylesheet.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        pass  # the build line per reload is the useful output


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve the viewer; rebuild on every reload.")
    parser.add_argument("--port", type=int, default=0, help="port (default: pick a free one)")
    parser.add_argument("--no-browser", action="store_true", help="print the URL, open nothing")
    parser.add_argument("what", nargs="?", help="what to open: a page id, its .md file, id#heading-slug, or a URL hash such as 'p=berkeley-pass&h=the-single-chip'")
    args = parser.parse_args()

    graph, errors = rebuild()
    if errors:
        print(f"first build failed ({len(errors)} error(s)); serving anyway, the page shows them", file=sys.stderr)
    opening = hash_for(args.what, graph or last_good()) if args.what else ""

    handler = functools.partial(Handler, directory=str(SITE))
    with Server(("127.0.0.1", args.port), handler) as httpd:
        url = f"http://127.0.0.1:{httpd.server_address[1]}/" + ("#" + opening if opening else "")
        if graph:
            counts = graph["meta"]["counts"]
            print(", ".join(f"{count} {name}" for name, count in counts.items()))
        print(f"serving {SITE}")
        print(f"{url}   (Ctrl-C to stop)", flush=True)
        if not args.no_browser:
            threading.Timer(0.2, open_browser, [url]).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
