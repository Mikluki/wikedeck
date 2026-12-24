# ABOUTME: What every browser check shares: a data/ tree built into a temp site/ (and the one-file bundle) once per class, one headless Chromium, a fresh 1600 × 900 page per test, and any page or console error failing the test.
# ABOUTME: Entry point: subclass BrowserCase and name the tree in `data_root(root)` (the engine's tests: FixtureCase, the fixture; `wikedeck slides-fit`: the content repository's data/); `open(hash, base)` opens the viewer. Without Playwright the subclasses skip; VIEWER_BROWSER_TESTS=required makes that an error.
import os
import tempfile
import unittest
from pathlib import Path

from wikedeck import build

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

INSTALL = ("Playwright comes with wikedeck's `browser` extra (`just install` in wikedeck); its browser once with "
           "`uvx --from playwright==<the pin in wikedeck's pyproject.toml> playwright install chromium-headless-shell`")
# Set by `just test-all`: the suite must run, so a missing Playwright or browser fails it instead of skipping it.
_REQUIRED = os.environ.get("VIEWER_BROWSER_TESTS") == "required"


@unittest.skipIf(sync_playwright is None and not _REQUIRED, f"Playwright is not installed ({INSTALL})")
class BrowserCase(unittest.TestCase):
    """Builds `data_root` into a temp site/ (and the bundle) once, then opens pages in one headless browser."""

    @classmethod
    def data_root(cls, root: Path) -> Path:
        """The data/ tree this class's tests open; `root` is a temp folder it may write that tree under."""
        raise NotImplementedError(f"{cls.__name__} names the data/ tree it opens in data_root()")

    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise RuntimeError(f"VIEWER_BROWSER_TESTS=required but Playwright is not installed ({INSTALL})")
        cls.folder = tempfile.TemporaryDirectory()
        root = Path(cls.folder.name)
        cls.graph, errors = build.build(cls.data_root(root))
        assert not errors, list(errors)
        cls.site = root / build.SITE_DIR
        build.Write.site(cls.graph, cls.site)
        cls.bundle = build.Write.bundle(cls.site, root / build.DIST_DIR)
        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch()
        except PlaywrightError as error:
            cls.playwright.stop()
            cls.folder.cleanup()
            problem = f"no browser for this Playwright ({INSTALL}): {str(error).splitlines()[0]}"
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
