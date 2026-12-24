# ABOUTME: The fit check of a content repository's deck (its data/, not the fixture: it checks the content): every formula of every page must render (KaTeX), and every slide of every page, presented on the 16:9 canvas, must fit it (no text pushed past its foot or edge, no figure or demo squeezed below its floor, no table or code scrolling sideways, no formula wider than the slide, no scroller anywhere on it, a status line that is not cut), and every label of every diagram of the deck must fit its block, every quantity its arrow, every row caption its row and every group's name its frame, and the diagram the canvas. A failure names the page and the slide.
# ABOUTME: Entry point: `wikedeck slides-fit` in the content repository (`wikedeck slides-fit device rooftop-basis` limits it to those pages); needs Playwright and its browser, and a skip is a failure.
import argparse
import sys
import unittest
from pathlib import Path

from wikedeck import browser_case, build

# What does not fit on the slide on the canvas, as sentences; none when it fits.
_SLIDE_OVERFLOW = """() => {
  const canvas = document.querySelector('#present .present-canvas');
  const body = canvas.querySelector('.slide-body');
  const found = [];
  const over = body.scrollHeight - body.clientHeight;
  if (over > 1) found.push('its content is ' + over + ' px taller than the slide (text, or a figure or demo kept at its floor)');
  const wide = body.scrollWidth - body.clientWidth;
  if (wide > 1) found.push('its content is ' + wide + ' px wider than the slide');
  for (const box of body.querySelectorAll('.table-wrap, pre')) {
    if (box.scrollWidth > box.clientWidth + 1) found.push((box.matches('.table-wrap') ? 'a table' : 'a code block')
      + ' scrolls sideways by ' + (box.scrollWidth - box.clientWidth) + ' px');
  }
  for (const formula of body.querySelectorAll('.math-display')) {
    const katex = formula.querySelector('.katex-display > .katex') || formula;
    const wider = Math.ceil(katex.scrollWidth - body.clientWidth);
    if (wider > 1) found.push('a formula is ' + wider + ' px wider than the slide: ' + (formula.querySelector('annotation') || formula).textContent.slice(0, 80));
  }
  for (const box of body.querySelectorAll('*')) {
    const style = getComputedStyle(box);
    const across = /auto|scroll/.test(style.overflowX) && box.scrollWidth > box.clientWidth + 1;
    const down = /auto|scroll/.test(style.overflowY) && box.scrollHeight > box.clientHeight + 1;
    if (across || down) found.push('a scroller shows ' + (across ? 'across' : 'down') + ' in ' + box.tagName.toLowerCase() + '.' + Array.from(box.classList).join('.'));
  }
  const status = canvas.querySelector('.present-status');
  if (status && status.scrollWidth > status.clientWidth + 1) found.push('the status line under it is cut by ' + (status.scrollWidth - status.clientWidth) + ' px');
  return found;
}"""

# What does not fit on the diagram on the canvas: a block's label wider or taller than its box, a quantity on an
# arrow or a row's caption wider than its room, the diagram taller than the canvas leaves it.
_LABEL_OVERFLOW = """() => {
  const found = Array.from(document.querySelectorAll('#present .deck-block:not(.shows)')).flatMap((block) => {
    const box = block.querySelector('.deck-block-box').getBBox();
    const label = block.querySelector('.deck-block-label').getBBox();
    return label.width > box.width - 8 || label.height > box.height - 8
      ? ['block "' + block.getAttribute('aria-label') + '": its label is ' + Math.round(label.width) + ' × ' + Math.round(label.height)
         + ' px in a box of ' + Math.round(box.width) + ' × ' + Math.round(box.height)] : [];
  });
  for (const room of document.querySelectorAll('#present .deck-diagram foreignObject')) {
    const content = room.firstElementChild;
    if (content.scrollWidth > room.width.baseVal.value + 1) {
      const what = content.matches('.deck-carries') ? 'the quantity "' : content.matches('.deck-shows') ? 'the equation "' : 'the row caption "';
      found.push(what + content.textContent + '" is ' + content.scrollWidth + ' px wide in a room of ' + Math.round(room.width.baseVal.value));
    }
  }
  for (const group of document.querySelectorAll('#present .deck-group')) {
    const frame = group.querySelector('.deck-group-frame').getBBox(), name = group.querySelector('.deck-group-name').getBBox();
    if (name.x + name.width > frame.x + frame.width - 8) found.push('the group name "' + group.getAttribute('aria-label') + '" is wider than its frame');
  }
  const diagram = document.querySelector('#present .deck-diagram');
  const shown = diagram.getBoundingClientRect().height, drawn = diagram.viewBox.baseVal.height * diagram.getBoundingClientRect().width / 1600;
  if (drawn > shown + 1) found.push('the diagram is ' + Math.round(drawn) + ' px tall where the canvas leaves ' + Math.round(shown));
  return found;
}"""


