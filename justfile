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

# Needs headless Chromium once: uv run --with playwright playwright install chromium-headless-shell
# (or pin a Playwright whose browser is installed, e.g. --with playwright==1.64.0).
[doc('do the build and the viewer tests pass? (headless Chromium)')]
[group('gate')]
test-all:
    PYTHONPATH=tools uv run --with playwright python -m unittest discover -s tests

[doc('is refs.bib well formed? args: KEY... to limit, --online to compare with Crossref and arXiv (network)')]
[group('gate')]
refs *args:
    tools/check_refs.py "$@"
