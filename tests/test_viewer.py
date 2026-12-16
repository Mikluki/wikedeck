# ABOUTME: Browser tests of the viewer on the fixture wiki, opened from disk and as the one-file bundle: index, page, the mentioned-by fold, heading anchors, quick-open (pages by title or kind, a title first, and headings, Tab between them, Shift-J Shift-K move), links and Back (picked jumps, a citation and gg G are history entries, `[` `]` and picking the shown heading again are not; Back returns to the place, Forward redoes the jump), landing at the reader's top, the mentions pane, the page's column (centred, with and without the pane; tables at its left edge or around its centre; a narrow window), wide tables, text size, theme and figures, demos (sandboxed at their declared height, a slider inside, told the theme without a reset, printed as their description, inlined in the bundle), the top line's crumb, the keys (headings, j k and their release, u d, gg G, gm, gh, the f prefix, H L), notes (open when short, folded when long, plain quotes unchanged), heading folds (zm zl, za on the section being read and again on a folded heading at the top, its target's `#` shown as the reader moves, a click, jumps opening them, `[` `]` past them, unfolded on return), link hints (fd: only links, citations and details folds in view, one label per destination across page and pane, a label follows its link or citation, a note's or Mentioned by's label toggles its fold with no route, two-letter labels, Esc, a letter matching none, a scroll, the mentions pane), the run-out that lets the last heading land at the top, the anchor's focus ring, as of in the index, `cc` (the file path, absolute or from the repo root, a refused clipboard), printing (folds, notes and Mentioned by open, chrome hidden, light, all restored after; no blank last page in the PDF).
# ABOUTME: Entry point: `just test-all` (Playwright pinned, WIKI_BROWSER_TESTS=required: a missing Playwright or browser is an error); under plain `just test` the suite skips.
import os
import re
import shutil
import tempfile
import unittest
import zlib
from pathlib import Path

import build
from wiki_fixture import write_data

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

_INSTALL = "uv run --with playwright==<the justfile's pin> playwright install chromium-headless-shell"
# Set by `just test-all`: the suite must run, so a missing Playwright or browser fails it instead of skipping it.
_REQUIRED = os.environ.get("WIKI_BROWSER_TESTS") == "required"
_SITE_PARTS = ("index.html", "style", "app", "vendor")


