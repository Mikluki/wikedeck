# ABOUTME: What every browser test shares: a data/ tree built into a temp copy of site/ (and the one-file bundle) once per class, one headless Chromium, a fresh 1600 × 900 page per test, and any page or console error failing the test.
# ABOUTME: Entry point: subclass BrowserCase; `data_root(root)` names the tree to build (the fixture by default); `open(hash, base)` opens the viewer. Under plain `just test` (no Playwright) the subclasses skip; `just test-all` makes that an error.
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import build
from site_fixture import write_data

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

_INSTALL = "uv run --with playwright==<the justfile's pin> playwright install chromium-headless-shell"
# Set by `just test-all`: the suite must run, so a missing Playwright or browser fails it instead of skipping it.
_REQUIRED = os.environ.get("VIEWER_BROWSER_TESTS") == "required"
_SITE_PARTS = ("index.html", "style", "app", "vendor")


@unittest.skipIf(sync_playwright is None and not _REQUIRED, f"Playwright is not installed; run `just test-all` ({_INSTALL})")
class BrowserCase(unittest.TestCase):
    """Builds `data_root` into a copy of site/ (and the bundle) once, then opens pages in one headless browser."""

    @classmethod
    def data_root(cls, root: Path) -> Path:
        """The data/ tree this class's tests open: the fixture, written under `root`."""
        return write_data(root)

    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise RuntimeError(f"VIEWER_BROWSER_TESTS=required but Playwright is not installed ({_INSTALL})")
        cls.folder = tempfile.TemporaryDirectory()
        root = Path(cls.folder.name)
        cls.graph, errors = build.build(cls.data_root(root))
        assert not errors, list(errors)
        cls.site = root / "site"
        cls.site.mkdir()
        for part in _SITE_PARTS:
            source = build.SITE / part
            (shutil.copytree if source.is_dir() else shutil.copyfile)(source, cls.site / part)
        build.Write.site(cls.graph, cls.site)
        cls.bundle = build.Write.bundle(cls.site, root / "dist")
        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch()
        except PlaywrightError as error:
            cls.playwright.stop()
            cls.folder.cleanup()
            problem = f"no browser for this Playwright ({_INSTALL}): {str(error).splitlines()[0]}"
            if _REQUIRED:
                raise RuntimeError("VIEWER_BROWSER_TESTS=required but " + problem) from error
            raise unittest.SkipTest(problem)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.folder.cleanup()

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 1600, "height": 900})
        self.page = self.context.new_page()
        self.problems = []
        self.page.on("pageerror", lambda error: self.problems.append(str(error)))
        self.page.on("console", lambda message: message.type == "error" and self.problems.append(message.text))

    def tearDown(self):
        self.context.close()
        self.assertEqual(self.problems, [])

    def open(self, hash_text="", base=None):
        self.page.goto((base or (self.site / "index.html")).as_uri() + ("#" + hash_text if hash_text else ""))
        self.page.wait_for_selector("#page > *")
        self.page.wait_for_timeout(150)
