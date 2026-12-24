# ABOUTME: The engine's browser tests open the fixture: BrowserCase with the fixture's data/ tree as its default.
# ABOUTME: Entry point: subclass FixtureCase; override `data_root(root)` to open a variant of the fixture.
from pathlib import Path

from site_fixture import write_data
from wikedeck.browser_case import BrowserCase


class FixtureCase(BrowserCase):
    @classmethod
    def data_root(cls, root: Path) -> Path:
        """The fixture, written under `root`."""
        return write_data(root)