class SlidesFit(browser_case.BrowserCase):
    """A content repository's slides and diagrams, each on the canvas."""

    # Set by main(): the content repository, and the page ids to limit the check to (none: every page).
    content_root: Path
    page_ids: list[str] = []

    @classmethod
    def data_root(cls, root: Path) -> Path:
        return cls.content_root / build.DATA_DIR

    def show(self, route):
        """Present `route` (page, slide) and wait until its canvas has settled."""
        self.page.evaluate("(route) => VIEWER.frame.go(route)", route)
        self.page.wait_for_function("(route) => { const canvas = document.querySelector('#present .present-canvas');"
                                    " return canvas.dataset.settled && VIEWER.frame.route.page === route.page && canvas.dataset.slide === String(route.slide); }",
                                    arg=route)

    def test_every_slide_and_every_diagram_fits_the_canvas(self):
        self.open()
        problems, slide_count = [], 0
        for page in self.graph["pages"]:
            if self.page_ids and page["id"] not in self.page_ids:
                continue
            for number in range(1, len(page["slides"]) + 1):
                self.show({"page": page["id"], "slide": number})
                slide_count += 1
                problems += [f"{page['source']} slide {number}: {problem}" for problem in self.page.evaluate(_SLIDE_OVERFLOW)]
        diagram_pages = [page_id for page_id in self.page.evaluate("VIEWER.deck.path.filter((stop) => stop.slide === 'diagram' && !stop.lit).map((stop) => stop.page)")
                         if not self.page_ids or page_id in self.page_ids]
        for page_id in diagram_pages:
            self.show({"page": page_id, "slide": "diagram"})
            problems += [f"data/deck.toml, the diagram of {page_id!r}: {problem}" for problem in self.page.evaluate(_LABEL_OVERFLOW)]
        print(f"\nslides-fit: {slide_count} slide(s) and {len(diagram_pages)} diagram(s) checked; {len(problems)} do(es) not fit")
        self.assertEqual(problems, [], "\nOn the 1600 × 900 canvas these do not fit:\n" + "\n".join(problems))

    def test_every_formula_of_every_page_renders(self):
        """Every `$…$` and `$$…$$` of every page (its head, slides, reference part and, on the deck's first page, the
        diagrams) through KaTeX as the viewer sets it: a formula it rejects is named with its file, line and TeX."""
        self.open()
        problems = []
        for page in self.graph["pages"]:
            if self.page_ids and page["id"] not in self.page_ids:
                continue
            self.page.evaluate("(pageId) => VIEWER.frame.go({ page: pageId })", page["id"])
            self.page.wait_for_function("(pageId) => document.getElementById('page').dataset.page === pageId", arg=page["id"])
            source = (self.content_root / page["source"]).read_text(encoding="utf-8").split("\n")
            for tex, message in self.page.evaluate("Array.from(document.querySelectorAll('#page .math-error')).map((error) => [error.textContent, error.title])"):
                probe = tex.strip("$").strip()[:40]
                line = next((number for number, text in enumerate(source, 1) if probe and probe in text), "?")
                problems.append(f"{page['source']}:{line}: {tex.strip()}  ({message.strip().splitlines()[0]})")
        self.assertEqual(problems, [], "\nKaTeX rejects these formulas:\n" + "\n".join(problems))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wikedeck slides-fit", description="Does every slide fit the 16:9 canvas, every formula render, and every deck label fit its block?")
    parser.add_argument("page_ids", nargs="*", help="limit the check to these pages (default: every page)")
    build.add_content_root(parser)
    args = parser.parse_args(argv)
    if browser_case.sync_playwright is None:
        print(f"slides-fit needs Playwright: {browser_case.INSTALL}", file=sys.stderr)
        return 2
    SlidesFit.content_root = build.content_root_of(args)
    SlidesFit.page_ids = args.page_ids
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(SlidesFit))
    # A skip here means no browser: the check did not run, which is no pass.
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == "__main__":
    sys.exit(main())
