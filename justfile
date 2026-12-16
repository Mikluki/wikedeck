# The deck and its pages: build, check and serve what data/ holds.
# `just --list` is the index; the README covers writing pages.

set positional-arguments

# ==== BUILD ====

[doc('check data/ and write site/data/ for the viewer')]
[group('build')]
build:
    tools/build.py

[doc('build, plus dist/deck.html: the deck and its pages in one shareable file')]
[group('build')]
bundle:
    tools/build.py --bundle

# ==== RUN ====

# serve.py binds 127.0.0.1 and answers GET only; a failed rebuild keeps the last good
# build on screen and lists the errors over it.
[doc('open the viewer in a browser, rebuilt on every reload; page: id, id#heading or .md path')]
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
# VIEWER_BROWSER_TESTS=required makes a missing Playwright or browser an error, never a silent skip. After moving
# the pin, install its browser once: uv run --with playwright==<pin> playwright install chromium-headless-shell
# pytest and pytest-xdist are pinned too, and run the suite in parallel. Worker preset for the target CPU, an Intel
# Core Ultra 9 185H: six workers, one per performance core. Tests are dealt out one by one (worksteal: an idle
# worker takes queued tests from a busy one), not by class, so each worker builds its own copy of a class's site
# and browser; every copy lives in its own temp dir. On another machine pass `-n <its performance cores>`; `-n0`
# runs serially, for debugging. -p no:cacheprovider keeps pytest from writing .pytest_cache/ into the repo.
[doc('do the build and the viewer tests pass? (headless Chromium, six workers; fails if the browser suite cannot run; extra arguments go to pytest)')]
[group('gate')]
test-all *args:
    VIEWER_BROWSER_TESTS=required PYTHONPATH=tools uv run --with playwright==1.64.0 --with pytest==9.2.0 --with pytest-xdist==3.9.0 python -m pytest -q -p no:cacheprovider -n 6 --dist worksteal tests "$@"

# The real deck's slides on the canvas (tests/test_slides_fit.py), with the browser test-all pins; a failure names
# the page file and the slide. Page ids limit it to those pages.
[doc('does every slide fit the 16:9 canvas, and every deck label its block? args: page ids to limit (headless Chromium)')]
[group('gate')]
slides-fit *pages:
    VIEWER_BROWSER_TESTS=required SLIDES_FIT_PAGES="$*" PYTHONPATH=tools uv run --with playwright==1.64.0 python -m unittest discover -s tests -p test_slides_fit.py

[doc('is refs.bib well formed? args: KEY... to limit, --online to compare with Crossref and arXiv (network)')]
[group('gate')]
refs *args:
    tools/check_refs.py "$@"
