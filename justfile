# wiki-research: build, check and serve the wiki in data/.
# `just --list` is the index; the README covers writing pages.

set positional-arguments

# ==== BUILD ====

[doc('check data/ and write site/data/ for the viewer')]
[group('build')]
build:
    tools/build.py

[doc('build, plus dist/wiki.html: the whole wiki in one shareable file')]
[group('build')]
bundle:
    tools/build.py --bundle

# ==== RUN ====

# serve.py binds 127.0.0.1 and answers GET only; a failed rebuild keeps the last good
# build on screen and lists the errors over it.
[doc('open the wiki in a browser, rebuilt on every reload; page: id, id#heading or .md path')]
[group('run')]
serve page='':
    tools/serve.py {{page}}

# ==== GATE ====

[doc('does every page, link, figure and ref pass the build? (writes nothing)')]
[group('gate')]
check:
    tools/build.py --check

[doc('do the build tests pass? (browser tests skip)')]
[group('gate')]
test:
    PYTHONPATH=tools python3 -m unittest discover -s tests

# Playwright is pinned: each release drives only its own Chromium build, and an unpinned `--with playwright`
# takes the newest, whose browser may not be installed. 1.64.0 is the version the suite is known to pass with.
# WIKI_BROWSER_TESTS=required makes a missing Playwright or browser an error, never a silent skip. After moving
# the pin, install its browser once: uv run --with playwright==<pin> playwright install chromium-headless-shell
[doc('do the build and the viewer tests pass? (headless Chromium; fails if the browser suite cannot run)')]
[group('gate')]
test-all:
    WIKI_BROWSER_TESTS=required PYTHONPATH=tools uv run --with playwright==1.64.0 python -m unittest discover -s tests

# The real wiki's slides on the canvas (tests/test_slides_fit.py), with the browser test-all pins; a failure names
# the page file and the slide. Page ids limit it to those pages.
[doc('does every slide fit the 16:9 canvas, and every deck label its block? args: page ids to limit (headless Chromium)')]
[group('gate')]
slides-fit *pages:
    WIKI_BROWSER_TESTS=required WIKI_SLIDES_FIT_PAGES="$*" PYTHONPATH=tools uv run --with playwright==1.64.0 python -m unittest discover -s tests -p test_slides_fit.py

[doc('is refs.bib well formed? args: KEY... to limit, --online to compare with Crossref and arXiv (network)')]
[group('gate')]
refs *args:
    tools/check_refs.py "$@"
