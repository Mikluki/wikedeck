# ABOUTME: The fit check of the real wiki (data/, not the fixture: it checks the content): every slide of every page, presented on the 16:9 canvas, must fit it (no text pushed past its foot or edge, no figure or demo squeezed below its floor, no table, formula or code scrolling sideways, a strip that is not cut), and every label of every diagram of the deck must fit its block. A failure names the page and the slide.
# ABOUTME: Entry point: `just slides-fit` (this check alone; `just slides-fit device rooftop-basis` limits it to those pages) or `just test-all` (with the rest of the browser suite).
import os
import unittest
from pathlib import Path

import build
from browser_case import BrowserCase

# `just slides-fit <page id>...` passes the page ids here; none: every page.
_PAGES = os.environ.get("WIKI_SLIDES_FIT_PAGES", "").split()

# What does not fit on the slide on the canvas, as sentences; none when it fits.
_SLIDE_OVERFLOW = """() => {
  const canvas = document.querySelector('#present .present-canvas');
  const body = canvas.querySelector('.slide-body');
  const found = [];
  const over = body.scrollHeight - body.clientHeight;
  if (over > 1) found.push('its content is ' + over + ' px taller than the slide (text, or a figure or demo kept at its floor)');
  const wide = body.scrollWidth - body.clientWidth;
  if (wide > 1) found.push('its content is ' + wide + ' px wider than the slide');
  for (const box of body.querySelectorAll('.table-wrap, .math-display, pre')) {
    if (box.scrollWidth > box.clientWidth + 1) found.push((box.matches('.table-wrap') ? 'a table' : box.matches('pre') ? 'a code block' : 'a formula')
      + ' scrolls sideways by ' + (box.scrollWidth - box.clientWidth) + ' px');
  }
  const strip = canvas.querySelector('.present-strip');
  if (strip && strip.scrollWidth > strip.clientWidth + 1) found.push('the strip over it is cut by ' + (strip.scrollWidth - strip.clientWidth) + ' px');
  return found;
}"""

# Each block of the diagram on the canvas whose label is wider than its box.
_LABEL_OVERFLOW = """() => Array.from(document.querySelectorAll('#present .deck-block')).flatMap((block) => {
  const box = block.querySelector('.deck-block-box').getBBox();
  const label = block.querySelector('.deck-block-label').getBBox();
  return label.width > box.width - 8 || label.height > box.height - 8
    ? ['block "' + block.getAttribute('aria-label') + '": its label is ' + Math.round(label.width) + ' px wide in a box of ' + Math.round(box.width)] : [];
})"""


class SlidesFit(BrowserCase):
    """The real wiki's slides and diagrams, each on the canvas."""

    @classmethod
    def data_root(cls, root: Path) -> Path:
        return build.DATA

    def show(self, route):
        """Present `route` (page, slide) and wait until its canvas has settled."""
        self.page.evaluate("(route) => WIKI.frame.go(route)", route)
        self.page.wait_for_function("(route) => { const canvas = document.querySelector('#present .present-canvas');"
                                    " return canvas.dataset.settled && WIKI.frame.route.page === route.page && canvas.dataset.slide === String(route.slide); }",
                                    arg=route)

    def test_every_slide_and_every_diagram_fits_the_canvas(self):
        self.open()
        problems, slide_count = [], 0
        for page in self.graph["pages"]:
            if _PAGES and page["id"] not in _PAGES:
                continue
            for number in range(1, len(page["slides"]) + 1):
                self.show({"page": page["id"], "slide": number})
                slide_count += 1
                problems += [f"{page['source']} slide {number}: {problem}" for problem in self.page.evaluate(_SLIDE_OVERFLOW)]
        diagram_pages = [page_id for page_id in self.page.evaluate("WIKI.deck.path.filter((stop) => stop.slide === 'diagram').map((stop) => stop.page)")
                         if not _PAGES or page_id in _PAGES]
        for page_id in diagram_pages:
            self.show({"page": page_id, "slide": "diagram"})
            problems += [f"data/deck.toml, the diagram of {page_id!r}: {problem}" for problem in self.page.evaluate(_LABEL_OVERFLOW)]
        print(f"\nslides-fit: {slide_count} slide(s) and {len(diagram_pages)} diagram(s) checked; {len(problems)} do(es) not fit")
        self.assertEqual(problems, [], "\nOn the 1600 × 900 canvas these do not fit:\n" + "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
