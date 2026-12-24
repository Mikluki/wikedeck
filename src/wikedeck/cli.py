# ABOUTME: The `wikedeck` command: one subcommand per job on a content repository (build, check, bundle, serve, refs, slides-fit), run in it or with --content-root.
# ABOUTME: Entry point: main(), the console script pyproject.toml names; each subcommand hands its arguments to its module's main().
import importlib
import sys

# Subcommand: (its module, the arguments it puts before the user's, what it does). A module is imported only when its
# subcommand runs, so `wikedeck check` never imports Playwright.
COMMANDS = {
    "build": ("wikedeck.build", [], "check data/ and write site/ for the viewer"),
    "check": ("wikedeck.build", ["--check"], "does every page, link, figure and ref pass the build? (writes nothing)"),
    "bundle": ("wikedeck.build", ["--bundle"], "build, plus dist/deck.html: the deck and its pages in one shareable file"),
    "serve": ("wikedeck.serve", [], "open the viewer in a browser, rebuilt on every reload; what: id, id#heading or .md path"),
    "refs": ("wikedeck.check_refs", [], "is refs.bib well formed? KEY... to limit, --online to compare with Crossref and arXiv"),
    "slides-fit": ("wikedeck.slides_fit", [], "does every slide fit the 16:9 canvas, and every deck label its block? page ids to limit"),
}


def usage() -> str:
    width = max(len(command) for command in COMMANDS)
    lines = [f"  {command:<{width}}  {about}" for command, (_, _, about) in COMMANDS.items()]
    return "usage: wikedeck <command> [arguments]   (in a content repository, or with --content-root PATH)\n\n" + "\n".join(lines)


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(usage(), file=sys.stderr if len(sys.argv) >= 2 and sys.argv[1] not in ("-h", "--help") else sys.stdout)
        return 0 if len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help") else 2
    module_name, leading_arguments, _ = COMMANDS[sys.argv[1]]
    return importlib.import_module(module_name).main(leading_arguments + sys.argv[2:])


if __name__ == "__main__":
    sys.exit(main())
