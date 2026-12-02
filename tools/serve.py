#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
# ABOUTME: Serves the wiki viewer (site/) on 127.0.0.1 and rebuilds data/ into graph.json on every load of it.
# ABOUTME: Entry point: `tools/serve.py [what]` (free port, opens the browser on `what`: a page id, its file, `id#heading-slug`, or a hash), `--port N`, `--no-browser`.
"""Serve the viewer and rebuild on reload.

`tools/serve.py berkeley-pass` opens that page, `tools/serve.py berkeley-pass#the-single-chip`
that heading, and a file path such as data/pages/reference/berkeley-pass.md works the same (the
file's stem is the id). Anything with an `=` in it is a URL hash passed through:
`tools/serve.py 'p=berkeley-pass&h=the-single-chip'`. No argument opens the index.

Every request for data/graph.js or data/graph.json runs the build first, so editing a page
file and refreshing the browser shows the change. A build error does not stop the server:
graph.js then sets `window.GRAPH_ERRORS` and keeps the last good graph, and the viewer
shows the errors over it.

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
import traceback
import webbrowser

import build

SITE = build.SITE
GRAPH_ROUTES = ("/data/graph.js", "/data/graph.json")

# Builds write site/data/; two reloads at once must not interleave their writes.
BUILD_LOCK = threading.Lock()


def rebuild() -> tuple[dict | None, list[str]]:
    """Run the build; on success write site/data/ and return the graph, else the errors."""
    with BUILD_LOCK:
        try:
            graph, errors = build.build()
        except Exception:  # a crash in the build is reported like any other build error
            return None, ["build crashed:", *traceback.format_exc().splitlines()]
        if errors:
            return None, list(errors)
        build.Write.site(graph)
        return graph, []


def last_good() -> dict | None:
    path = SITE / "data" / "graph.json"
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
    parser = argparse.ArgumentParser(description="Serve the wiki viewer; rebuild on every reload.")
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
