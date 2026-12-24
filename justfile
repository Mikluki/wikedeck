# wikedeck, the engine: install it, test it. A content repository's own justfile runs `wikedeck <command>` on its data/.
# `just --list` is the index; the README covers writing pages.

set positional-arguments

# ==== SETUP ====

# Editable: the `wikedeck` command runs this checkout as it is on disk, so every content repository sees an engine edit
# at once (and `wikedeck serve` on its next reload). The `browser` extra brings Playwright, which slides-fit needs.
[doc('put `wikedeck` on PATH, running this checkout (with Playwright for slides-fit)')]
[group('setup')]
install:
    uv tool install --force --editable '.[browser]'

# ==== GATE ====

[doc('do the build tests pass? (browser tests skip)')]
[group('gate')]
test:
    uv run python -m unittest discover -s tests

# VIEWER_BROWSER_TESTS=required makes a missing Playwright or browser an error, never a silent skip. pytest and
# pytest-xdist are pinned, and run the suite in parallel. Worker preset for the target CPU, an Intel Core Ultra 9 185H:
# six workers, one per performance core. Tests are dealt out one by one (worksteal: an idle worker takes queued tests
# from a busy one), not by class, so each worker builds its own copy of a class's site and browser; every copy lives
# in its own temp dir. On another machine pass `-n <its performance cores>`; `-n0` runs serially, for debugging.
# -p no:cacheprovider keeps pytest from writing .pytest_cache/ into the repo.
[doc('do the build and the viewer tests pass? (headless Chromium, six workers; fails if the browser suite cannot run; extra arguments go to pytest)')]
[group('gate')]
test-all *args:
    VIEWER_BROWSER_TESTS=required uv run --extra browser --with pytest==9.2.0 --with pytest-xdist==3.9.0 python -m pytest -q -p no:cacheprovider -n 6 --dist worksteal tests "$@"