@unittest.skipIf(sync_playwright is None and not _REQUIRED, f"Playwright is not installed; run `just test-all` ({_INSTALL})")
class Viewer(unittest.TestCase):
    """Builds the fixture into a copy of site/ (and the bundle) once, then opens pages in one headless browser."""

    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise RuntimeError(f"WIKI_BROWSER_TESTS=required but Playwright is not installed ({_INSTALL})")
        cls.folder = tempfile.TemporaryDirectory()
        root = Path(cls.folder.name)
        cls.graph, errors = build.build(write_data(root))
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
                raise RuntimeError("WIKI_BROWSER_TESTS=required but " + problem) from error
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

    def heading_offset(self, slug):
        """A heading's top relative to the reader's top, in px."""
        return self.page.evaluate("(slug) => document.querySelector('[data-slug=\"' + slug + '\"]').getBoundingClientRect().top"
                                  " - document.getElementById('reader').getBoundingClientRect().top", slug)

    def hash(self):
        return self.page.evaluate("location.hash")

    # ==== index and page ====

    def test_index_lists_every_page_by_kind(self):
        self.open()
        kinds = self.page.locator(".index-kind h2").all_inner_texts()
        self.assertEqual([kind.split("\n")[0].strip() for kind in kinds], ["Hardware", "Algorithms", "References", "Stories", "Open"])
        self.assertEqual(self.page.locator(".index-list a").count(), 6)
        self.assertIn("Does the sweep need a clock?", self.page.inner_text(".index"))

    def test_index_shows_as_of_at_the_end_of_its_row_and_taglines_still_truncate(self):
        self.page.set_viewport_size({"width": 700, "height": 600})
        self.open()
        row = '.index-list a[href="#p=p-bit-array"]'
        self.assertEqual(self.page.inner_text(row + " .index-as-of"), "as of 2026-12-01")
        self.assertEqual(self.page.locator('.index-list a[href="#p=gibbs-sweep"] .index-as-of').count(), 0)  # no as_of, none shown
        last_is_as_of = self.page.evaluate("(row) => document.querySelector(row).lastElementChild.className", row)
        self.assertEqual(last_is_as_of, "index-as-of")
        self.page.evaluate("document.querySelector('.index-list a[href=\"#p=p-bit-array\"] .index-tagline').textContent += ' and a much longer tail of words'.repeat(6)")
        tagline = self.page.evaluate("(row) => { const tagline = document.querySelector(row + ' .index-tagline');"
                                     " const asOf = document.querySelector(row + ' .index-as-of').getBoundingClientRect();"
                                     " const link = document.querySelector(row).getBoundingClientRect();"
                                     " return { clipped: tagline.scrollWidth > tagline.clientWidth, asOfInside: asOf.right <= link.right + 1 }; }", row)
        self.assertEqual(tagline, {"clipped": True, "asOfInside": True})

    def test_page_shows_head_body_references_and_mentioned_by(self):
        self.open("p=p-bit-array")
        self.assertEqual(self.page.inner_text(".page-head h1"), "p-bit array")
        self.assertEqual(self.page.inner_text(".as-of"), "as of 2026-12-01")
        self.assertEqual(self.page.locator(".number").count(), 3)
        self.assertIn("Patel 2024", self.page.inner_text(".references"))
        self.page.click(".mentioned-by summary")
        mentioned = self.page.locator(".mentioned-by a").all_inner_texts()
        self.assertEqual(sorted(mentioned), ["Berkeley chip", "Gibbs sweep", "The first argument"])
        self.assertEqual(self.page.evaluate("document.title"), "p-bit array · Fixture wiki")

    def test_mentioned_by_fold_is_closed_by_default_and_opens(self):
        self.open("p=p-bit-array")
        self.assertEqual(self.page.inner_text(".mentioned-by summary"), "MENTIONED BY (3)")
        self.assertFalse(self.page.evaluate("document.querySelector('.mentioned-by details').open"))
        self.assertFalse(self.page.is_visible(".mentioned-by li"))
        self.page.click(".mentioned-by summary")
        self.assertTrue(self.page.is_visible(".mentioned-by li"))
        self.assertNotIn("open", self.hash())  # the open state is not in the URL
        # Two aligned columns: every tagline starts at the same x, on its title's first line.
        columns = self.page.evaluate("""Array.from(document.querySelectorAll('.mentioned-by li')).map((row) => [
            row.querySelector('.page-link').getBoundingClientRect().top, row.querySelector('.mention-tagline').getBoundingClientRect().left])""")
        self.assertEqual(len({round(left) for _, left in columns}), 1)
        # Another page and back: closed again.
        self.page.click('.mentioned-by a:has-text("Gibbs sweep")')
        self.page.wait_for_selector('h1:has-text("Gibbs sweep")')
        self.page.go_back()
        self.page.wait_for_selector('h1:has-text("p-bit array")')
        self.assertFalse(self.page.evaluate("document.querySelector('.mentioned-by details').open"))

    def test_mentioned_by_with_no_page_is_a_note_not_a_fold(self):
        self.open("p=first-argument")
        self.assertEqual(self.page.locator(".mentioned-by details").count(), 0)
        self.assertTrue(self.page.is_visible('.mentioned-by .none:has-text("No page mentions this one yet.")'))

    def test_every_built_heading_has_its_anchor(self):
        for page in self.graph["pages"]:
            self.open("p=" + page["id"])
            shown = self.page.evaluate("Array.from(document.querySelectorAll('.page-body [data-slug]')).map((h) => h.dataset.slug)")
            self.assertEqual(shown, [heading["slug"] for heading in page["headings"]], page["id"])

    def test_a_unit_exponent_stays_on_the_line_of_its_word(self):
        self.open("p=berkeley-ref")
        self.page.evaluate("document.querySelector('[data-slug=\"results\"] + .fold-body p').style.width = '3em'")
        glued = self.page.evaluate("""() => Array.from(document.querySelectorAll('[data-slug="results"] + .fold-body .script-of-word')).map((span) => {
          const word = document.createRange();
          word.selectNodeContents(span.firstChild);
          return { text: span.firstChild.textContent, wordTop: Math.round(word.getBoundingClientRect().top),
                   scriptTop: Math.round(span.querySelector('math').getBoundingClientRect().top) };
        })""")
        self.assertEqual([entry["text"] for entry in glued], ["m", "K"])
        for entry in glued:
            self.assertAlmostEqual(entry["wordTop"], entry["scriptTop"], delta=6, msg=entry)

    def test_gluing_exponents_stays_fast_beside_a_data_uri_sized_word(self):
        self.open("p=berkeley-ref")
        result = self.page.evaluate("""() => { const started = performance.now();
          const html = WIKI.markdown.inline('A'.repeat(2000000) + ' area in m$^2$', null);
          return { milliseconds: performance.now() - started, glued: html.includes('<span class="script-of-word">m<math') }; }""")
        self.assertTrue(result["glued"])
        self.assertLess(result["milliseconds"], 1000)  # the bundle's figures are runs this long

    def test_punctuation_stays_on_the_line_of_the_formula_before_it(self):
        self.open("p=gibbs-sweep")
        tops = self.page.evaluate("""() => { const paragraph = document.createElement('p');
          paragraph.innerHTML = WIKI.markdown.inline('$R$, then more words', null);
          document.querySelector('.page-body').append(paragraph);
          const formula = paragraph.querySelector('math');
          paragraph.style.width = (formula.getBoundingClientRect().width + 1) + 'px';
          const comma = document.createRange();
          comma.setStart(formula.nextSibling, formula.nextSibling.textContent.indexOf(','));
          comma.setEnd(formula.nextSibling, formula.nextSibling.textContent.indexOf(',') + 1);
          return { formulaTop: Math.round(formula.getBoundingClientRect().top), commaTop: Math.round(comma.getBoundingClientRect().top),
                   commaText: comma.toString() }; }""")
        self.assertEqual(tops["commaText"], ",")
        self.assertAlmostEqual(tops["formulaTop"], tops["commaTop"], delta=6, msg=tops)

    def test_a_square_root_leaves_no_gap_after_its_bar(self):
        self.open("p=gibbs-sweep")
        gap_in_em = self.page.evaluate("""() => { const paragraph = document.createElement('p');
          paragraph.innerHTML = WIKI.markdown.inline('root $\\\\sqrt{12}$) after', null);
          document.querySelector('.page-body').append(paragraph);
          const formula = paragraph.querySelector('math');
          const radicand = formula.querySelector('msqrt').firstElementChild.getBoundingClientRect();
          const bracket = document.createRange();
          bracket.setStart(formula.nextSibling, formula.nextSibling.textContent.indexOf(')'));
          bracket.setEnd(formula.nextSibling, formula.nextSibling.textContent.indexOf(')') + 1);
          return (bracket.getBoundingClientRect().left - radicand.right) / parseFloat(getComputedStyle(formula).fontSize); }""")
        self.assertLess(gap_in_em, 0.15)

    def test_math_links_and_figures_render(self):
        self.open("p=gibbs-sweep")
        self.assertGreaterEqual(self.page.locator(".page-body math").count(), 3)
        self.assertEqual(self.page.locator(".math-error").count(), 0)
        self.assertEqual(self.page.get_attribute('.page-body a.page-link:has-text("the open points")', "href"), "#p=gibbs-sweep&h=open-points")
        self.assertIn("[[not-a-page]]", self.page.inner_text(".page-body code >> nth=0"))
        self.open("p=first-argument")
        self.assertEqual(self.page.inner_text('td a.page-link >> nth=0'), "the sweep")
        self.assertEqual(self.page.inner_text('td a.page-link >> nth=1'), "p-bit array › Power budget")

    # ==== notes ====

    def notes_open(self):
        """Each note's summary text and whether it is open, in order."""
        return self.page.evaluate("Array.from(document.querySelectorAll('.page-body details.note'))"
                                  ".map((note) => [note.querySelector('summary').textContent, note.open])")

    def test_short_notes_open_long_ones_and_those_with_a_figure_or_table_fold(self):
        self.open("p=gibbs-sweep")
        self.assertEqual([is_open for _, is_open in self.notes_open()], [True, False, False, False])
        self.assertTrue(self.page.is_visible('.note-body p:has-text("A short body that shows open")'))
        self.assertFalse(self.page.is_visible('.note-body p:has-text("Line four")'))
        marker = "(selector) => getComputedStyle(document.querySelector(selector), '::before').content"
        self.assertIn("▸", self.page.evaluate(marker, ".page-body details.note:not([open]) > summary"))
        self.assertEqual(self.page.evaluate(marker, ".page-body details.note[open] > summary"), "none")
        # Folded, the table and figure still render as in the body: the table in its box, the figure resolved.
        self.assertEqual(self.page.locator("details.note .table-wrap > table").count(), 1)
        self.assertTrue(self.page.get_attribute("details.note img.figure", "src").endswith(".svg"))
        self.page.click('details.note summary:has-text("in a table")')
        self.assertTrue(self.page.is_visible('details.note td:has-text("sum")'))

    def test_note_summary_renders_inline_math_and_links(self):
        self.open("p=gibbs-sweep")
        summary = self.page.locator(".page-body details.note > summary >> nth=0")
        self.assertEqual(summary.locator("math").count(), 1)
        self.assertEqual(summary.locator("a.page-link").get_attribute("href"), "#p=gibbs-sweep&h=open-points")
        self.assertIn("Open points", summary.inner_text())
        self.assertNotIn("[!NOTE]", self.page.inner_text(".page-body"))

    def test_plain_quote_stays_a_blockquote(self):
        self.open("p=gibbs-sweep")
        self.assertEqual(self.page.locator(".page-body blockquote").count(), 1)
        self.assertIn("A plain quotation, not a note.", self.page.inner_text(".page-body blockquote"))

    def test_zm_hides_notes_with_their_section_and_zl_keeps_their_defaults(self):
        self.open("p=gibbs-sweep")
        defaults = self.notes_open()
        self.press("z", "m")
        self.assertFalse(self.page.is_visible(".page-body details.note >> nth=0"))
        self.press("z", "l")
        self.assertTrue(self.page.is_visible(".page-body details.note >> nth=0"))
        self.assertEqual(self.notes_open(), defaults)

    def test_unknown_page_says_so(self):
        self.open("p=nowhere")
        self.assertEqual(self.page.inner_text(".page-head h1"), "No such page")
        self.assertEqual(self.page.inner_text("#crumb"), "Fixture wiki")

    def test_page_head_has_no_kind_line(self):
        self.open("p=p-bit-array")
        self.assertEqual(self.page.locator(".eyebrow").count(), 0)
        self.assertNotIn("Hardware", self.page.inner_text(".page-head"))

    # ==== the crumb ====

    def test_crumb_shows_kind_and_title_on_a_page_and_the_wiki_title_on_the_index(self):
        self.open()
        self.assertEqual(self.page.inner_text("#crumb"), "Fixture wiki")
        self.assertEqual(self.page.locator("#crumb a").count(), 0)
        self.assertIn("Press / to jump to a page, fs to a heading.", self.page.inner_text(".page-head .tagline"))
        self.page.click('.index-list a[href="#p=gibbs-sweep"]')
        self.page.wait_for_function("document.getElementById('crumb').textContent.includes('Gibbs sweep')")
        self.assertEqual(self.page.inner_text("#crumb .crumb-kind"), "Algorithms")
        self.assertEqual(self.page.inner_text("#crumb .crumb-separator"), "::")
        self.assertEqual(self.page.inner_text("#crumb .crumb-title"), "Gibbs sweep")
        self.page.go_back()
        self.page.wait_for_function("document.getElementById('crumb').textContent === 'Fixture wiki'")

    def test_crumb_kind_goes_to_the_index(self):
        self.open("p=p-bit-array")
        self.assertEqual(self.page.inner_text("#crumb .crumb-kind"), "Hardware")
        self.page.click("#crumb .crumb-kind")
        self.page.wait_for_selector(".index")
        self.assertIn(self.hash(), ("", "#"))
        self.assertEqual(self.page.inner_text("#crumb"), "Fixture wiki")

    def test_crumb_title_truncates_and_the_buttons_stay(self):
        self.page.set_viewport_size({"width": 700, "height": 600})
        self.open("p=p-bit-array")
        buttons = lambda: self.page.locator(".topbar button").evaluate_all("(buttons) => buttons.map((button) => Math.round(button.getBoundingClientRect().left))")
        before = buttons()
        self.page.evaluate("document.querySelector('#crumb .crumb-title').textContent += ' and a much longer tail of words'.repeat(6)")
        self.assertEqual(buttons(), before)
        self.assertTrue(self.page.evaluate("(() => { const title = document.querySelector('#crumb .crumb-title'); return title.scrollWidth > title.clientWidth; })()"))

    # ==== navigation ====

    def test_url_with_a_heading_scrolls_to_it(self):
        self.open("p=p-bit-array&h=power-budget")
        self.assertTrue(-1 <= self.heading_offset("power-budget") <= 40)  # -1: the scroll is whole px, the heading need not be

    def history_length(self):
        return self.page.evaluate("history.length")

    def test_steps_add_no_history_entry_and_picked_jumps_within_the_page_do(self):
        self.open("p=gibbs-sweep")
        start = self.history_length()
        self.page.keyboard.press("]")
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=cost'")
        self.page.keyboard.press("]")
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=open-points'")
        self.page.keyboard.press("[")
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=cost'")
        self.assertEqual(self.history_length(), start)
        self.page.click('.page-body a.page-link:has-text("the open points")')  # [[#open-points]]
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=open-points'")
        self.assertEqual(self.history_length(), start + 1)
        self.page.keyboard.press("Control+k")
        self.page.keyboard.type("cost")
        self.page.keyboard.press("Enter")
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=cost'")
        self.assertEqual(self.history_length(), start + 2)
        self.page.hover('[data-slug="open-points"]')
        self.page.click('[data-slug="open-points"] .anchor')
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=open-points'")
        self.assertEqual(self.history_length(), start + 3)

    def test_picking_the_shown_heading_again_adds_no_history_entry(self):
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=gibbs-sweep&h=cost")
        start = self.history_length()
        self.page.evaluate("document.getElementById('reader').scrollTop += 150")
        self.page.wait_for_timeout(300)
        self.page.keyboard.press("Control+k")
        self.page.keyboard.type("cost")
        self.page.keyboard.press("Enter")
        self.page.wait_for_timeout(300)
        self.assertEqual(self.hash(), "#p=gibbs-sweep&h=cost")
        self.assertEqual(self.history_length(), start)
        self.assertLessEqual(abs(self.heading_offset("cost")), 2)  # it still lands on the heading

    def wait_scroll(self, scroll):
        """Waits until the reader's scrollTop is `scroll`, give or take 2 px."""
        self.page.wait_for_function("(scroll) => Math.abs(document.getElementById('reader').scrollTop - scroll) <= 2", arg=scroll)

    def scrolled_to(self, selector):
        """Centres `selector` in the reader (a short window, so the jump moves it) and returns the place once saved."""
        self.page.evaluate("(selector) => document.querySelector(selector).scrollIntoView({ block: 'center' })", selector)
        self.page.wait_for_timeout(300)
        return self.scroll_top()

    def test_a_heading_link_on_the_page_then_back_returns_to_the_place_and_forward_redoes_it(self):
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=gibbs-sweep")
        before = self.scrolled_to('.page-body a.page-link[href$="h=open-points"]')
        self.page.click('.page-body a.page-link:has-text("the open points")')
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=open-points'")
        self.page.wait_for_timeout(300)
        landed = self.scroll_top()
        self.assertNotAlmostEqual(landed, before, delta=20)
        self.page.keyboard.press("Shift+H")
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep'")
        self.wait_scroll(before)
        self.page.keyboard.press("Shift+L")
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=open-points'")
        self.wait_scroll(landed)
        self.assertLessEqual(abs(self.heading_offset("open-points")), 2)

    def test_fd_to_a_heading_on_the_page_then_back_returns_to_the_place(self):
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=gibbs-sweep")
        before = self.scrolled_to('.page-body a.page-link[href$="h=open-points"]')
        self.press("f", "d")
        badge = next(badge for badge in self.hint_badges() if badge["href"] == "#p=gibbs-sweep&h=open-points")
        self.press(*badge["label"])
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=open-points'")
        self.page.wait_for_timeout(300)
        self.assertNotAlmostEqual(self.scroll_top(), before, delta=20)
        self.page.keyboard.press("Shift+H")
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep'")
        self.wait_scroll(before)

    def test_a_citation_then_back_returns_from_references_to_the_text(self):
        self.open_tall()
        before = self.scrolled_to('.page-body button.cite')
        start = self.history_length()
        self.page.click('.page-body button.cite')
        self.page.wait_for_selector('.references li[data-ref="2024patel_pass"].flash')
        self.page.wait_for_timeout(800)  # the smooth scroll ends
        at_reference = self.scroll_top()
        self.assertGreater(at_reference, before + 20)
        self.assertEqual(self.history_length(), start + 1)
        self.assertEqual(self.hash(), "#p=p-bit-array")  # the route stays
        self.page.keyboard.press("Shift+H")
        self.wait_scroll(before)
        self.assertEqual(self.hash(), "#p=p-bit-array")
        self.page.keyboard.press("Shift+L")
        self.wait_scroll(at_reference)

    def test_gg_and_G_then_back_return_to_the_place(self):
        self.open_tall()
        self.page.evaluate("document.getElementById('reader').scrollTop = 100")
        self.page.wait_for_timeout(300)
        self.press("Shift+G")
        self.page.wait_for_timeout(100)
        bottom = self.scroll_top()
        self.assertGreater(bottom, 100)
        self.press("g", "g")
        self.wait_scroll(0)
        self.press("Shift+H")
        self.wait_scroll(bottom)
        self.press("Shift+H")
        self.wait_scroll(100)
        self.assertEqual(self.hash(), "#p=p-bit-array")

    def test_brackets_then_back_leaves_the_page(self):
        self.open()
        self.page.click('.index a:has-text("Gibbs sweep")')
        self.page.wait_for_selector('h1:has-text("Gibbs sweep")')
        start = self.history_length()
        self.press("]", "]", "]")
        self.page.wait_for_function("(slug) => location.hash.endsWith('h=' + slug)", arg=self.deeper_slug())
        self.assertEqual(self.history_length(), start)
        self.press("Shift+H")
        self.page.wait_for_selector(".index")

    def test_quick_open_to_a_heading_on_the_page_then_back_returns_to_the_place(self):
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=gibbs-sweep")
        before = self.scrolled_to('[data-slug="cost"]')
        self.page.keyboard.press("Control+k")
        self.page.keyboard.type("deeper")
        self.page.keyboard.press("Enter")
        self.page.wait_for_function("(slug) => location.hash.endsWith('h=' + slug)", arg=self.deeper_slug())
        self.page.wait_for_timeout(300)
        self.assertNotAlmostEqual(self.scroll_top(), before, delta=20)
        self.page.keyboard.press("Shift+H")
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep'")
        self.wait_scroll(before)

    def test_jump_to_another_page_adds_a_history_entry_and_back_returns_to_the_latest_heading(self):
        self.open("p=gibbs-sweep")
        start = self.history_length()
        self.page.keyboard.press("]")
        self.page.wait_for_function("location.hash.endsWith('h=cost')")
        self.page.keyboard.press("]")
        self.page.wait_for_function("location.hash.endsWith('h=open-points')")
        link = self.page.locator('.page-body a.page-link:has-text("Open question")')
        link.scroll_into_view_if_needed()  # where the click leaves from: Back returns there
        self.page.wait_for_timeout(300)
        landed = self.scroll_top()
        link.click()
        self.page.wait_for_function("location.hash === '#p=open-question'")
        self.assertEqual(self.history_length(), start + 1)
        self.page.go_back()
        self.page.wait_for_selector('h1:has-text("Gibbs sweep")')
        self.page.wait_for_timeout(200)
        self.assertEqual(self.hash(), "#p=gibbs-sweep&h=open-points")
        self.assertAlmostEqual(self.scroll_top(), landed, delta=2)

    def test_a_jump_lands_the_heading_at_the_readers_top(self):
        self.open("p=p-bit-array&h=power-budget")
        self.assertLessEqual(abs(self.heading_offset("power-budget")), 2)  # an h2: its top rule right under the top line
        # The h3 is near its page's end; in a short window the run-out below the page lets it reach the top.
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=gibbs-sweep")
        slug = self.page.evaluate("document.querySelector('.page-body h3[data-slug]').dataset.slug")
        self.page.keyboard.press("Control+k")
        self.page.keyboard.type("deeper")
        self.page.keyboard.press("Enter")
        self.page.wait_for_function("(slug) => location.hash.endsWith('h=' + slug)", arg=slug)
        self.page.wait_for_timeout(200)
        self.assertTrue(0 <= self.heading_offset(slug) <= 6)  # an h3: a few px

    def test_link_click_then_back_returns_to_the_place(self):
        self.open("p=first-argument")
        self.page.evaluate("document.getElementById('reader').scrollTop = 0")
        self.page.click('a.page-link:has-text("Berkeley chip")')
        self.page.wait_for_function("location.hash === '#p=berkeley-ref'")
        self.page.wait_for_selector('h1:has-text("Berkeley chip")')
        self.page.go_back()
        self.page.wait_for_selector('h1:has-text("The first argument")')
        self.assertEqual(self.hash(), "#p=first-argument")
        self.page.go_forward()
        self.page.wait_for_selector('h1:has-text("Berkeley chip")')

    def test_the_last_heading_lands_at_the_top_of_a_tall_window(self):
        # The page's last heading, little below it; in a tall window the run-out alone must fill the reader.
        self.page.set_viewport_size({"width": 1600, "height": 2000})
        self.open("p=berkeley-ref&h=results")
        self.assertLessEqual(abs(self.heading_offset("results")), 2)

    def test_anchor_click_leaves_no_focus_ring(self):
        self.open("p=gibbs-sweep")
        self.page.hover('[data-slug="open-points"]')
        self.page.click('[data-slug="open-points"] .anchor')
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=open-points'")
        self.page.keyboard.press("j")  # a key after a mouse focus is what turns a ring on
        self.page.wait_for_timeout(300)
        ring = self.page.evaluate("(() => { const anchor = document.querySelector('[data-slug=\"open-points\"] .anchor');"
                                  " return { focused: document.activeElement === anchor, outline: getComputedStyle(anchor).outlineStyle }; })()")
        self.assertEqual(ring, {"focused": False, "outline": "none"})
        self.assertEqual(self.page.evaluate("document.activeElement.id"), "reader")  # keys still scroll the reader
        self.page.keyboard.press("Tab")  # reached by keyboard, it shows
        self.page.focus('[data-slug="open-points"] .anchor')
        self.assertTrue(self.page.evaluate("document.querySelector('[data-slug=\"open-points\"] .anchor').matches(':focus-visible')"))

    def test_anchor_mark_sets_the_link_to_its_heading(self):
        self.open("p=gibbs-sweep")
        self.page.hover('[data-slug="open-points"]')
        self.page.click('[data-slug="open-points"] .anchor')
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=open-points'")

    def test_bracket_keys_step_through_headings(self):
        self.open("p=gibbs-sweep")
        self.page.keyboard.press("]")
        self.page.wait_for_function("location.hash.endsWith('h=cost')")
        self.page.keyboard.press("]")
        self.page.wait_for_function("location.hash.endsWith('h=open-points')")
        self.page.keyboard.press("[")
        self.page.wait_for_function("location.hash.endsWith('h=cost')")

    # ==== quick-open ====

    def quick_items(self):
        """The rows quick-open lists: each as {label, context, heading} (heading: the row has the `#` mark)."""
        return self.page.locator(".quick-item").evaluate_all(
            "(items) => items.map((item) => ({ label: item.querySelector('.quick-label').textContent,"
            " context: item.querySelector('.quick-context').textContent, heading: !!item.querySelector('.quick-mark') }))")

    def page_titles(self):
        return [page["title"] for page in self.graph["pages"]]

    def heading_texts(self):
        return [heading["text"] for page in self.graph["pages"] for heading in page["headings"]]

    def test_ff_and_slash_list_only_pages_in_index_order(self):
        self.open("p=gibbs-sweep")
        for keys in (["f", "f"], ["/"]):
            for key in keys:
                self.page.keyboard.press(key)
            self.assertEqual(self.page.get_attribute("#quick-open", "data-mode"), "pages")
            self.assertEqual(self.page.get_attribute("#quick-open input", "placeholder"), "Jump to a page")
            self.assertEqual(self.page.input_value("#quick-open input"), "")  # the second f is not typed
            items = self.quick_items()
            self.assertEqual([item["label"] for item in items], self.page_titles())  # nothing typed: every page, index order
            self.assertFalse(any(item["heading"] for item in items))
            self.page.keyboard.type("cost")  # a heading's text, no page's title
            self.assertEqual(self.quick_items(), [])
            self.assertTrue(self.page.is_visible(".quick-none"))
            self.page.keyboard.press("Escape")
        self.page.click("#open-search")  # the top line's "Jump to"
        self.assertEqual(self.page.get_attribute("#quick-open", "data-mode"), "pages")

    def test_fs_and_ctrl_k_list_only_headings_this_pages_first(self):
        self.open("p=gibbs-sweep")
        own = [heading["text"] for page in self.graph["pages"] if page["id"] == "gibbs-sweep" for heading in page["headings"]]
        for keys in (["f", "s"], ["Control+k"]):
            for key in keys:
                self.page.keyboard.press(key)
            self.assertEqual(self.page.get_attribute("#quick-open", "data-mode"), "headings")
            self.assertEqual(self.page.get_attribute("#quick-open input", "placeholder"), "Jump to a heading")
            items = self.quick_items()
            self.assertTrue(all(item["heading"] for item in items))
            self.assertEqual(len(items), len(self.heading_texts()))  # this page's headings, then every other page's
            self.assertEqual([item["context"] for item in items[:len(own)]], ["Gibbs sweep"] * len(own))
            self.assertIn("Cost", items[0]["label"])
            self.page.keyboard.type("p-bit")  # a page's title, no heading's text
            self.assertEqual(self.quick_items(), [])
            self.page.keyboard.press("Escape")

    def test_a_heading_does_not_match_on_its_pages_title(self):
        self.open()
        self.page.keyboard.press("Control+k")
        self.page.keyboard.type("gibbs")  # the page "Gibbs sweep"; none of its headings says it
        self.assertEqual(self.quick_items(), [])
        self.page.fill("#quick-open input", "berkeley chip")
        self.assertEqual(self.quick_items(), [])
        self.page.fill("#quick-open input", "chip")  # "The chip", on that page, matches on its own text
        self.assertEqual([item["label"] for item in self.quick_items()], ["The chip"])

    def test_letters_in_order_find_pages_not_headings(self):
        self.open("p=p-bit-array")
        self.page.keyboard.press("/")
        self.page.keyboard.type("gbswp")  # no substring: the letters in order
        self.assertIn("Gibbs sweep", self.page.inner_text(".quick-item[aria-selected=true]"))
        self.page.keyboard.press("Escape")
        self.page.keyboard.press("Control+k")
        self.page.keyboard.type("pwrbdg")  # "Power budget", on this very page: headings take no letters in order
        self.assertEqual(self.quick_items(), [])
        self.page.fill("#quick-open input", "power bud")
        self.assertEqual([item["label"] for item in self.quick_items()], ["Power budget"])

    def kind_titles(self, kind_id):
        return [page["title"] for page in self.graph["pages"] if page["kind"] == kind_id]

    def test_ff_matches_a_pages_kind(self):
        self.open()
        self.press("f", "f")
        self.page.keyboard.type("ope")  # a prefix of the kind label "Open"
        self.assertEqual(sorted(item["label"] for item in self.quick_items()), sorted(self.kind_titles("open")))
        self.assertGreaterEqual(len(self.kind_titles("open")), 2)
        self.page.fill("#quick-open input", "open clock")  # a kind word and a title word: that kind's page with that title
        self.assertEqual([item["label"] for item in self.quick_items()], ["Clock tree"])

    def test_ff_ranks_a_title_match_above_a_kind_only_match(self):
        self.open()
        self.press("f", "f")
        self.page.keyboard.type("open")  # "Open question" by its title, "Clock tree" by its kind only
        self.assertEqual([item["label"] for item in self.quick_items()], ["Open question", "Clock tree"])
        self.assertEqual(self.kind_titles("open"), ["Clock tree", "Open question"])  # index order alone would put it second

    def test_tab_swaps_pages_and_headings_keeping_the_query(self):
        self.open()
        self.page.keyboard.press("/")
        self.page.keyboard.type("chip")
        self.assertEqual([(item["label"], item["heading"]) for item in self.quick_items()], [("Berkeley chip", False)])
        for key, mode, placeholder, labels in (("Tab", "headings", "Jump to a heading", ["The chip"]),
                                               ("Shift+Tab", "pages", "Jump to a page", ["Berkeley chip"]),
                                               ("Shift+Tab", "headings", "Jump to a heading", ["The chip"])):
            self.page.keyboard.press(key)
            self.assertEqual(self.page.get_attribute("#quick-open", "data-mode"), mode)
            self.assertEqual(self.page.get_attribute("#quick-open input", "placeholder"), placeholder)
            self.assertIn("Tab: ", self.page.inner_text("#quick-open .quick-mode-hint"))
            self.assertEqual(self.page.input_value("#quick-open input"), "chip")
            self.assertTrue(self.page.evaluate("document.activeElement === document.querySelector('#quick-open input')"))
            items = self.quick_items()
            self.assertEqual([item["label"] for item in items], labels)
            self.assertTrue(all(item["heading"] == (mode == "headings") for item in items))

    def test_quick_open_reaches_a_heading_on_another_page(self):
        self.open()
        self.page.keyboard.press("f")
        self.page.keyboard.press("s")
        self.assertTrue(self.page.is_visible("#quick-open"))
        self.page.keyboard.type("power bud")
        self.assertIn("Power budget", self.page.inner_text(".quick-item[aria-selected=true]"))
        self.page.keyboard.press("Enter")
        self.page.wait_for_function("location.hash === '#p=p-bit-array&h=power-budget'")
        self.page.wait_for_timeout(200)
        self.assertLessEqual(abs(self.heading_offset("power-budget")), 2)
        self.assertFalse(self.page.is_visible("#quick-open"))

    def test_quick_open_arrows_and_escape(self):
        self.open("p=gibbs-sweep")
        self.page.keyboard.press("Control+k")
        self.page.keyboard.type("step")
        self.page.keyboard.press("ArrowDown")
        self.assertIn("Step two", self.page.inner_text(".quick-item[aria-selected=true]"))
        self.page.keyboard.press("Escape")
        self.assertFalse(self.page.is_visible("#quick-open"))
        self.page.keyboard.press("f")
        self.page.keyboard.press("f")
        self.page.keyboard.type("argument")
        self.page.keyboard.press("Enter")
        self.page.wait_for_function("location.hash === '#p=first-argument'")

    def test_quick_open_shift_j_k_move_and_are_not_typed(self):
        self.open("p=gibbs-sweep")
        self.page.keyboard.press("Control+k")
        self.page.keyboard.type("step")
        labels = [item["label"] for item in self.quick_items()]
        self.assertGreaterEqual(len(labels), 2)
        selected = lambda: self.page.inner_text(".quick-item[aria-selected=true] .quick-label")
        self.page.keyboard.press("Shift+J")
        self.assertEqual(selected(), labels[1])
        self.page.keyboard.press("Shift+K")
        self.assertEqual(selected(), labels[0])
        self.page.keyboard.press("Shift+K")  # wraps, as ArrowUp does
        self.assertEqual(selected(), labels[-1])
        self.assertEqual(self.page.input_value("#quick-open input"), "step")
        self.page.keyboard.press("j")  # lowercase is typed
        self.page.keyboard.press("k")
        self.assertEqual(self.page.input_value("#quick-open input"), "stepjk")

    def test_f_waits_for_its_second_key(self):
        self.open("p=p-bit-array")
        theme = self.page.evaluate("document.documentElement.dataset.theme")
        self.page.keyboard.press("f")
        self.assertFalse(self.page.is_visible("#quick-open"))  # f alone does nothing yet
        self.page.keyboard.press("Escape")  # cancels
        self.page.keyboard.press("s")
        self.assertFalse(self.page.is_visible("#quick-open"))
        self.page.keyboard.press("f")
        self.page.keyboard.press("t")  # any other key cancels, and does nothing else
        self.page.keyboard.press("f")
        self.assertFalse(self.page.is_visible("#quick-open"))
        self.assertEqual(self.page.evaluate("document.documentElement.dataset.theme"), theme)
        self.page.wait_for_timeout(1200)  # that f, too late
        self.page.keyboard.press("s")
        self.assertFalse(self.page.is_visible("#quick-open"))
        self.page.keyboard.press("f")
        self.page.keyboard.press("s")
        self.assertTrue(self.page.is_visible("#quick-open"))

    # ==== the mentions pane ====

    def test_mentions_pane_closed_by_default_then_one_hop_both_ways(self):
        self.open("p=p-bit-array")
        self.assertFalse(self.page.is_visible("#mentions-pane"))
        # The top line: crumb, "Jump to", theme, keys; its buttons show no key hints, the keys are in their tooltips.
        self.assertEqual(self.page.locator(".topbar button").evaluate_all("(buttons) => buttons.map((button) => button.id)"), ["open-search", "toggle-theme", "open-keys"])
        self.assertEqual(self.page.inner_text("#open-search"), "Jump to")
        self.assertIn("(ff or /)", self.page.get_attribute("#open-search", "title"))
        self.assertIn("fs or Ctrl-K", self.page.get_attribute("#open-search", "title"))
        self.page.keyboard.press("g")
        self.page.keyboard.press("m")
        self.assertTrue(self.page.is_visible("#mentions-pane"))
        self.assertEqual(self.page.inner_text(".mentions-head span"), "MENTIONS")
        rows = self.page.locator(".mentions-row").all_inner_texts()
        self.assertEqual(rows, ["MENTIONED BY", "The first argument", "p-bit array", "BOTH WAYS", "Gibbs sweep", "Berkeley chip"])
        self.assertEqual(self.page.locator(".mentions-arc-in").count(), 1)
        self.assertEqual(self.page.locator(".mentions-arc-both").count(), 2)
        self.page.click('.mentions-row a:has-text("Gibbs sweep")')
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep'")
        self.page.wait_for_timeout(100)
        rows = self.page.locator(".mentions-row").all_inner_texts()
        self.assertEqual(rows[rows.index("MENTIONS") + 1], "Open question")
        self.assertEqual(self.page.locator(".mentions-arc-out").count(), 1)
        self.assertIn("mentioned by", self.page.inner_text(".mentions-legend"))

    def test_mentions_pane_state_and_width_persist(self):
        self.open("p=p-bit-array")
        self.page.keyboard.press("g")
        self.page.keyboard.press("m")
        box = self.page.locator("#mentions-divider").bounding_box()
        self.page.mouse.move(box["x"] + 3, 400)
        self.page.mouse.down()
        self.page.mouse.move(box["x"] - 120, 400, steps=4)
        self.page.mouse.up()
        width = self.page.evaluate("document.getElementById('mentions-pane').getBoundingClientRect().width")
        self.assertGreater(width, 380 + 100)
        self.page.reload()
        self.page.wait_for_selector("#page > *")
        self.assertTrue(self.page.is_visible("#mentions-pane"))
        self.assertAlmostEqual(self.page.evaluate("document.getElementById('mentions-pane').getBoundingClientRect().width"), width, delta=2)

    # ==== reading ====

    def test_wide_table_scrolls_in_its_own_box(self):
        self.open("p=p-bit-array&h=wide-table")
        wrap = self.page.evaluate("(() => { const box = document.querySelector('.table-wrap'); return [box.scrollWidth, box.clientWidth]; })()")
        self.assertGreater(wrap[0], wrap[1])
        reader = self.page.evaluate("(() => { const box = document.getElementById('reader'); return [box.scrollWidth, box.clientWidth]; })()")
        self.assertLessEqual(reader[0], reader[1])

    def test_text_size_keys_and_persistence(self):
        self.open("p=gibbs-sweep")
        size = lambda: self.page.evaluate("parseFloat(getComputedStyle(document.querySelector('.page')).fontSize)")
        self.assertAlmostEqual(size(), 15.75, delta=0.01)
        self.page.keyboard.press("+")
        self.assertAlmostEqual(size(), 15.75 * 1.05, delta=0.01)
        self.page.keyboard.press("+")
        self.assertAlmostEqual(size(), 15.75 * 1.1, delta=0.01)
        self.page.reload()
        self.page.wait_for_selector("#page > *")
        self.assertAlmostEqual(size(), 15.75 * 1.1, delta=0.01)
        self.page.keyboard.press("-")
        self.assertAlmostEqual(size(), 15.75 * 1.05, delta=0.01)
        self.page.keyboard.press("0")
        self.assertAlmostEqual(size(), 15.75, delta=0.01)

    def column_edges(self):
        """The prose's left and right gaps to the reader's content edges, its width and its text size, in px; and the tables' and their boxes' left and right."""
        return self.page.evaluate("""(() => {
          const reader = document.getElementById('reader'), readerLeft = reader.getBoundingClientRect().left;
          const prose = document.querySelector('.page-body > p'), proseBox = prose.getBoundingClientRect();
          const edges = (box) => ({ left: box.left - readerLeft, right: box.right - readerLeft });
          return { proseLeft: proseBox.left - readerLeft, proseRight: proseBox.right - readerLeft, readerWidth: reader.clientWidth,
                   proseWidth: proseBox.width, fontSize: parseFloat(getComputedStyle(prose).fontSize),
                   tables: [...document.querySelectorAll('.table-wrap')].map((wrap) => ({ table: edges(wrap.querySelector('table').getBoundingClientRect()), wrap: edges(wrap.getBoundingClientRect()) })) };
        })()""")

    def test_prose_column_is_60em_and_centred_with_and_without_the_pane(self):
        self.open("p=p-bit-array")
        closed = self.column_edges()
        self.assertAlmostEqual(closed["proseWidth"], 60 * closed["fontSize"], delta=1)
        self.assertAlmostEqual(closed["proseLeft"], closed["readerWidth"] - closed["proseRight"], delta=3)
        self.page.keyboard.press("g")
        self.page.keyboard.press("m")
        self.page.wait_for_timeout(100)
        opened = self.column_edges()
        self.assertLess(opened["readerWidth"], closed["readerWidth"])
        self.assertAlmostEqual(opened["proseWidth"], closed["proseWidth"], delta=1)
        self.assertAlmostEqual(opened["proseLeft"], opened["readerWidth"] - opened["proseRight"], delta=3)

    def test_a_narrow_table_starts_at_the_prose_edge_and_a_wide_one_straddles_the_column_centre(self):
        self.open("p=p-bit-array")
        edges = self.column_edges()
        wide, narrow = edges["tables"]  # "Wide table", then "Power budget"
        self.assertAlmostEqual(narrow["table"]["left"], edges["proseLeft"], delta=1)
        self.assertLess(narrow["table"]["right"], edges["proseRight"])
        centre = (edges["proseLeft"] + edges["proseRight"]) / 2
        self.assertLess(wide["wrap"]["left"], edges["proseLeft"])
        self.assertGreater(wide["wrap"]["right"], edges["proseRight"])
        self.assertAlmostEqual((wide["wrap"]["left"] + wide["wrap"]["right"]) / 2, centre, delta=2)

    def test_a_narrow_window_fills_the_reader_without_scrolling_sideways(self):
        self.page.set_viewport_size({"width": 600, "height": 900})
        self.open("p=p-bit-array")
        edges = self.column_edges()
        self.assertAlmostEqual(edges["proseLeft"], 3 * edges["fontSize"], delta=1)  # the page's gutter
        self.assertAlmostEqual(edges["readerWidth"] - edges["proseRight"], 3 * edges["fontSize"], delta=1)
        self.assertLessEqual(max(table["wrap"]["right"] for table in edges["tables"]), edges["proseRight"] + 1)
        self.assertLessEqual(*self.page.evaluate("(() => { const reader = document.getElementById('reader'); return [reader.scrollWidth, reader.clientWidth]; })()"))

    def test_theme_toggle_swaps_figures_and_plates_rasters(self):
        self.open("p=gibbs-sweep")
        start = self.page.evaluate("document.documentElement.dataset.theme")
        self.page.keyboard.press("t")
        theme = self.page.evaluate("document.documentElement.dataset.theme")
        self.assertNotEqual(theme, start)
        self.assertTrue(self.page.get_attribute("img.figure", "src").endswith(f"sweep-{theme}.svg"))
        self.open("p=berkeley-ref")
        self.assertIn("raster", self.page.get_attribute("img.figure", "class"))
        self.assertNotEqual(self.page.evaluate("getComputedStyle(document.querySelector('img.figure.raster')).backgroundColor"), "rgba(0, 0, 0, 0)")

    # ==== demos ====

    def demo_state(self):
        """The demo's theme and its slider's shown value, read inside its iframe."""
        demo = self.page.frame_locator("iframe.demo")
        return {"theme": demo.locator("html").get_attribute("data-theme"), "shown": demo.locator("#shown").inner_text()}

    def test_demo_runs_sandboxed_at_its_height_and_its_slider_works(self):
        self.open("p=clock-tree")
        demo = self.page.locator("iframe.demo")
        self.assertEqual(demo.get_attribute("sandbox"), "allow-scripts")
        self.assertEqual(demo.get_attribute("title"), "A slider setting the clock's share of the power")
        self.assertEqual(self.page.evaluate("document.querySelector('iframe.demo').clientHeight"), 120)
        sizes = self.page.evaluate("['.page-body p:has(> iframe.demo) + p', '.page-body p:first-child']"
                                   ".map((selector) => parseFloat(getComputedStyle(document.querySelector(selector)).fontSize))")
        self.assertLess(sizes[0], sizes[1])  # the italic paragraph under it reads as its caption
        self.assertFalse(self.page.is_visible(".demo-print"))
        self.page.frame_locator("iframe.demo").locator("#share").fill("70")
        self.assertEqual(self.demo_state()["shown"], "70")

    def test_demo_follows_the_theme_and_keeps_its_state(self):
        self.open("p=clock-tree")
        start = self.page.evaluate("document.documentElement.dataset.theme")
        self.assertEqual(self.demo_state(), {"theme": start, "shown": "30"})
        self.page.frame_locator("iframe.demo").locator("#share").fill("55")
        self.page.focus("#reader")
        self.page.keyboard.press("t")
        theme = self.page.evaluate("document.documentElement.dataset.theme")
        self.assertNotEqual(theme, start)
        demo_frame = self.page.locator("iframe.demo").element_handle().content_frame()
        demo_frame.wait_for_function("(theme) => document.documentElement.dataset.theme === theme", arg=theme, timeout=2000)
        self.assertEqual(self.demo_state(), {"theme": theme, "shown": "55"})
        self.open("p=gibbs-sweep")
        self.open("p=clock-tree")  # a demo loaded after the toggle starts in the new theme
        self.assertEqual(self.demo_state(), {"theme": theme, "shown": "30"})

    def test_demo_prints_as_its_description(self):
        self.open("p=clock-tree")
        self.page.emulate_media(media="print")
        self.assertFalse(self.page.is_visible("iframe.demo"))
        self.assertEqual(self.page.inner_text(".demo-print"), "Interactive in the wiki: A slider setting the clock's share of the power")
        self.page.emulate_media(media="screen")
        self.assertTrue(self.page.is_visible("iframe.demo"))

    def test_demo_in_the_bundle_is_inlined_and_runs(self):
        self.open("p=clock-tree", base=self.bundle)
        self.assertTrue(self.page.get_attribute("iframe.demo", "src").startswith("data:text/html;charset=utf-8;base64,"))
        self.page.frame_locator("iframe.demo").locator("#share").fill("80")
        self.assertEqual(self.demo_state()["shown"], "80")

    def test_demo_in_a_note_folds_it_and_starts_in_the_theme_shown_when_opened(self):
        self.open("p=open-question")
        self.assertFalse(self.page.evaluate("document.querySelector('details.note').open"))
        self.assertFalse(self.page.is_visible("iframe.demo"))
        self.page.keyboard.press("t")  # the theme changes while the demo is folded away
        theme = self.page.evaluate("document.documentElement.dataset.theme")
        self.page.click("details.note > summary")
        self.assertTrue(self.page.is_visible("iframe.demo"))
        self.assertEqual(self.page.evaluate("document.querySelector('iframe.demo').clientHeight"), 120)
        demo_frame = self.page.locator("iframe.demo").element_handle().content_frame()
        demo_frame.wait_for_function("(theme) => document.documentElement.dataset.theme === theme", arg=theme, timeout=2000)
        self.page.frame_locator("iframe.demo").locator("#share").fill("65")
        self.assertEqual(self.demo_state(), {"theme": theme, "shown": "65"})

    def test_demo_in_the_bundle_follows_the_theme(self):
        self.open("p=clock-tree", base=self.bundle)
        self.page.frame_locator("iframe.demo").locator("#shown").wait_for()
        self.page.keyboard.press("t")
        theme = self.page.evaluate("document.documentElement.dataset.theme")
        demo_frame = self.page.locator("iframe.demo").element_handle().content_frame()
        demo_frame.wait_for_function("(theme) => document.documentElement.dataset.theme === theme", arg=theme, timeout=2000)

    def test_keys_do_nothing_while_a_demo_has_the_focus_and_a_click_outside_gives_them_back(self):
        self.open("p=clock-tree")
        start = self.page.evaluate("document.documentElement.dataset.theme")
        self.page.frame_locator("iframe.demo").locator("#share").click()
        self.page.keyboard.press("t")
        self.assertEqual(self.page.evaluate("document.documentElement.dataset.theme"), start)
        self.page.click(".page-body p:first-child")
        self.page.keyboard.press("t")
        self.assertNotEqual(self.page.evaluate("document.documentElement.dataset.theme"), start)

    # ==== number tiles ====

    def test_a_rerun_number_has_its_own_edge_and_its_blurb_on_hover(self):
        self.open("p=clock-tree")
        tile = self.page.locator(".number.source-rerun")
        self.assertEqual(tile.get_attribute("title"), "A rerun of a published model.")
        self.assertEqual(tile.locator(".number-badge").inner_text().lower(), "rerun")
        edges = self.page.evaluate("""() => {
          const style = getComputedStyle(document.querySelector('.number.source-rerun'));
          const probe = document.createElement('span');
          probe.style.color = 'var(--accent)';
          document.body.appendChild(probe);
          const accent = getComputedStyle(probe).color;
          probe.remove();
          return { width: style.borderLeftWidth, style: style.borderLeftStyle, colour: style.borderLeftColor, accent: accent, top: style.borderTopColor };
        }""")
        self.assertEqual((edges["width"], edges["style"], edges["colour"]), ("3px", "solid", edges["accent"]))
        self.assertNotEqual(edges["colour"], edges["top"])  # set apart from the plain tile's edge

    # ==== landing ====

    def test_an_address_with_no_page_opens_the_landing_page_and_gh_still_reaches_the_index(self):
        self.page.add_init_script("Object.defineProperty(window, 'GRAPH', { configurable: true, get() { return this.landingGraph; },"
                                  " set(graph) { graph.meta.landing = 'first-argument'; this.landingGraph = graph; } });")
        self.open()
        self.assertEqual(self.page.inner_text(".page-head h1"), "The first argument")
        self.assertEqual(self.hash(), "#p=first-argument")
        self.page.keyboard.type("gh")
        self.page.wait_for_selector(".index")
        self.assertEqual(self.hash(), "#index")  # the index keeps an address of its own
        self.open("index")
        self.assertEqual(self.page.locator(".index").count(), 1)
        self.open("p=gibbs-sweep")  # a named page is shown as named
        self.assertEqual(self.page.inner_text(".page-head h1"), "Gibbs sweep")
        self.open(base=self.bundle)
        self.assertEqual(self.page.inner_text(".page-head h1"), "The first argument")

    def test_keys_dialog(self):
        self.open()
        self.page.keyboard.press("?")
        self.assertTrue(self.page.is_visible("#keys"))
        listed = self.page.locator("#keys dt").all_inner_texts()
        for key in ("ff", "/", "fs", "fd", "Ctrl-K", "j", "k", "u", "d", "gg", "G", "H", "L", "gm", "gh", "]", "[", "zm", "zl", "za", "cc", "+", "-", "0", "t", "?"):
            self.assertTrue(any(key in row.split() for row in listed), key)
        self.assertNotIn("Alt", self.page.inner_text("#keys"))
        self.assertIn("the mentions pane", self.page.inner_text("#keys"))
        self.assertFalse(any("i" in row.split() for row in listed))
        self.page.keyboard.press("Escape")
        self.assertFalse(self.page.is_visible("#keys"))

    # ==== reading keys ====

    def scroll_top(self):
        return self.page.evaluate("document.getElementById('reader').scrollTop")

    def line_height(self):
        return self.page.evaluate("parseFloat(getComputedStyle(document.getElementById('page')).lineHeight)")

    def open_tall(self):
        """A page taller than the window, read in a short one, at its top."""
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=p-bit-array")
        self.page.evaluate("document.getElementById('reader').scrollTop = 0")

    def test_j_and_k_scroll_four_lines_and_run_on_while_held(self):
        self.open_tall()
        four_lines = 4 * self.line_height()
        self.page.keyboard.press("j")
        self.page.wait_for_timeout(400)
        self.assertAlmostEqual(self.scroll_top(), four_lines, delta=2)
        self.page.keyboard.press("k")
        self.page.wait_for_timeout(400)
        self.assertAlmostEqual(self.scroll_top(), 0, delta=2)
        self.page.keyboard.down("j")
        self.page.wait_for_timeout(500)
        held = self.scroll_top()
        self.assertGreater(held, 3 * four_lines)  # held: 34 lines a second, well past one press
        self.page.keyboard.up("j")
        self.page.wait_for_timeout(200)
        stopped = self.scroll_top()
        self.page.wait_for_timeout(200)
        self.assertEqual(self.scroll_top(), stopped)  # released: it stops
        self.assertEqual(self.hash(), "#p=p-bit-array")  # scrolling is not a route change

    def test_releasing_a_held_j_or_k_stops_where_it_is(self):
        # After a jump to a heading, a held j that is let go must not pull the view back toward it.
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=p-bit-array&h=area")
        landed = self.scroll_top()
        self.page.keyboard.down("j")
        self.page.wait_for_timeout(600)
        held = self.scroll_top()
        self.page.keyboard.up("j")
        self.page.wait_for_timeout(400)
        self.assertGreater(held, landed + 6 * self.line_height())
        self.assertGreaterEqual(self.scroll_top(), held)
        self.page.keyboard.down("k")
        self.page.wait_for_timeout(300)
        held = self.scroll_top()
        self.page.keyboard.up("k")
        self.page.wait_for_timeout(400)
        self.assertLessEqual(self.scroll_top(), held)
        self.assertEqual(self.hash(), "#p=p-bit-array&h=area")

    def test_d_and_u_scroll_half_the_reader_and_stop_at_the_ends(self):
        self.open_tall()
        half_reader = self.page.evaluate("document.getElementById('reader').clientHeight / 2")
        self.page.keyboard.press("d")
        self.page.wait_for_timeout(400)
        self.assertAlmostEqual(self.scroll_top(), half_reader, delta=2)
        self.page.keyboard.press("d")
        self.page.wait_for_timeout(400)
        self.assertAlmostEqual(self.scroll_top(), 2 * half_reader, delta=2)
        self.page.keyboard.press("u")
        self.page.wait_for_timeout(400)
        self.assertAlmostEqual(self.scroll_top(), half_reader, delta=2)
        self.page.keyboard.press("u")
        self.page.keyboard.press("u")
        self.page.wait_for_timeout(500)
        self.assertEqual(self.scroll_top(), 0)  # stops at the start
        bottom = self.page.evaluate("(() => { const reader = document.getElementById('reader'); return reader.scrollHeight - reader.clientHeight; })()")
        self.page.evaluate(f"document.getElementById('reader').scrollTop = {bottom} - {half_reader} / 2")
        self.page.keyboard.press("d")
        self.page.wait_for_timeout(400)
        self.assertAlmostEqual(self.scroll_top(), bottom, delta=1)  # stops at the end
        self.assertEqual(self.hash(), "#p=p-bit-array")  # not a route change

    def test_gg_and_G_go_to_the_start_and_the_end_of_the_content(self):
        self.open_tall()
        self.page.keyboard.press("Shift+G")
        self.page.wait_for_timeout(100)
        reader_bottom = self.page.evaluate("document.getElementById('reader').getBoundingClientRect().bottom")
        footer_bottom = self.page.evaluate("document.querySelector('.page-source').getBoundingClientRect().bottom")
        self.assertLess(footer_bottom, reader_bottom)  # the last line shows ...
        self.assertGreater(footer_bottom, reader_bottom - 3 * self.line_height())  # ... at the bottom, not the blank run-out
        self.assertGreater(self.scroll_top(), 0)
        self.page.keyboard.press("g")
        self.page.keyboard.press("g")
        self.page.wait_for_timeout(100)
        self.assertEqual(self.scroll_top(), 0)
        self.assertEqual(self.hash(), "#p=p-bit-array")

    def test_g_waits_for_its_second_key(self):
        self.open("p=p-bit-array")
        self.page.keyboard.press("g")
        self.assertFalse(self.page.is_visible("#mentions-pane"))  # g alone does nothing yet
        self.page.keyboard.press("m")
        self.assertTrue(self.page.is_visible("#mentions-pane"))
        self.page.keyboard.press("g")
        self.page.keyboard.press("Escape")  # cancels
        self.page.keyboard.press("m")
        self.assertTrue(self.page.is_visible("#mentions-pane"))
        self.page.keyboard.press("g")
        self.page.keyboard.press("t")  # any other key cancels, and does nothing else
        self.page.keyboard.press("m")
        self.assertTrue(self.page.is_visible("#mentions-pane"))
        self.page.keyboard.press("g")
        self.page.wait_for_timeout(1200)  # too late
        self.page.keyboard.press("m")
        self.assertTrue(self.page.is_visible("#mentions-pane"))
        self.page.keyboard.press("g")
        self.page.keyboard.press("m")
        self.assertFalse(self.page.is_visible("#mentions-pane"))

    def test_gh_goes_to_the_index_and_i_does_nothing(self):
        self.open("p=p-bit-array")
        self.page.keyboard.press("i")
        self.page.wait_for_timeout(150)
        self.assertEqual(self.hash(), "#p=p-bit-array")
        self.page.keyboard.press("g")
        self.page.keyboard.press("h")
        self.page.wait_for_selector(".index")
        self.assertIn(self.hash(), ("", "#"))
        self.assertEqual(self.page.inner_text("#crumb"), "Fixture wiki")

    def test_shift_h_and_l_walk_history(self):
        self.open("p=first-argument")
        self.page.click('a.page-link:has-text("Berkeley chip")')
        self.page.wait_for_selector('h1:has-text("Berkeley chip")')
        self.page.keyboard.press("Shift+H")
        self.page.wait_for_selector('h1:has-text("The first argument")')
        self.assertEqual(self.hash(), "#p=first-argument")
        self.page.keyboard.press("Shift+L")
        self.page.wait_for_selector('h1:has-text("Berkeley chip")')
        self.assertEqual(self.hash(), "#p=berkeley-ref")

    # ==== heading folds ====

    def press(self, *keys):
        for key in keys:
            self.page.keyboard.press(key)

    def shown_slugs(self):
        """The body's headings the reader can see, in order."""
        headings = self.page.locator(".page-body [data-slug]")
        return [headings.nth(index).get_attribute("data-slug") for index in range(headings.count()) if headings.nth(index).is_visible()]

    def fold_marker(self, slug):
        return self.page.evaluate("(slug) => getComputedStyle(document.querySelector('[data-slug=\"' + slug + '\"]'), '::before').content", slug)

    def is_folded(self, slug):
        return self.page.evaluate("(slug) => !!document.querySelector('.fold > [data-slug=\"' + slug + '\"] + .fold-body[hidden]')", slug)

    def deeper_slug(self):
        return self.page.evaluate("document.querySelector('.page-body h3[data-slug]').dataset.slug")

    def test_zm_leaves_only_the_top_headings_and_zl_restores(self):
        self.open("p=gibbs-sweep")
        every = ["cost", "open-points", self.deeper_slug()]
        self.assertEqual(self.shown_slugs(), every)
        self.assertEqual(self.fold_marker("cost"), "none")  # unfolded: no marker
        self.press("z", "m")
        self.assertEqual(self.shown_slugs(), ["cost", "open-points"])
        self.assertFalse(self.page.is_visible('.page-body p:has-text("Each update reads")'))
        self.assertEqual(self.page.get_attribute('[data-slug="cost"] + .fold-body', "hidden"), "until-found")
        self.assertIn("▸", self.fold_marker("cost"))
        self.assertTrue(self.page.is_visible(".page-body math >> nth=0"))  # what comes before the first heading stays
        self.press("z", "l")
        self.assertEqual(self.shown_slugs(), every)
        self.assertEqual(self.fold_marker("cost"), "none")
        self.assertNotIn("fold", self.hash())  # not in the URL

    def test_za_twice_folds_the_section_being_read_and_reopens_it(self):
        self.open("p=gibbs-sweep&h=cost")
        self.press("z", "a")
        self.assertTrue(self.is_folded("cost"))
        self.assertFalse(self.is_folded("open-points"))
        self.assertFalse(self.page.is_visible('.page-body p:has-text("Each update reads")'))
        self.assertLessEqual(abs(self.heading_offset("cost")), 2)  # it stays at the top
        self.press("z", "a")  # Open points has come up into the part being read; the folded heading at the top wins
        self.assertFalse(self.is_folded("cost"))
        self.assertFalse(self.is_folded("open-points"))
        self.assertTrue(self.page.is_visible('.page-body p:has-text("Each update reads")'))
        self.assertLessEqual(abs(self.heading_offset("cost")), 2)

    def za_targets(self):
        """The slugs of the headings carrying the za-target mark, after the next frame's update."""
        self.page.evaluate("new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        return self.page.evaluate("[...document.querySelectorAll('.za-target')].map((heading) => heading.dataset.slug)")

    def anchor_opacity(self, slug):
        return self.page.evaluate("(slug) => getComputedStyle(document.querySelector('[data-slug=\"' + slug + '\"] .anchor')).opacity", slug)

    def test_the_heading_za_would_toggle_shows_its_mark_and_it_follows_the_reader(self):
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=gibbs-sweep")
        self.assertEqual(self.za_targets(), [])  # above the first heading
        self.put_heading_at("cost", 20)
        self.assertEqual(self.za_targets(), ["cost"])
        self.assertEqual(self.anchor_opacity("cost"), "1")
        self.assertEqual(self.anchor_opacity("open-points"), "0")
        self.put_heading_at("open-points", 20)  # a scroll moves it
        self.assertEqual(self.za_targets(), ["open-points"])
        self.assertEqual(self.anchor_opacity("cost"), "0")
        self.press("z", "a")  # folded at the top: it keeps the mark, and za opens it again
        self.assertTrue(self.is_folded("open-points"))
        self.assertEqual(self.za_targets(), ["open-points"])
        self.press("z", "a")
        self.assertFalse(self.is_folded("open-points"))
        self.assertEqual(self.za_targets(), ["open-points"])
        self.press("g", "h")  # the index: none
        self.page.wait_for_selector(".index-list")
        self.assertEqual(self.za_targets(), [])

    def put_heading_at(self, slug, offset):
        """Scrolls the reader so the heading's top is `offset` px below the reader's top."""
        self.page.evaluate("([slug, offset]) => { const reader = document.getElementById('reader');"
                           " const heading = document.querySelector('[data-slug=\"' + slug + '\"]');"
                           " reader.scrollTop += heading.getBoundingClientRect().top - reader.getBoundingClientRect().top - offset; }",
                           [slug, offset])
        self.page.wait_for_timeout(100)
        self.assertAlmostEqual(self.heading_offset(slug), offset, delta=2)

    def test_za_folds_the_section_being_read_not_the_routes_heading_below_it(self):
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=gibbs-sweep&h=open-points")
        height = self.page.evaluate("document.getElementById('reader').clientHeight")
        self.put_heading_at("open-points", round(height * 0.4))  # the route's heading in the upper half, below the reading line
        self.assertLess(self.heading_offset("cost"), 0)  # Cost's text at the top
        self.press("z", "a")
        self.assertTrue(self.is_folded("cost"))
        self.assertFalse(self.is_folded("open-points"))

    def test_za_folds_a_heading_just_below_the_top(self):
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=gibbs-sweep")
        self.put_heading_at("open-points", 20)  # Cost's last lines above it
        self.press("z", "a")
        self.assertTrue(self.is_folded("open-points"))
        self.assertFalse(self.is_folded("cost"))
        self.assertAlmostEqual(self.heading_offset("open-points"), 20, delta=2)  # it stays where it was

    def test_a_click_on_a_folded_heading_opens_it(self):
        self.open("p=gibbs-sweep")
        self.press("z", "m")
        self.page.click('[data-slug="cost"]', position={"x": 30, "y": 25})
        self.assertFalse(self.is_folded("cost"))
        self.assertEqual(self.fold_marker("cost"), "none")
        self.assertTrue(self.is_folded("open-points"))
        self.assertEqual(self.hash(), "#p=gibbs-sweep")  # opening is not a jump

    def test_a_jump_into_a_fold_opens_it_and_lands(self):
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=gibbs-sweep")
        deeper = self.deeper_slug()

        def landed():
            self.page.wait_for_timeout(200)
            self.assertTrue(0 <= self.heading_offset(deeper) <= 6)  # an h3: a few px
        # quick-open
        self.press("z", "m")
        self.press("Control+k")
        self.page.keyboard.type("deeper")
        self.press("Enter")
        self.page.wait_for_function("(slug) => location.hash.endsWith('h=' + slug)", arg=deeper)
        self.assertFalse(self.is_folded("open-points"))
        self.assertIn(deeper, self.shown_slugs())
        landed()
        # a link on the page
        self.press("z", "m")
        self.page.evaluate("(slug) => document.querySelector('.page-body > p').insertAdjacentHTML('beforeend', '<a id=\"to-deeper\" href=\"#p=gibbs-sweep&h=' + slug + '\">deeper</a>')", deeper)
        self.page.evaluate("document.getElementById('reader').scrollTop = 0")
        self.page.click("#to-deeper")
        landed()
        self.assertFalse(self.is_folded("open-points"))
        # a URL typed in
        self.press("z", "m")
        self.page.evaluate("location.hash = '#p=gibbs-sweep&h=cost'")
        self.page.wait_for_timeout(150)
        self.press("z", "m")
        self.page.evaluate("(slug) => (location.hash = '#p=gibbs-sweep&h=' + slug)", deeper)
        landed()
        self.assertFalse(self.is_folded("open-points"))

    def test_brackets_step_through_shown_headings_only(self):
        self.open("p=gibbs-sweep")
        self.press("z", "m")
        self.press("]")
        self.page.wait_for_function("location.hash.endsWith('h=cost')")
        self.press("]")
        self.page.wait_for_function("location.hash.endsWith('h=open-points')")
        self.press("]")  # the h3 under it is folded away: no next heading
        self.page.wait_for_timeout(200)
        self.assertTrue(self.hash().endswith("h=open-points"))
        self.assertTrue(self.is_folded("open-points"))  # a step lands on a folded heading without opening it
        self.press("[")
        self.page.wait_for_function("location.hash.endsWith('h=cost')")

    def test_leaving_the_page_and_coming_back_shows_it_unfolded(self):
        self.open("p=p-bit-array")
        self.press("z", "m")
        self.assertTrue(self.is_folded("area"))
        self.assertTrue(self.page.is_visible(".references li"))  # not the body's: never folded
        self.assertTrue(self.page.is_visible(".mentioned-by summary"))
        self.page.click('.page-body > p a.page-link:has-text("gibbs")')
        self.page.wait_for_selector('h1:has-text("Gibbs sweep")')
        self.assertEqual(self.page.locator(".fold-body[hidden]").count(), 0)
        self.page.go_back()
        self.page.wait_for_selector('h1:has-text("p-bit array")')
        self.assertEqual(self.page.locator(".fold-body[hidden]").count(), 0)

    def test_the_anchor_on_a_folded_heading_still_goes_and_copies(self):
        self.open("p=gibbs-sweep")
        self.press("z", "m")
        self.page.hover('[data-slug="open-points"]')
        self.page.click('[data-slug="open-points"] .anchor')
        self.page.wait_for_function("location.hash === '#p=gibbs-sweep&h=open-points'")
        self.page.wait_for_selector("#toast:not([hidden])")
        self.assertIn("Link", self.page.inner_text("#toast"))
        self.assertTrue(self.is_folded("open-points"))  # the anchor goes; it does not open the fold

    # ==== link hints (fd) ====

    def hint_badges(self):
        """The shown badges: their labels, and the href (a link), data-ref (a citation) or text (a fold's summary) of what each sits on (starting at its left, top)."""
        return self.page.evaluate("""() => {
            const followables = Array.from(document.querySelectorAll('a[href], button.cite, details > summary'));
            return Array.from(document.querySelectorAll('.hints .hint:not([hidden])')).map((badge) => {
                const style = badge.style;
                const left = parseFloat(style.left), top = parseFloat(style.top);
                const followable = followables.find((candidate) => { const box = candidate.getClientRects()[0];
                    return box && Math.abs(box.left - left) < 0.5 && Math.abs(box.top - top) < 0.5; });
                return { label: badge.textContent, left: left, top: top,
                         href: followable ? followable.getAttribute('href') : null,
                         ref: followable ? followable.dataset.ref || null : null,
                         summary: followable && followable.matches('summary') ? followable.textContent : null };
            });
        }""")

    def visible_links(self, scope):
        """The links in `scope` a reader can see in the window, the heading marks left out."""
        return self.page.evaluate("""(scope) => Array.from(document.querySelectorAll(scope + ' a[href]:not(.anchor)')).filter((link) => {
            const box = link.getClientRects()[0];
            const layout = document.getElementById('layout').getBoundingClientRect();
            return box && link.checkVisibility() && !link.closest('[hidden]') && box.top >= layout.top && box.bottom <= layout.bottom;
        }).map((link) => link.getAttribute('href'))""", scope)

    def test_fd_labels_only_the_links_in_view(self):
        self.open("p=gibbs-sweep")
        self.press("z", "m")
        self.press("f", "d")
        badges = self.hint_badges()
        hrefs = [badge["href"] for badge in badges if not badge["ref"] and not badge["summary"]]
        self.assertTrue(any(badge["summary"] and badge["summary"].startswith("Mentioned by") for badge in badges))  # the fold's summary, not its links
        self.assertEqual(len(hrefs), len(set(hrefs)))  # one label per destination
        self.assertNotIn(None, hrefs)
        self.assertEqual(sorted(hrefs), sorted(set(self.visible_links("#reader"))))
        self.assertIn("#p=p-bit-array", hrefs)  # the tagline's link
        self.assertNotIn("#p=open-question", hrefs)  # folded away under Cost
        self.assertNotIn("#p=gibbs-sweep&h=open-points", hrefs)  # neither the folded link nor the heading's # mark
        self.assertNotIn("#", hrefs)  # not the top line's kind link
        self.assertGreater(self.page.locator(".mentioned-by a").count(), 0)  # in the closed fold, so none of the labelled
        self.assertEqual(self.visible_links(".mentioned-by"), [])
        labels = [badge["label"] for badge in badges]
        self.assertTrue(all(len(label) == 1 and label in "sadfjklewcmpgh" for label in labels))
        self.assertEqual(len(set(labels)), len(labels))
        self.assertEqual(labels[0], "s")  # top to bottom: the first is the tagline's
        # Scrolled past the tagline in a short window: its link is out of view, so unlabelled.
        self.page.keyboard.press("Escape")
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.press("z", "l")
        self.page.evaluate("document.querySelector('[data-slug=\"cost\"]').scrollIntoView()")
        self.page.wait_for_timeout(100)
        self.press("f", "d")
        hrefs = [badge["href"] for badge in self.hint_badges() if not badge["ref"] and not badge["summary"]]
        self.assertNotIn("#p=p-bit-array", hrefs)
        self.assertIn("#p=open-question", hrefs)
        self.assertEqual(sorted(hrefs), sorted(set(self.visible_links("#reader"))))

    def test_typing_a_label_follows_its_link(self):
        self.open("p=gibbs-sweep")
        self.press("f", "d")
        badge = next(badge for badge in self.hint_badges() if badge["href"] == "#p=p-bit-array")
        self.page.keyboard.press(badge["label"])
        self.page.wait_for_function("location.hash === '#p=p-bit-array'")
        self.page.wait_for_selector('h1:has-text("p-bit array")')
        self.assertEqual(self.page.locator(".hints").count(), 0)
        self.page.go_back()  # a page link is a history entry, as a click
        self.page.wait_for_selector('h1:has-text("Gibbs sweep")')

    def test_more_links_than_letters_get_two_letter_labels(self):
        self.open("p=gibbs-sweep")
        self.page.evaluate("""() => { const holder = document.querySelector('.page-body p');
            for (let index = 0; index < 20; index += 1) holder.prepend(Object.assign(document.createElement('a'), { href: '#p=open-question&h=heading-' + index, textContent: 'x' + index + ' ' })); }""")  # a heading each: each its own destination
        self.press("f", "d")
        labels = [badge["label"] for badge in self.hint_badges()]
        self.assertGreater(len(labels), 14)
        self.assertTrue(all(len(label) == 2 for label in labels))
        self.assertEqual(len(set(labels)), len(labels))
        injected = next(badge["label"] for badge in self.hint_badges() if badge["href"] == "#p=open-question&h=heading-0")
        first, second = injected[0], injected[1]
        self.page.keyboard.press(first)  # narrows: only the labels starting with it stay
        shown = [badge["label"] for badge in self.hint_badges()]
        self.assertTrue(shown and all(label.startswith(first) for label in shown))
        self.assertLess(len(shown), len(labels))
        self.assertEqual(self.page.locator(".hints .hint-typed").first.text_content(), first)
        self.page.keyboard.press(second)
        self.page.wait_for_function("location.hash.startsWith('#p=open-question')")
        self.assertEqual(self.page.locator(".hints").count(), 0)

    def test_escape_cancels_the_hints_and_its_key_goes_nowhere(self):
        self.open("p=gibbs-sweep")
        self.press("f", "d")
        self.assertGreater(self.page.locator(".hints .hint").count(), 0)
        self.page.keyboard.press("Escape")
        self.assertEqual(self.page.locator(".hints").count(), 0)
        self.assertEqual(self.hash(), "#p=gibbs-sweep")

    def test_a_letter_matching_no_label_cancels_and_does_nothing_else(self):
        self.open("p=gibbs-sweep")
        theme = self.page.evaluate("document.documentElement.dataset.theme")
        self.press("f", "d")
        self.assertLess(len(self.hint_badges()), 14)  # so the last letters of the alphabet match none
        self.page.keyboard.press("t")  # no label; not the theme key either
        self.assertEqual(self.page.locator(".hints").count(), 0)
        self.assertEqual(self.page.evaluate("document.documentElement.dataset.theme"), theme)
        self.press("f", "d")
        self.page.keyboard.press("h")  # in the alphabet, beyond the labels in use
        self.assertEqual(self.page.locator(".hints").count(), 0)
        self.assertEqual(self.hash(), "#p=gibbs-sweep")

    def test_a_scroll_cancels_the_hints(self):
        self.open_tall()
        self.press("f", "d")
        self.assertGreater(self.page.locator(".hints .hint").count(), 0)
        self.page.evaluate("document.getElementById('reader').scrollTop += 100")
        self.page.wait_for_function("!document.querySelector('.hints')")

    def test_with_the_pane_open_its_links_get_labels(self):
        self.open("p=p-bit-array")
        self.press("g", "m")
        self.press("f", "d")
        hrefs = [badge["href"] for badge in self.hint_badges()]
        pane = self.visible_links("#mentions-pane")
        self.assertTrue(pane)
        self.assertTrue(all(href in hrefs for href in pane))
        badge = next(badge for badge in self.hint_badges() if badge["href"] == "#p=first-argument")
        self.page.keyboard.press(badge["label"][0])
        if len(badge["label"]) > 1:
            self.page.keyboard.press(badge["label"][1])
        self.page.wait_for_function("location.hash === '#p=first-argument'")

    def inject_links(self, selector, hrefs):
        """Links put at the start of the first `selector`, in the order given."""
        self.page.evaluate("""([selector, hrefs]) => { const holder = document.querySelector(selector);
            hrefs.slice().reverse().forEach((href, index) => holder.prepend(Object.assign(document.createElement('a'), { href: href, textContent: 'injected ' + index + ' ' }))); }""",
                           [selector, hrefs])

    def test_three_citations_of_one_ref_get_one_label_on_the_first(self):
        self.open("p=p-bit-array")
        self.page.evaluate("""() => { const holder = document.querySelector('.page-body p');
            for (let index = 0; index < 3; index += 1) {
                const cite = document.querySelector('.page-body button.cite').cloneNode(true);
                holder.prepend(cite, ' '); } }""")
        first = self.page.evaluate("""() => {
            const layout = document.getElementById('layout').getBoundingClientRect();
            const starts = Array.from(document.querySelectorAll('#reader button.cite[data-ref="2024patel_pass"]'))
                .map((cite) => cite.getClientRects()[0]).filter((box) => box && box.top >= layout.top && box.bottom <= layout.bottom);
            starts.sort((one, other) => (Math.abs(one.top - other.top) > 3 ? one.top - other.top : one.left - other.left));
            return { count: starts.length, left: starts[0].left, top: starts[0].top };
        }""")
        self.assertGreaterEqual(first["count"], 3)
        self.press("f", "d")
        cited = [badge for badge in self.hint_badges() if badge["ref"] == "2024patel_pass"]
        self.assertEqual(len(cited), 1)
        self.assertAlmostEqual(cited[0]["left"], first["left"], delta=0.5)
        self.assertAlmostEqual(cited[0]["top"], first["top"], delta=0.5)

    def test_a_page_linked_twice_gets_one_label_and_another_heading_its_own(self):
        self.open("p=gibbs-sweep")
        self.inject_links(".page-body p", ["#p=berkeley-ref", "#p=berkeley-ref", "#p=berkeley-ref&h=the-chip", "#p=berkeley-ref&h=the-chip"])
        self.press("f", "d")
        hrefs = [badge["href"] for badge in self.hint_badges()]
        self.assertEqual(hrefs.count("#p=berkeley-ref"), 1)
        self.assertEqual(hrefs.count("#p=berkeley-ref&h=the-chip"), 1)

    def test_following_a_citation_label_goes_to_its_reference(self):
        self.open("p=p-bit-array")
        self.press("f", "d")
        badge = next(badge for badge in self.hint_badges() if badge["ref"] == "2024patel_pass")
        self.press(*badge["label"])
        entry = '.references li[data-ref="2024patel_pass"]'
        self.page.wait_for_selector(entry + ".flash")
        self.assertEqual(self.page.locator(".hints").count(), 0)
        self.page.wait_for_function("""(selector) => { const box = document.querySelector(selector).getBoundingClientRect();
            return box.top >= 0 && box.bottom <= window.innerHeight; }""", arg=entry)
        self.assertEqual(self.hash(), "#p=p-bit-array")

    def test_a_link_in_the_page_and_the_pane_gets_one_label(self):
        self.open("p=p-bit-array")
        self.press("g", "m")
        pane_href = self.page.locator("#mentions-pane a[href]").first.get_attribute("href")
        self.inject_links(".page-body p", [pane_href])
        self.assertEqual(self.page.evaluate("(href) => [document.querySelector('.page-body'), document.getElementById('mentions-pane')].map((scope) => Array.from(scope.querySelectorAll('a[href]')).some((link) => link.getAttribute('href') === href))", pane_href), [True, True])
        self.press("f", "d")
        hrefs = [badge["href"] for badge in self.hint_badges()]
        self.assertEqual(hrefs.count(pane_href), 1)

    def note_label(self, summary_text):
        """The label on the note whose summary contains `summary_text`."""
        return next(badge["label"] for badge in self.hint_badges() if badge["summary"] and summary_text in badge["summary"])

    def test_fd_on_a_note_toggles_it_without_a_route(self):
        self.open("p=gibbs-sweep")
        self.page.evaluate("document.querySelector('[data-slug=\"cost\"]').scrollIntoView()")
        self.page.wait_for_timeout(100)
        self.assertEqual([is_open for _, is_open in self.notes_open()][:2], [True, False])
        history = self.page.evaluate("history.length")
        self.press("f", "d")
        self.press(*self.note_label("Reads only"))  # open, so it closes
        self.assertEqual(self.page.locator(".hints").count(), 0)
        self.assertEqual([is_open for _, is_open in self.notes_open()][:2], [False, False])
        self.press("f", "d")
        self.press(*self.note_label("at length"))  # closed, so it opens
        self.assertEqual([is_open for _, is_open in self.notes_open()][:2], [False, True])
        self.assertTrue(self.page.is_visible('.note-body p:has-text("Line four")'))
        self.assertEqual(self.hash(), "#p=gibbs-sweep")
        self.assertEqual(self.page.evaluate("history.length"), history)

    def test_fd_on_mentioned_by_opens_it(self):
        self.open("p=p-bit-array")
        self.page.evaluate("document.querySelector('.mentioned-by').scrollIntoView()")
        self.page.wait_for_timeout(100)
        self.assertFalse(self.page.evaluate("document.querySelector('.mentioned-by details').open"))
        self.press("f", "d")
        label = next(badge["label"] for badge in self.hint_badges() if badge["summary"] and badge["summary"].startswith("Mentioned by"))
        self.press(*label)
        self.assertTrue(self.page.evaluate("document.querySelector('.mentioned-by details').open"))
        self.assertTrue(self.page.is_visible(".mentioned-by li"))
        self.assertEqual(self.hash(), "#p=p-bit-array")

    def test_fd_gives_a_note_out_of_view_no_label(self):
        self.open("p=gibbs-sweep")
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.page.evaluate("document.querySelector('[data-slug=\"open-points\"]').scrollIntoView()")
        self.page.wait_for_timeout(100)
        self.assertTrue(self.page.evaluate("document.querySelector('.page-body details.note > summary').getBoundingClientRect().bottom < 0"))
        self.press("f", "d")
        summaries = [badge["summary"] for badge in self.hint_badges() if badge["summary"]]
        self.assertFalse(any("Reads only" in summary for summary in summaries))

    # ==== cc: the file path ====

    def stub_clipboard(self, refuse=False):
        """navigator.clipboard as a list (window.copiedTexts), or one that refuses every write."""
        self.page.evaluate("(refuse) => { window.copiedTexts = []; Object.defineProperty(navigator, 'clipboard', { configurable: true,"
                           " value: { writeText: (copiedText) => refuse ? Promise.reject(new Error('refused'))"
                           " : (window.copiedTexts.push(copiedText), Promise.resolve()) } }); }", refuse)

    def copied_by_cc(self):
        self.page.evaluate("document.getElementById('toast').hidden = true")
        self.press("c", "c")
        self.page.wait_for_selector("#toast:not([hidden])")
        return self.page.evaluate("window.copiedTexts"), self.page.inner_text("#toast")

    def test_cc_copies_the_pages_file_path_absolute_from_the_site(self):
        root = self.site.parent.resolve().as_posix()
        self.open("p=p-bit-array&h=area")
        self.stub_clipboard()
        self.assertEqual(self.copied_by_cc(), ([f"{root}/data/pages/hardware/p-bit-array.md"], "Path copied"))
        self.assertEqual(self.hash(), "#p=p-bit-array&h=area")  # copying goes nowhere
        self.open()
        self.stub_clipboard()
        self.assertEqual(self.copied_by_cc(), ([f"{root}/data/pages"], "Path copied"))

    def test_cc_in_the_bundle_copies_the_path_from_the_repo_root(self):
        self.open("p=gibbs-sweep", base=self.bundle)
        self.stub_clipboard()
        self.assertEqual(self.copied_by_cc(), (["data/pages/algorithm/gibbs-sweep.md"], "Path copied"))

    def test_cc_where_the_clipboard_refuses_shows_the_path(self):
        self.open("p=gibbs-sweep", base=self.bundle)
        self.stub_clipboard(refuse=True)
        copied, toast = self.copied_by_cc()
        self.assertEqual(copied, [])
        self.assertIn("data/pages/algorithm/gibbs-sweep.md", toast)

    def test_c_waits_for_its_second_key(self):
        self.open("p=gibbs-sweep")
        self.stub_clipboard()
        self.press("c", "j")  # cancelled: j neither copies nor scrolls
        self.page.wait_for_timeout(300)
        self.assertEqual(self.page.evaluate("window.copiedTexts"), [])
        self.assertEqual(self.scroll_top(), 0)

    # ==== printing ====

    def print_state(self):
        """Each heading fold's `hidden`, each note's and Mentioned by's open, and the reader's scroll."""
        return self.page.evaluate("""({
            folds: Array.from(document.querySelectorAll('.fold-body')).map((foldBody) => foldBody.getAttribute('hidden')),
            details: Array.from(document.querySelectorAll('#page details')).map((details) => details.open),
            scroll: document.getElementById('reader').scrollTop })""")

    def test_printing_opens_every_fold_and_hides_the_chrome_then_restores(self):
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.open("p=gibbs-sweep")
        self.press("g", "m")
        self.page.click('[data-slug="open-points"]')  # unfolded: a no-op click
        self.press("z", "m")
        self.page.click('[data-slug="cost"]')  # one fold open again, the others folded
        self.page.evaluate("document.getElementById('reader').scrollTop = 120")
        self.page.wait_for_timeout(100)
        before = self.print_state()
        self.assertIn(None, before["folds"])
        self.assertIn("until-found", before["folds"])
        self.assertEqual(before["details"][-1], False)  # Mentioned by, closed
        self.assertIn(True, before["details"])  # a short note, open
        self.page.emulate_media(media="print")
        self.page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
        printing = self.print_state()
        self.assertEqual(set(printing["folds"]), {None})
        self.assertEqual(set(printing["details"]), {True})
        shown = "(selector) => Array.from(document.querySelectorAll(selector)).some((element) => element.getClientRects().length > 0)"
        for selector in (".topbar", ".mentions-pane", ".mentions-divider", ".anchor", "#toast"):
            self.assertFalse(self.page.evaluate(shown, selector), selector)
        self.assertEqual(self.page.evaluate("getComputedStyle(document.querySelector('.page'), '::after').content"), "none")
        self.page.evaluate("window.dispatchEvent(new Event('afterprint'))")
        self.page.emulate_media(media="screen")
        self.assertEqual(self.print_state(), before)
        self.assertTrue(self.page.is_visible(".topbar"))
        self.assertTrue(self.page.is_visible(".mentions-pane"))

    def test_printing_in_dark_prints_light_figures_and_colours(self):
        self.open("p=gibbs-sweep")
        if self.page.evaluate("document.documentElement.dataset.theme") != "dark":
            self.page.keyboard.press("t")
        self.page.click('details.note summary:has-text("as a figure")')
        figure = 'details.note img.figure'
        self.assertTrue(self.page.get_attribute(figure, "src").endswith("sweep-dark.svg"))
        self.page.emulate_media(media="print")
        self.page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
        self.assertTrue(self.page.get_attribute(figure, "src").endswith("sweep-light.svg"))
        self.assertEqual(self.page.evaluate("getComputedStyle(document.querySelector('.page')).color"), "rgb(22, 24, 27)")  # tokens.css light --ink
        self.page.evaluate("window.dispatchEvent(new Event('afterprint'))")
        self.page.emulate_media(media="screen")
        self.assertTrue(self.page.get_attribute(figure, "src").endswith("sweep-dark.svg"))

    @staticmethod
    def pdf_text_runs_per_page(pdf):
        """How many text-showing operators (Tj, TJ) each page of Chromium's PDF draws, in page order."""
        objects = {number: body for number, body in re.findall(rb"(\d+) 0 obj(.*?)endobj", pdf, re.S)}
        runs = []
        for body in objects.values():
            if not re.search(rb"/Type\s*/Page\b", body):
                continue
            contents = objects[re.search(rb"/Contents\s+(\d+) 0 R", body).group(1)]
            stream = re.search(rb"stream\r?\n(.*)endstream", contents, re.S).group(1)
            operators = zlib.decompress(stream) if b"/FlateDecode" in contents else stream
            runs.append(len(re.findall(rb"\bT[jJ]\b", operators)))
        return runs

    def test_printing_ends_with_no_blank_page(self):
        for page_id in ("p-bit-array", "gibbs-sweep", "first-argument"):
            self.open("p=" + page_id)
            self.press("z", "m")
            runs = self.pdf_text_runs_per_page(self.page.pdf(format="A4"))
            self.assertGreater(len(runs), 0, page_id)
            self.assertTrue(all(runs), (page_id, runs))  # every page, the last too, draws text
        self.assertEqual(self.problems, [])

    def test_bundle_opens_alone(self):
        self.open("p=berkeley-ref", base=self.bundle)
        self.assertEqual(self.page.inner_text(".page-head h1"), "Berkeley chip")
        self.assertTrue(self.page.get_attribute("img.figure", "src").startswith("data:image/png;base64,"))


if __name__ == "__main__":
    unittest.main()
