# ABOUTME: Browser tests of present mode and of slides in reading mode, on the fixture with its deck and two pages in slides: `p` and the Present button in and out at the same place, the 16:9 canvas letterboxed, the diagrams drawn from the deck (plain boxes, the lit one in the accent, a returning block, quantities on the arrows, rows, a parent with no diagram, an equation its blocks answer, placeholders), the arrows walking the talk's path end to end (a page's slides, then its diagram, then its blocks: the top page's setup slides open the talk), the top diagram again before each top-level block lit on it, `g` `G` to the first and last stop and the walk on from every way of jumping (g, G, a click, an address), ↑ back, Esc doing nothing, the diagram's title as a slide's heading, groups drawn as frames around their blocks, the status line (the top-level block and the slide's number, the top's label on its page's slides, Backup off the talk), the corner's controls shown while the pointer moves, the page's title on a first slide that does not open with a heading, tables sized to fit and centred, content centred on a mostly empty slide, a short figure kept close to its line, a demo scaled to fit, a block with no page, term cards (a term and its legend symbol in one palette colour in both themes, on a slide fitted, printed, in the bundle), page links (to a slide, to a reference part) and Back, link hints on the canvas, the theme, a qa page's canvas washed in its kind's colour, the bundle; reading mode's slides, rules, Reference divider and the deck's diagrams on its first page.
# ABOUTME: Entry point: `just test-all` (with the rest of the browser suite); under plain `just test` it skips.
import unittest
from pathlib import Path

from browser_case import BrowserCase
from site_fixture import PAGES, PRESENT_OVERRIDES, tall_demo, write_data

# The talk's path over the fixture's deck (site_fixture.PRESENT_OVERRIDES); its top page has no slides, so the walk opens on the top diagram.
PATH = ["#p=first-argument&s=diagram", "#p=p-bit-array&s=1", "#p=p-bit-array&s=2", "#p=first-argument&s=diagram&lit=gibbs-sweep",
        "#p=gibbs-sweep&s=diagram", "#p=clock-tree&s=1", "#p=first-argument&s=diagram&lit=open-question", "#p=open-question&s=reference"]
DEMO_HEIGHT = 1200  # taller than the canvas, so it must scale down


class Present(BrowserCase):
    """The fixture with a deck and slides, presented."""

    @classmethod
    def data_root(cls, root: Path) -> Path:
        return write_data(root, {**PRESENT_OVERRIDES, "demos/share.html": tall_demo(DEMO_HEIGHT)})

    def present(self, hash_text, base=None):
        """Open a stop of the talk and wait until its canvas has settled."""
        self.open(hash_text.lstrip("#"), base)
        self.settled()

    def settled(self):
        self.page.wait_for_selector("#present .present-canvas[data-settled]")
        self.page.wait_for_timeout(50)

    def press(self, key):
        self.page.keyboard.press(key)
        self.settled()

    def hash(self):
        return self.page.evaluate("location.hash")

    def diagram_blocks(self):
        """Each block of the diagram on the canvas: its label and whether it is lit."""
        return self.page.evaluate("""Array.from(document.querySelectorAll('#present .deck-block')).map((block) => [
            block.getAttribute('aria-label'), block.classList.contains('lit') ? 'lit' : ''])""")

    def status(self):
        """The status line's text under the slide or reference part on the canvas."""
        return self.page.text_content("#present .present-status")

    # ==== in and out ====

    def test_p_opens_the_top_diagram_on_a_16_9_canvas_letterboxed_in_the_window(self):
        self.page.set_viewport_size({"width": 1000, "height": 900})
        self.open("p=first-argument")
        self.assertFalse(self.page.is_visible("#present"))
        self.page.keyboard.press("p")
        self.settled()
        self.assertEqual(self.hash(), "#p=first-argument&s=diagram")
        canvas = self.page.evaluate("(() => { const box = document.querySelector('.present-canvas').getBoundingClientRect();"
                                    " return [box.left, box.top, box.width, box.height]; })()")
        self.assertAlmostEqual(canvas[2], 1000, delta=1)
        self.assertAlmostEqual(canvas[2] / canvas[3], 16 / 9, delta=0.01)
        self.assertAlmostEqual(canvas[1], (900 - canvas[3]) / 2, delta=1)  # letterboxed: centred, bands above and below
        self.assertEqual(self.diagram_blocks(), [["Array", "lit"], ["Sweep", ""], ["Question", ""]])
        self.assertEqual(self.page.text_content("#present .present-diagram h2"), "Fixture chain")
        self.assertEqual(self.page.locator("#present .deck-block-behind").count(), 0)  # every block one plain box
        self.assertEqual(self.page.locator("#present .deck-arrow").count(), 3)  # one between the two, two around the loop

    def test_the_present_button_and_the_page_control(self):
        self.open("p=gibbs-sweep")
        self.page.click("#open-present")
        self.settled()
        self.assertEqual(self.hash(), "#p=first-argument&s=diagram")  # a page with no slides: the talk's start
        self.page.click("#present .deck-block[aria-label='Array']")
        self.settled()
        self.assertEqual(self.hash(), "#p=p-bit-array&s=1")
        self.page.click("#present .present-leave")
        self.page.wait_for_selector("#present", state="hidden")
        self.assertEqual(self.hash(), "#p=p-bit-array")

    def test_p_drops_to_the_page_at_the_slide_and_back(self):
        self.page.set_viewport_size({"width": 1000, "height": 400})
        self.present("p=p-bit-array&s=2")
        self.page.keyboard.press("p")
        self.page.wait_for_selector("#present", state="hidden")
        self.page.wait_for_timeout(150)
        self.assertEqual(self.hash(), "#p=p-bit-array")
        rule = self.page.evaluate("document.querySelector('.slide-break[data-slide=\"2\"]').getBoundingClientRect().top"
                                  " - document.getElementById('reader').getBoundingClientRect().top")
        self.assertAlmostEqual(rule, 0, delta=2)
        self.page.keyboard.press("p")
        self.settled()
        self.assertEqual(self.hash(), "#p=p-bit-array&s=2")
        # Read further, into the reference part: `p` returns to the stop it left from.
        self.page.keyboard.press("p")
        self.page.wait_for_selector("#present", state="hidden")
        self.page.evaluate("document.getElementById('reader').scrollTop = document.querySelector('.reference-break').offsetTop")
        self.page.keyboard.press("p")
        self.settled()
        self.assertEqual(self.hash(), "#p=p-bit-array&s=2")

    # ==== walking the talk ====

    def test_arrows_walk_the_path_end_to_end_and_back(self):
        self.present(PATH[0])
        walked = [self.hash()]
        for key in ("ArrowRight", "Space", "PageDown", "ArrowDown", "ArrowRight", "ArrowRight", "ArrowRight", "ArrowRight"):
            self.press(key)
            walked.append(self.hash())
        self.assertEqual(walked, PATH + [PATH[-1]])  # the end: forward stays
        back = []
        for key in ("ArrowLeft", "Shift+Space", "PageUp", "ArrowUp", "ArrowLeft", "ArrowUp", "ArrowLeft", "ArrowLeft"):
            self.press(key)
            back.append(self.hash())
        self.assertEqual(back, list(reversed(PATH[:-1])) + [PATH[0]])

    def test_the_top_diagram_shows_again_before_each_top_level_block_lit_on_it_forward_and_back(self):
        lit_on = {PATH[0]: "Array", PATH[3]: "Sweep", PATH[6]: "Question"}
        self.present(PATH[0])
        for direction, keys in (("forward", ["ArrowRight"] * 7), ("back", ["ArrowLeft"] * 7)):
            for key in [None] + keys:
                if key:
                    self.press(key)
                if self.hash() in lit_on:
                    self.assertEqual([label for label, lit in self.diagram_blocks() if lit], [lit_on[self.hash()]], (direction, self.hash()))
                    self.assertEqual(self.page.text_content("#present .present-diagram h2"), "Fixture chain")
        self.present(PATH[3])  # opened by its address: that stop, lit on its block
        self.assertEqual(self.diagram_blocks(), [["Array", ""], ["Sweep", "lit"], ["Question", ""]])
        self.press("ArrowRight")  # forward enters the lit block
        self.assertEqual(self.hash(), PATH[4])
        self.present("p=first-argument&s=diagram&lit=p-bit-array")  # the top diagram unlit serves the first block: no stop of its own
        self.assertEqual(self.hash(), PATH[0])
        self.assertEqual(self.page.locator("#present .deck-diagram").count(), 1)
        self.page.click("#present .deck-block[aria-label='Question']")  # a click still goes to the block itself
        self.settled()
        self.assertEqual(self.hash(), PATH[-1])

    def test_g_and_G_go_to_the_first_and_last_stop_and_the_walk_goes_on_after_every_jump(self):
        def walk_from_here():
            """Forward, back, forward again from the stop on the canvas: each lands where the path says."""
            start = self.hash()
            forward = min(PATH.index(start) + 1, len(PATH) - 1)  # the end: forward stays
            expected = [PATH[forward], PATH[forward - 1], PATH[forward]]
            walked = []
            for key in ("ArrowRight", "ArrowLeft", "ArrowRight"):
                self.press(key)
                walked.append(self.hash())
            self.assertEqual(walked, expected, start)

        self.present(PATH[5])
        self.press("g")
        self.assertEqual(self.hash(), PATH[0])
        self.assertEqual([label for label, lit in self.diagram_blocks() if lit], ["Array"])
        walk_from_here()
        self.press("G")
        self.assertEqual(self.hash(), PATH[-1])
        walk_from_here()
        for _ in range(3):
            self.press("Shift+Space")  # back past the question and the clock onto the sweep's diagram
        self.assertEqual(self.hash(), PATH[4])
        self.page.click("#present .deck-block[aria-label='Clock']")  # a click on a diagram
        self.settled()
        self.assertEqual(self.hash(), PATH[5])
        walk_from_here()
        self.present(PATH[6])
        self.page.click("#present .deck-block[aria-label='Array']")  # a click on the top diagram shown again
        self.settled()
        self.assertEqual(self.hash(), PATH[1])
        walk_from_here()
        for stop in (PATH[0], PATH[3], PATH[4], PATH[6], PATH[7]):  # opened by its address
            self.present(stop)
            walk_from_here()
        self.present(PATH[5])
        self.page.keyboard.press("Escape")  # Esc does nothing while presenting
        self.page.wait_for_timeout(150)
        self.assertEqual(self.hash(), PATH[5])
        walk_from_here()

    def test_the_status_line_names_the_top_level_block_and_the_slides_number_in_it(self):
        for stop, status in (("p=p-bit-array&s=1", "Array 1"), ("p=p-bit-array&s=2", "Array 2"),
                             ("p=clock-tree&s=1", "Sweep 1"),  # under the sweep, its diagram not counted
                             ("p=open-question&s=reference", "Question 1"),  # a reference part on the path counts
                             ("p=p-bit-array&s=reference", "Array"),  # of a block, off the path: no number
                             ("p=table-slides&s=2", "Backup"), ("p=berkeley-ref&s=reference", "Backup")):  # off the talk
            self.present(stop)
            self.assertEqual(self.status(), status, stop)
        self.assertEqual(self.page.locator("#present .present-status :is(a, button)").count(), 0)  # not clickable
        self.present(PATH[0])
        self.assertEqual(self.page.locator("#present .present-status").count(), 0)  # none on a diagram

    def test_the_status_line_sits_under_the_slide_at_the_canvas_foot_right(self):
        self.present("p=table-slides&s=2")  # a slide whose table overflows: the status line still shows under it
        boxes = self.page.evaluate("""(() => { const box = (selector) => document.querySelector(selector).getBoundingClientRect();
            const canvas = box('#present .present-canvas'), slide = box('#present .present-slide'), text = box('#present .present-status span');
            return { slideBottom: slide.bottom, top: text.top, bottom: canvas.bottom - text.bottom, right: canvas.right - text.right,
                     size: getComputedStyle(document.querySelector('#present .present-status')).fontSize }; })()""")
        self.assertGreaterEqual(boxes["top"], boxes["slideBottom"] - 1)
        self.assertLess(boxes["bottom"], 40)
        self.assertLess(boxes["right"], 120)
        self.assertEqual(boxes["size"], "20px")

    def test_a_qa_page_washes_the_canvas_in_its_kinds_colour(self):
        canvas_kind = "document.querySelector('#present .present-canvas').dataset.kind || null"
        canvas_background = "getComputedStyle(document.querySelector('#present .present-canvas')).backgroundColor"
        self.present("p=p-bit-array&s=1")
        self.assertEqual(self.page.evaluate(canvas_kind), "hardware")
        plain = self.page.evaluate(canvas_background)
        self.present("p=open-question&s=reference")
        self.assertEqual(self.page.evaluate(canvas_kind), "open")  # a reference part carries its page's kind too
        self.assertEqual(self.page.evaluate(canvas_background), plain)  # only qa is washed
        self.present(PATH[0])
        self.assertIsNone(self.page.evaluate(canvas_kind))  # a diagram has no kind
        # The fixture has no qa kind: mark the canvas as one, in the hardware kind's colour.
        self.page.evaluate("(() => { const canvas = document.querySelector('#present .present-canvas');"
                           " canvas.dataset.kind = 'qa'; canvas.style.setProperty('--kind-colour', 'var(--cat-1)'); })()")
        self.assertNotEqual(self.page.evaluate(canvas_background), plain)

    def test_the_corner_controls_show_only_while_the_pointer_moves(self):
        self.present(PATH[1])
        opacity = "getComputedStyle(document.querySelector('#present .present-controls')).opacity"
        self.page.wait_for_function(opacity + " === '0'", timeout=4000)  # hidden, once a pointer moved by an earlier test rests
        self.page.mouse.move(400, 300)
        self.page.mouse.move(420, 310)
        self.page.wait_for_function(opacity + " === '1'", timeout=2000)
        self.page.wait_for_function(opacity + " === '0'", timeout=4000)  # faded after the pointer rests
        self.page.keyboard.press("ArrowRight")  # the keys walk whatever the controls show
        self.settled()
        self.assertEqual(self.hash(), PATH[2])

    # ==== plain boxes and what the blocks carry ====

    def colour_of(self, token):
        return self.page.evaluate("(token) => { const probe = document.createElement('span'); probe.style.color = 'var(--' + token + ')';"
                                  " document.body.appendChild(probe); const colour = getComputedStyle(probe).color; probe.remove(); return colour; }", token)

    def test_a_diagrams_title_is_set_as_a_slides_heading(self):
        self.present("p=p-bit-array&s=2")  # a slide opening with its own heading
        slide = self.page.evaluate("(() => { const heading = document.querySelector('#present .slide-body h2'); const box = heading.getBoundingClientRect();"
                                   " return [getComputedStyle(heading).font, Math.round(box.left), Math.round(box.top)]; })()")
        self.present(PATH[0])
        diagram = self.page.evaluate("(() => { const heading = document.querySelector('#present .present-diagram h2'); const range = document.createRange();"
                                     " range.selectNodeContents(heading); const box = range.getBoundingClientRect();"
                                     " return [getComputedStyle(heading).font, Math.round(box.left), Math.round(heading.getBoundingClientRect().top)]; })()")
        self.assertEqual(diagram, slide)

    def test_every_block_is_a_plain_box_but_the_lit_one_in_the_accent_and_no_legend(self):
        self.present(PATH[0])
        strokes = self.page.evaluate("Object.fromEntries(Array.from(document.querySelectorAll('#present .deck-block')).map((block) =>"
                                     " [block.getAttribute('aria-label'), getComputedStyle(block.querySelector('.deck-block-box')).stroke]))")
        self.assertEqual(strokes, {"Array": self.colour_of("accent"), "Sweep": self.colour_of("ink-2"), "Question": self.colour_of("ink-2")})
        self.assertEqual(self.page.locator("#present .deck-diagram text:not(.deck-block-label), #present .deck-diagram tspan:not(.deck-block-label tspan)").count(), 0)

    def test_what_a_block_carries_is_written_on_its_outgoing_arrow_which_holds_it(self):
        self.present(PATH[0])
        carried = self.page.evaluate("""Array.from(document.querySelectorAll('#present .deck-carries')).map((label) => {
            const room = label.parentElement; return { text: label.querySelector('.katex-html').textContent.replace(/\u200b/g, ''), fits: label.scrollWidth <= room.width.baseVal.value + 1,
              math: Boolean(label.querySelector('.katex')) }; })""")
        self.assertEqual(carried, [{"text": "si", "fits": True, "math": True}, {"text": "hi", "fits": True, "math": True}])
        gap = self.page.evaluate("""(() => { const box = (label) => document.querySelector('#present .deck-block[aria-label="' + label + '"] .deck-block-box').getBBox();
            return box('Sweep').x - (box('Array').x + box('Array').width); })()""")
        label = self.page.evaluate("document.querySelector('#present .deck-carries').parentElement.width.baseVal.value")
        self.assertGreater(gap, label)

    # ==== a slide ====

    def test_the_pages_title_shows_on_a_first_slide_without_a_heading_only(self):
        self.present("p=p-bit-array&s=1")
        self.assertEqual(self.page.inner_text("#present .slide-title"), "p-bit array")
        self.press("ArrowRight")
        self.assertEqual(self.page.locator("#present .slide-title").count(), 0)
        self.assertEqual(self.page.inner_text("#present .slide-body h2"), "Area")
        self.present("p=clock-tree&s=1")
        self.assertEqual(self.page.locator("#present .slide-title").count(), 0)
        self.assertEqual(self.page.locator("#present .anchor:visible").count(), 0)

    def test_a_demo_taller_than_the_canvas_scales_to_fit_and_still_works(self):
        self.present("p=clock-tree&s=1")
        fit = self.page.evaluate("""(() => { const canvas = document.querySelector('.present-canvas');
            const scale = canvas.getBoundingClientRect().width / canvas.offsetWidth;
            const holder = document.querySelector('#present .demo-holder').getBoundingClientRect();
            const body = document.querySelector('#present .slide-body');
            return { holderBottom: (holder.bottom - canvas.getBoundingClientRect().top) / scale, canvasHeight: canvas.offsetHeight,
                     frameHeight: document.querySelector('#present iframe.demo').offsetHeight,
                     overflow: body.scrollHeight - body.clientHeight }; })()""")
        self.assertEqual(fit["frameHeight"], DEMO_HEIGHT + 2)  # laid out at its own height, inside its border
        self.assertLess(fit["holderBottom"], fit["canvasHeight"])
        self.assertLessEqual(fit["overflow"], 0)
        self.page.frame_locator("#present iframe.demo").locator("#share").fill("70")
        self.assertEqual(self.page.frame_locator("#present iframe.demo").locator("#shown").inner_text(), "70")

    def slide_layout(self):
        """The slide's table size, overflow and the boxes of its title, table, caption and first and last parts, canvas px."""
        return self.page.evaluate("""(() => {
            const body = document.querySelector('#present .slide-body');
            const box = (element) => { if (!element) return null; const rect = element.getBoundingClientRect();
              return { left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom }; };
            const scale = document.querySelector('.present-canvas').getBoundingClientRect().width / 1600;
            const inCanvas = (rect) => rect && Object.fromEntries(Object.entries(rect).map(([key, value]) => [key, Math.round(value / scale)]));
            return { tableSize: getComputedStyle(body).getPropertyValue('--fit-size'), overflow: body.scrollHeight - body.clientHeight,
                     body: inCanvas(box(body)), title: inCanvas(box(body.firstElementChild)), table: inCanvas(box(body.querySelector('table'))),
                     caption: inCanvas(box(body.querySelector('h3'))), second: inCanvas(box(body.children[1])),
                     last: inCanvas(box(body.lastElementChild)), figure: inCanvas(box(body.querySelector('p:has(> img.figure)'))),
                     titleText: body.querySelector('.slide-title') ? body.querySelector('.slide-title').textContent : null }; })()""")

    def test_a_short_table_is_set_large_and_centred_under_the_pages_title(self):
        self.present("p=table-slides&s=1")
        layout = self.slide_layout()
        self.assertEqual(layout["titleText"], "Table slides")  # the slide opens with a units caption, no heading of its own
        self.assertEqual(layout["tableSize"], "0.85em")
        centre = (layout["body"]["left"] + layout["body"]["right"]) / 2
        self.assertAlmostEqual((layout["table"]["left"] + layout["table"]["right"]) / 2, centre, delta=2)
        self.assertLess(layout["table"]["right"] - layout["table"]["left"], 1000)
        self.assertGreater(layout["caption"]["top"] - layout["title"]["bottom"], 100)  # centred below the title, not under it

    def test_a_table_too_long_for_the_smallest_size_overflows_at_that_size(self):
        self.present("p=table-slides&s=2")
        layout = self.slide_layout()
        self.assertEqual(layout["tableSize"], "0.55em")
        self.assertGreater(layout["overflow"], 0)  # left over, for the fit check to report

    def test_a_mostly_empty_slide_centres_its_content_under_its_heading(self):
        self.present("p=table-slides&s=3")
        layout = self.slide_layout()
        above = layout["second"]["top"] - layout["title"]["bottom"]
        below = layout["body"]["bottom"] - layout["last"]["bottom"]
        self.assertGreater(above, 150)
        self.assertAlmostEqual(above, below, delta=40)
        self.assertLess(layout["title"]["top"] - layout["body"]["top"], 5)  # the heading stays at the top

    def test_a_short_figure_keeps_the_line_under_it_close(self):
        self.present("p=table-slides&s=4")
        layout = self.slide_layout()
        self.assertLess(layout["last"]["top"] - layout["figure"]["bottom"], 40)
        self.assertGreater(layout["figure"]["top"] - layout["body"]["top"], 50)  # centred, not at the top

    # ==== term cards ====

    def term_colours(self, scope):
        """Within `scope`: each term of the card's equation, each legend row's symbol and each term after the card, as
        [key or class, computed colour]; and the theme's --term-1 … --term-6 as computed colours."""
        return self.page.evaluate("""(scope) => {
            const root = document.querySelector(scope);
            const colour = (element) => getComputedStyle(element).color;
            const probe = document.createElement('span');
            document.body.appendChild(probe);
            const palette = [1, 2, 3, 4, 5, 6].map((index) => { probe.style.color = 'var(--term-' + index + ')'; return getComputedStyle(probe).color; });
            probe.remove();
            const card = root.querySelector('.term-card');
            return { palette: palette,
                     equation: Array.from(card.querySelectorAll('.term-card-equation .term')).map((term) => [Array.from(term.classList).filter((name) => name !== 'enclosing').join(' '), colour(term)]),
                     legend: Array.from(card.querySelectorAll('.term-card-legend dt')).map((row) => [row.dataset.term, colour(row.querySelector('.term'))]),
                     after: Array.from(card.parentElement.querySelectorAll(':scope > p .term')).map((term) => [Array.from(term.classList).filter((name) => name !== 'enclosing').join(' '), colour(term)]) };
        }""", scope)

    def test_a_term_and_its_legend_symbol_share_a_colour_from_the_palette_in_both_themes(self):
        for _ in ("first", "toggled"):
            for scope, opener in (("#present .slide-body", lambda: self.present("p=term-card&s=1")), ("#page .page-body", lambda: self.open("p=term-card"))):
                opener()
                colours = self.term_colours(scope)
                palette = colours["palette"]
                self.assertEqual(colours["equation"], [["term term-1", palette[0]], ["term term-2", palette[1]], ["term term-3", palette[2]]], scope)
                self.assertEqual(colours["legend"], [["lateral", palette[0]], ["sink", palette[1]], ["source", palette[2]]], scope)
                self.assertEqual(colours["after"], [["term term-2", palette[1]]], scope)  # the closing line's \term{sink}
                self.assertEqual(len(set(palette)), 6)
                self.assertEqual(self.page.locator(scope + " .math-error").count(), 0)
            theme = self.page.evaluate("document.documentElement.dataset.theme")
            self.page.keyboard.press("t")
            self.assertNotEqual(self.page.evaluate("document.documentElement.dataset.theme"), theme)
        # the legend shows the term's own TeX from the equation, or the row's symbol: one mrow each, not retyped
        self.assertEqual(self.page.locator("#page .term-card-legend dt .katex-html").all_text_contents()[0].replace("\u200b", ""), "K∇T")

    def test_a_pinned_key_keeps_its_slot_and_the_others_take_the_lowest_free(self):
        self.present("p=term-card&s=3")
        colours = self.term_colours("#present .slide-body")
        self.assertEqual(colours["legend"], [["weight", colours["palette"][2]], ["field", colours["palette"][0]]])
        self.assertEqual([classes for classes, _ in colours["equation"]], ["term term-3", "term term-1"])

    def test_the_unknown_is_red_inside_its_term_in_the_legend_and_inline_while_the_rest_keeps_the_terms_colour(self):
        for _ in ("first", "toggled"):
            for scope, opener in (("#present .slide-body", lambda: self.present("p=term-card&s=4")), ("#page .page-body", lambda: self.open("p=term-card"))):
                opener()
                # each term holding the unknown, in the equation and the legend: [its class, the unknown's colours,
                # the colours of its other glyphs]; and the unknown in the line under the card
                found = self.page.evaluate("""(scope) => {
                    const card = Array.from(document.querySelectorAll(scope + ' .term-card')).find((each) => each.querySelector('.unknown'));
                    const colours = (elements) => Array.from(new Set(elements.map((element) => getComputedStyle(element).color)));
                    const glyphs = (term) => Array.from(term.querySelectorAll('span')).filter((span) => !span.children.length && span.textContent.trim());
                    const split = (term) => [Array.from(term.classList).filter((name) => name !== 'enclosing').join(' '),
                                             colours(glyphs(term).filter((glyph) => glyph.closest('.unknown'))),
                                             colours(glyphs(term).filter((glyph) => !glyph.closest('.unknown')))];
                    return { equation: Array.from(card.querySelectorAll('.term-card-equation .term')).filter((term) => term.querySelector('.unknown')).map(split),
                             legend: Array.from(card.querySelectorAll('.term-card-legend dt .term')).filter((term) => term.querySelector('.unknown')).map(split),
                             inline: colours(Array.from(card.parentElement.querySelectorAll(':scope > p .unknown')).flatMap(glyphs)),
                             errors: document.querySelectorAll(scope + ' .math-error').length };
                }""", scope)
                red, teal, purple = self.colour_of("unknown"), self.colour_of("term-1"), self.colour_of("term-2")
                both = [["term term-1", [red], [teal]], ["term term-2", [red], [purple]]]
                self.assertEqual(found["equation"], both, scope)
                self.assertEqual(found["legend"], both, scope)
                self.assertEqual(found["inline"], [red], scope)
                self.assertEqual(found["errors"], 0, scope)
                self.assertNotIn(red, [self.colour_of(f"term-{index}") for index in range(1, 7)])
            theme = self.page.evaluate("document.documentElement.dataset.theme")
            self.page.keyboard.press("t")
            self.assertNotEqual(self.page.evaluate("document.documentElement.dataset.theme"), theme)

    def legend_rows(self, scope):
        """Each legend row of the cards within `scope`: its key (None for a plain row), the colour of each glyph of its
        symbol outside and inside the unknown, its meaning's colour, the right edge of its symbol and the left of its
        meaning; and the number of items of each list left on the slide outside any card."""
        return self.page.evaluate("""(scope) => {
            const colours = (elements) => Array.from(new Set(elements.map((element) => getComputedStyle(element).color)));
            const glyphs = (row) => Array.from(row.querySelectorAll('.katex-html span')).filter((span) => !span.children.length && span.textContent.trim());
            return { cards: Array.from(document.querySelectorAll(scope + ' .term-card')).map((card) => Array.from(card.querySelectorAll('.term-card-legend dt')).map((symbol) => {
                         const meaning = symbol.nextElementSibling;
                         return { key: symbol.dataset.term || null, plain: symbol.classList.contains('term-card-plain'),
                                  ink: colours(glyphs(symbol).filter((glyph) => !glyph.closest('.unknown'))),
                                  red: colours(glyphs(symbol).filter((glyph) => glyph.closest('.unknown'))),
                                  meaning: getComputedStyle(meaning).color,
                                  right: Math.round(symbol.querySelector('.katex').getBoundingClientRect().right),
                                  left: Math.round(meaning.getBoundingClientRect().left) }; })),
                     lists: Array.from(document.querySelectorAll(scope + ' > ul')).map((list) => list.children.length),
                     errors: document.querySelectorAll(scope + ' .math-error').length };
        }""", scope)

    def test_a_plain_row_sits_in_the_legends_grid_in_ink_in_the_authors_order(self):
        self.present("p=term-card&s=5")
        found = self.legend_rows("#present .slide-body")
        ink, ink_2, red, teal = self.colour_of("ink"), self.colour_of("ink-2"), self.colour_of("unknown"), self.colour_of("term-1")
        [rows] = found["cards"]
        self.assertEqual([(row["key"], row["plain"]) for row in rows], [(None, True), ("lateral", False), (None, True), (None, True)])
        self.assertEqual([(row["ink"], row["red"]) for row in rows], [([], [red]), ([teal], [red]), ([ink], []), ([ink], [])])
        self.assertEqual({row["meaning"] for row in rows}, {ink_2})
        self.assertEqual(len({row["right"] for row in rows}), 1, rows)  # one symbol column, right-aligned
        self.assertEqual(len({row["left"] for row in rows}), 1, rows)   # one meaning column
        self.assertEqual(found["errors"], 0)
        layout = self.page.evaluate("""(() => { const body = document.querySelector('#present .slide-body').getBoundingClientRect();
            const heading = document.querySelector('#present .slide-body h2').getBoundingClientRect();
            const card = document.querySelector('#present .term-card').getBoundingClientRect();
            return { above: card.top - heading.bottom, below: body.bottom - card.bottom }; })()""")
        self.assertAlmostEqual(layout["above"], layout["below"], delta=40)  # a card ending the slide is centred too

    def test_plain_rows_alone_make_an_equation_with_no_term_a_card_and_a_list_that_only_begins_with_one_stays_a_list(self):
        self.present("p=term-card&s=6")
        found = self.legend_rows("#present .slide-body")
        ink = self.colour_of("ink")
        self.assertEqual([[(row["key"], row["ink"]) for row in rows] for rows in found["cards"]], [[(None, [ink]), (None, [ink])]])
        self.assertEqual(found["lists"], [2])
        self.assertEqual(found["errors"], 0)

    def test_a_crowded_card_on_a_slide_steps_its_legend_down_until_the_slide_fits(self):
        self.present("p=term-card&s=2")
        layout = self.slide_layout()
        size = float(layout["tableSize"].replace("em", ""))
        self.assertLess(size, 0.85)
        self.assertGreaterEqual(size, 0.55)
        self.assertLessEqual(layout["overflow"], 0)
        self.present("p=term-card&s=1")
        self.assertEqual(self.slide_layout()["tableSize"], "0.85em")  # room enough: the largest size

    def test_a_card_prints_light_on_one_piece_of_paper(self):
        self.open("p=term-card")
        if self.page.evaluate("document.documentElement.dataset.theme") != "dark":
            self.page.keyboard.press("t")  # presented dark, printed light
        on_screen = self.page.evaluate("getComputedStyle(document.querySelector('.term-card .term-1')).color")
        self.page.emulate_media(media="print")
        printed = self.page.evaluate("""(() => { const card = document.querySelector('.term-card');
            const probe = document.createElement('span'); probe.style.color = 'var(--term-1)'; document.body.appendChild(probe);
            const first = getComputedStyle(probe).color; probe.remove();
            return { visible: card.offsetHeight > 0, breakInside: getComputedStyle(card).breakInside,
                     term: getComputedStyle(card.querySelector('.term-1')).color, light: first }; })()""")
        self.page.emulate_media(media="screen")
        self.assertEqual((printed["visible"], printed["breakInside"]), (True, "avoid"))
        self.assertEqual(printed["term"], printed["light"])
        self.assertNotEqual(printed["term"], on_screen)

    def test_a_card_in_the_bundle(self):
        self.present("p=term-card&s=1", base=self.bundle)
        colours = self.term_colours("#present .slide-body")
        self.assertEqual([colour for _, colour in colours["legend"]], colours["palette"][:3])

    # ==== links ====

    def test_a_link_to_a_page_with_no_slides_opens_its_reference_part_at_the_heading_and_back_returns(self):
        self.present("p=p-bit-array&s=1")
        self.page.click('#present a.page-link:has-text("Berkeley chip › The chip")')
        self.settled()
        self.assertEqual(self.hash(), "#p=berkeley-ref&h=the-chip&s=reference")
        # The heading at the box's top, or as near as the box scrolls (the part is short).
        scroll = self.page.evaluate("""(() => { const box = document.querySelector('#present .present-scroll');
            const heading = box.querySelector('[data-slug="the-chip"]');
            return [box.scrollTop, Math.min(heading.offsetTop - 16, box.scrollHeight - box.clientHeight)]; })()""")
        self.assertGreater(scroll[0], 0)
        self.assertAlmostEqual(scroll[0], scroll[1], delta=1)
        self.assertEqual(self.status(), "Backup")
        self.press("H")  # and Back to where the presenter was
        self.assertEqual(self.hash(), "#p=p-bit-array&s=1")

    def test_a_link_to_a_heading_on_a_slide_opens_that_slide(self):
        self.present("p=clock-tree&s=1")
        self.page.click('#present a.page-link:has-text("p-bit array › Area")')
        self.settled()
        self.assertEqual(self.hash(), "#p=p-bit-array&s=2")

    def test_j_and_k_scroll_a_reference_part_and_reading_keys_wait(self):
        self.present("p=open-question&s=reference")
        self.page.keyboard.press("[")  # a reading key with no meaning on the canvas
        self.page.keyboard.press("]")
        self.page.wait_for_timeout(100)
        self.assertEqual(self.hash(), "#p=open-question&s=reference")
        self.page.evaluate("document.querySelector('#present .present-reference').append(Object.assign(document.createElement('div'), { style: 'height: 3000px' }))")
        self.page.keyboard.press("j")
        self.page.wait_for_timeout(400)
        self.assertGreater(self.page.evaluate("document.querySelector('#present .present-scroll').scrollTop"), 0)
        self.assertEqual(self.page.evaluate("document.getElementById('reader').scrollTop"), 0)  # not the page under the canvas

    def test_fd_labels_only_the_links_on_the_canvas(self):
        self.present("p=p-bit-array&s=1")
        self.page.keyboard.type("fd")
        self.page.wait_for_selector(".hint")
        self.assertEqual(self.page.locator(".hint").count(), 2)  # the sweep and the chip; nothing of the page under the canvas
        self.page.keyboard.press("Escape")

    # ==== theme and bundle ====

    def test_the_theme_toggles_while_presenting_and_the_demo_follows(self):
        self.present("p=clock-tree&s=1")
        start = self.page.evaluate("document.documentElement.dataset.theme")
        self.page.keyboard.press("t")
        theme = self.page.evaluate("document.documentElement.dataset.theme")
        self.assertNotEqual(theme, start)
        demo_frame = self.page.locator("#present iframe.demo").element_handle().content_frame()
        demo_frame.wait_for_function("(theme) => document.documentElement.dataset.theme === theme", arg=theme, timeout=2000)

    def test_present_mode_in_the_bundle(self):
        self.present("p=clock-tree&s=1", base=self.bundle)
        self.assertTrue(self.page.get_attribute("#present iframe.demo", "src").startswith("data:text/html;charset=utf-8;base64,"))
        self.press("ArrowRight")
        self.assertEqual(self.hash(), PATH[6])

    def test_keys_dialog_lists_the_present_keys(self):
        self.open("p=first-argument")
        self.page.keyboard.press("?")
        listed = self.page.locator("#keys dt").all_inner_texts()
        for key in ("p", "→", "Space", "←", "↑", "g", "G"):
            self.assertTrue(any(key in row.split() for row in listed), key)

    # ==== reading mode ====

    def test_reading_mode_shows_the_slides_under_rules_then_the_reference_part_under_its_divider(self):
        self.open("p=p-bit-array")
        body = self.page.evaluate("""Array.from(document.querySelectorAll('.page-body > *')).map((part) =>
            part.matches('.slide-break') ? 'rule ' + part.dataset.slide : part.matches('.reference-break') ? part.textContent
            : part.matches('.fold') ? 'fold ' + part.firstElementChild.dataset.slug : part.tagName)""")
        self.assertEqual(body, ["P", "rule 2", "fold area", "Reference", "fold wide-table", "fold power-budget"])
        self.open("p=gibbs-sweep")  # no slides: no divider
        self.assertEqual(self.page.locator(".reference-break, .slide-break").count(), 0)

    def test_the_decks_first_page_shows_its_diagrams_and_a_click_opens_a_blocks_page(self):
        self.open("p=first-argument")
        self.assertEqual(self.page.locator(".page-body .deck-band").count(), 2)
        self.assertEqual(self.page.locator(".page-body .deck-band-title").all_text_contents(), ["Fixture chain", "Sweep › Inside the sweep"])
        self.assertEqual(self.page.locator(".page-body .reference-break").count(), 1)
        self.page.click(".page-body .deck-block[aria-label='Clock']")
        self.page.wait_for_selector('h1:has-text("Clock tree")')
        self.assertEqual(self.hash(), "#p=clock-tree")



class PresentBlockWithNoPage(BrowserCase):
    """The fixture's deck with its middle block naming no page: it is only the diagram of its blocks."""

    present, settled, press, hash, diagram_blocks, status = (Present.present, Present.settled, Present.press, Present.hash,
                                                             Present.diagram_blocks, Present.status)

    @classmethod
    def data_root(cls, root: Path) -> Path:
        deck = PRESENT_OVERRIDES["deck.toml"].replace('label = "Sweep"\npage = "gibbs-sweep"', 'label = "The sweep"')
        return write_data(root, {**PRESENT_OVERRIDES, "deck.toml": deck, "demos/share.html": tall_demo(DEMO_HEIGHT)})

    def test_a_block_with_no_page_is_walked_as_its_diagram_then_its_blocks(self):
        self.present(PATH[0])
        self.assertEqual(self.diagram_blocks(), [["Array", "lit"], ["The sweep", ""], ["Question", ""]])
        self.assertEqual(self.page.locator("#present .deck-block.missing").count(), 0)
        walked = [self.hash()]
        for _ in range(7):
            self.press("ArrowRight")
            walked.append(self.hash())
        self.assertEqual(walked, [PATH[0], PATH[1], PATH[2], "#p=first-argument&s=diagram&lit=the-sweep", "#p=the-sweep&s=diagram",
                                  PATH[5], PATH[6], PATH[7]])
        self.present("p=the-sweep&s=diagram")
        self.assertEqual(self.page.text_content("#present .present-diagram h2"), "The sweep › Inside the sweep")
        self.present("p=clock-tree&s=1")
        self.assertEqual(self.status(), "The sweep 1")
        self.present("p=the-sweep&s=diagram")
        self.page.keyboard.press("p")  # only a diagram: back to the deck's first page, where every diagram shows
        self.page.wait_for_selector("#present", state="hidden")
        self.assertEqual(self.hash(), "#p=first-argument")

    def test_a_route_to_a_slide_of_a_block_with_no_page_shows_its_diagram(self):
        self.present("p=the-sweep&s=2")
        self.assertEqual(self.hash(), "#p=the-sweep&s=diagram")



class PresentRowsAndPlainParent(BrowserCase):
    """The fixture's deck with its top blocks in two rows, no returning block, and the middle block with blocks but
    no diagram of its own: a plain box, walked as its page and then its block."""

    present, settled, press, hash, diagram_blocks, status = (Present.present, Present.settled, Present.press, Present.hash,
                                                             Present.diagram_blocks, Present.status)

    @classmethod
    def data_root(cls, root: Path) -> Path:
        deck = (PRESENT_OVERRIDES["deck.toml"].replace('diagram = "Inside the sweep"\n', '')
                .replace('returns = true', 'row = "The $s_i$ asked"')
                .replace('carries = \'s_i\'', 'carries = \'s_i\'\nrow = "First the bits"')
                .replace('carries = \'h_i\'', 'carries = \'h_i\'\nrow = "First the bits"'))
        return write_data(root, {**PRESENT_OVERRIDES, "deck.toml": deck, "demos/share.html": tall_demo(DEMO_HEIGHT)})

    def test_rows_stack_top_to_bottom_under_their_captions(self):
        self.present(PATH[0])
        self.assertEqual(self.page.evaluate("Array.from(document.querySelectorAll('#present .deck-row-caption')).map((caption) => {"
                                            " const copy = caption.cloneNode(true); copy.querySelectorAll('.katex-mathml').forEach((mathml) => mathml.remove());"
                                            " return copy.textContent.replace(/\u200b/g, ''); })"), ["First the bits", "The si asked"])
        self.assertEqual(self.page.locator("#present .deck-row-caption .katex").count(), 1)
        self.assertEqual(self.page.locator("#present .deck-elbow").count(), 1)
        boxes = self.page.evaluate("""Object.fromEntries(Array.from(document.querySelectorAll('#present .deck-block')).map((block) => {
            const box = block.querySelector('.deck-block-box').getBBox(); return [block.getAttribute('aria-label'), [box.x, box.y]]; }))""")
        self.assertEqual(boxes["Array"][1], boxes["Sweep"][1])          # one row, left to right
        self.assertLess(boxes["Array"][0], boxes["Sweep"][0])
        self.assertGreater(boxes["Question"][1], boxes["Array"][1])     # the next row under it
        self.assertEqual(boxes["Question"][0], boxes["Array"][0])       # starting where it starts

    def test_a_parent_with_no_diagram_is_walked_as_its_page_then_its_blocks(self):
        self.present(PATH[0])
        walked = [self.hash()]
        for _ in range(7):
            self.press("ArrowRight")
            walked.append(self.hash())
        self.assertEqual(walked, [PATH[0], PATH[1], PATH[2], PATH[3], "#p=gibbs-sweep&s=reference", PATH[5], PATH[6], PATH[7]])
        self.present("p=clock-tree&s=1")
        self.assertEqual(self.status(), "Sweep 2")  # the sweep's reference part, then the clock
        self.present("p=gibbs-sweep&s=diagram")  # it has none to show
        self.assertEqual(self.hash(), "#p=gibbs-sweep&s=reference")



class PresentEquationDiagram(BrowserCase):
    """The fixture's deck with the sweep's diagram answering an equation: one block shows it, the clock takes one of
    its terms, and the clock's row caption colours that term too."""

    present, settled, press, hash, diagram_blocks, status, colour_of = (Present.present, Present.settled, Present.press, Present.hash,
                                                                          Present.diagram_blocks, Present.status, Present.colour_of)

    @classmethod
    def data_root(cls, root: Path) -> Path:
        shows = ("  [[blocks.blocks]]\n  label = \"Rule\"\n  page = \"berkeley-ref\"\n  shows = '\\term{field}{h_i}=\\term{weight}{J}\\,\\term{spin}{s}'\n\n"
                 "  [[blocks.blocks]]\n  label = \"Clock\"\n  page = \"clock-tree\"\n  term = \"weight\"\n  row = 'How $\\term{weight}{J}$ is kept'\n")
        deck = PRESENT_OVERRIDES["deck.toml"].replace('  [[blocks.blocks]]\n  label = "Clock"\n  page = "clock-tree"\n', shows)
        return write_data(root, {**PRESENT_OVERRIDES, "deck.toml": deck, "demos/share.html": tall_demo(DEMO_HEIGHT)})

    def test_the_equation_spans_the_top_and_its_answers_take_its_terms_colours(self):
        self.present("p=gibbs-sweep&s=diagram")
        layout = self.page.evaluate("""(() => {
            const box = (block) => document.querySelector('#present .deck-block[aria-label="' + block + '"] .deck-block-box').getBBox();
            const rule = box('Rule'), clock = box('Clock');
            const terms = Array.from(document.querySelectorAll('#present .deck-shows .term')).map((term) => [Array.from(term.classList).filter((name) => name !== 'enclosing').join(' '), getComputedStyle(term).color]);
            return { ruleAbove: rule.y + rule.height <= clock.y, ruleSpans: rule.x <= clock.x && rule.x + rule.width >= clock.x + clock.width, terms: terms,
                     clockStroke: getComputedStyle(document.querySelector('#present .deck-block[aria-label="Clock"] .deck-block-box')).stroke,
                     caption: Array.from(document.querySelectorAll('#present .deck-row-caption .term')).map((term) => getComputedStyle(term).color),
                     ruleLabel: document.querySelectorAll('#present .deck-block[aria-label="Rule"] .deck-block-label').length,
                     elbows: document.querySelectorAll('#present .deck-elbow').length }; })()""")
        self.assertTrue(layout["ruleAbove"] and layout["ruleSpans"], layout)
        self.assertEqual([classes for classes, _ in layout["terms"]], ["term term-1", "term term-2", "term term-3"])
        self.assertEqual(layout["clockStroke"], self.colour_of("term-2"))            # the weight's colour, not the group's
        self.assertEqual(layout["caption"], [self.colour_of("term-2")])
        self.assertEqual((layout["ruleLabel"], layout["elbows"]), (0, 0))

    def test_the_equation_block_is_walked_and_clicked_like_any(self):
        self.present("p=gibbs-sweep&s=diagram")
        self.press("ArrowRight")
        self.assertEqual(self.hash(), "#p=berkeley-ref&s=reference")
        self.present("p=gibbs-sweep&s=diagram")
        self.page.click('#present .deck-block[aria-label="Rule"]')
        self.settled()
        self.assertEqual(self.hash(), "#p=berkeley-ref&s=reference")
        self.present("p=clock-tree&s=1")
        self.assertEqual(self.status(), "Sweep 2")  # the rule's page, then the clock



class PresentPlaceholders(BrowserCase):
    """The fixture's deck with its first and returning blocks naming neither page nor blocks: placeholders, stations of
    the loop not built yet."""

    present, settled, press, hash, diagram_blocks, status = (Present.present, Present.settled, Present.press, Present.hash,
                                                             Present.diagram_blocks, Present.status)

    @classmethod
    def data_root(cls, root: Path) -> Path:
        deck = (PRESENT_OVERRIDES["deck.toml"].replace('label = "Array"\npage = "p-bit-array"\n', 'label = "Array"\n')
                .replace('label = "Question"\npage = "open-question"\n', 'label = "Question"\n'))
        return write_data(root, {**PRESENT_OVERRIDES, "deck.toml": deck, "demos/share.html": tall_demo(DEMO_HEIGHT)})

    def test_a_placeholder_is_drawn_dashed_carrying_its_quantity_and_is_no_button(self):
        self.present(PATH[0])
        drawn = self.page.evaluate("""Object.fromEntries(Array.from(document.querySelectorAll('#present .deck-block')).map((block) => [
            block.getAttribute('aria-label'), { placeholder: block.classList.contains('placeholder'), role: block.getAttribute('role'),
              dashed: getComputedStyle(block.querySelector('.deck-block-box')).strokeDasharray !== 'none' }]))""")
        self.assertEqual(drawn, {"Array": {"placeholder": True, "role": None, "dashed": True},
                                 "Sweep": {"placeholder": False, "role": "button", "dashed": False},
                                 "Question": {"placeholder": True, "role": None, "dashed": True}})
        self.assertEqual(self.page.locator("#present .deck-carries .katex").count(), 2)  # the placeholder's s_i still drawn
        self.assertEqual(self.diagram_blocks(), [["Array", ""], ["Sweep", "lit"], ["Question", ""]])
        self.page.click('#present .deck-block[aria-label="Array"]')
        self.page.wait_for_timeout(200)
        self.assertEqual(self.hash(), PATH[0])  # a click goes nowhere

    def test_the_walk_passes_placeholders_by(self):
        self.present(PATH[0])
        walked = [self.hash()]
        for _ in range(3):
            self.press("ArrowRight")
            walked.append(self.hash())
        self.assertEqual(walked, [PATH[0], "#p=gibbs-sweep&s=diagram", "#p=clock-tree&s=1", "#p=clock-tree&s=1"])  # the end; one block walked, so no top diagram again
        self.present("p=array&s=1")  # a placeholder's address: the diagram it is drawn on, and the walk goes on from there
        self.assertEqual(self.hash(), PATH[0])
        self.press("ArrowRight")
        self.assertEqual(self.hash(), "#p=gibbs-sweep&s=diagram")
        self.present("p=clock-tree&s=1")
        self.assertEqual(self.status(), "Sweep 1")



class PresentGroups(BrowserCase):
    """The fixture's deck with its two top blocks in a group each: frames, drawn only."""

    present, settled, press, hash, diagram_blocks, status = (Present.present, Present.settled, Present.press, Present.hash,
                                                             Present.diagram_blocks, Present.status)

    @classmethod
    def data_root(cls, root: Path) -> Path:
        deck = (PRESENT_OVERRIDES["deck.toml"].replace('page = "p-bit-array"\n', 'page = "p-bit-array"\ngroup = "Bits"\n')
                .replace('page = "gibbs-sweep"\n', 'page = "gibbs-sweep"\ngroup = "Time solver"\n'))
        return write_data(root, {**PRESENT_OVERRIDES, "deck.toml": deck, "demos/share.html": tall_demo(DEMO_HEIGHT)})

    def test_a_group_is_a_named_frame_around_its_blocks_under_the_heading(self):
        self.present(PATH[3])
        self.assertEqual(self.page.text_content("#present .present-diagram h2"), "Fixture chain")
        frames = self.page.evaluate("""(() => {
            const box = (element) => element.getBBox();
            const inside = (inner, outer) => inner.x >= outer.x && inner.y >= outer.y && inner.x + inner.width <= outer.x + outer.width && inner.y + inner.height <= outer.y + outer.height;
            const blocks = Array.from(document.querySelectorAll('#present .deck-block')).map((block) => [block.getAttribute('aria-label'), box(block.querySelector('.deck-block-box'))]);
            return Array.from(document.querySelectorAll('#present .deck-group')).map((group) => {
              const frame = box(group.querySelector('.deck-group-frame')), name = box(group.querySelector('.deck-group-name'));
              return { name: group.querySelector('.deck-group-name').textContent, nameInside: inside(name, frame),
                       holds: blocks.filter(([, block]) => inside(block, frame)).map(([label]) => label),
                       nameAboveBoxes: blocks.every(([, block]) => !inside(block, frame) || name.y + name.height <= block.y) }; }); })()""")
        self.assertEqual(frames, [{"name": "Bits", "nameInside": True, "holds": ["Array"], "nameAboveBoxes": True},
                                  {"name": "Time solver", "nameInside": True, "holds": ["Sweep"], "nameAboveBoxes": True}])
        self.assertEqual(self.diagram_blocks(), [["Array", ""], ["Sweep", "lit"], ["Question", ""]])  # the lit block inside its frame

    def test_groups_change_neither_the_walk_nor_the_status_line(self):
        self.present(PATH[0])
        walked = [self.hash()]
        for _ in range(7):
            self.press("ArrowRight")
            walked.append(self.hash())
        self.assertEqual(walked, PATH)
        self.present("p=p-bit-array&s=2")
        self.assertEqual(self.status(), "Array 2")

class PresentSetupSlides(BrowserCase):
    """The fixture's deck with a top label and slides on its top page and on the sweep's: each page's slides lead up to
    its diagram, so the talk opens on the setup slides, then the top diagram, then the first block."""

    present, settled, press, hash, diagram_blocks, status = (Present.present, Present.settled, Present.press, Present.hash,
                                                             Present.diagram_blocks, Present.status)

    SETUP_PATH = ["#p=first-argument&s=1", "#p=first-argument&s=2", PATH[0], PATH[1], PATH[2], PATH[3],
                  "#p=gibbs-sweep&s=1", PATH[4], PATH[5], PATH[6], PATH[7]]

    @classmethod
    def data_root(cls, root: Path) -> Path:
        story = PAGES["pages/story/first-argument.md"].replace("## Step two", "---\n\n## Step two")
        sweep = PAGES["pages/algorithm/gibbs-sweep.md"].replace("+++\nOne sweep of", "+++\n## One sweep\n\nEach variable once.\n\n--- reference\n\nOne sweep of")
        return write_data(root, {**PRESENT_OVERRIDES, "deck.toml": 'label = "Setup"\n' + PRESENT_OVERRIDES["deck.toml"],
                                 "pages/story/first-argument.md": story, "pages/algorithm/gibbs-sweep.md": sweep,
                                 "demos/share.html": tall_demo(DEMO_HEIGHT)})

    def test_the_walk_opens_on_the_setup_slides_then_the_top_diagram_then_the_first_block(self):
        self.present(PATH[5])
        self.press("g")
        self.assertEqual(self.hash(), self.SETUP_PATH[0])
        walked = [self.hash()]
        for _ in range(len(self.SETUP_PATH) - 1):
            self.press("ArrowRight")
            walked.append(self.hash())
        self.assertEqual(walked, self.SETUP_PATH)
        self.present(PATH[0])  # after the last setup slide, lit on the block forward enters
        self.assertEqual(self.diagram_blocks(), [["Array", "lit"], ["Sweep", ""], ["Question", ""]])
        self.press("ArrowLeft")
        self.assertEqual(self.hash(), self.SETUP_PATH[1])
        self.press("G")
        self.assertEqual(self.hash(), PATH[-1])
        self.press("g")
        self.assertEqual(self.hash(), self.SETUP_PATH[0])

    def test_the_setup_slides_read_setup_in_the_status_line(self):
        for stop, status in (("p=first-argument&s=1", "Setup 1"), ("p=first-argument&s=2", "Setup 2"), ("p=p-bit-array&s=1", "Array 1"),
                             ("p=gibbs-sweep&s=1", "Sweep 1"), ("p=clock-tree&s=1", "Sweep 2")):  # diagrams not counted
            self.present(stop)
            self.assertEqual(self.status(), status, stop)

    def test_p_from_the_top_page_or_a_page_off_the_talk_opens_the_first_setup_slide(self):
        for page_id in ("first-argument", "berkeley-ref"):  # the top page read at its diagrams, above its slides; off the talk with no slides
            self.open("p=" + page_id)
            self.page.keyboard.press("p")
            self.settled()
            self.assertEqual(self.hash(), self.SETUP_PATH[0], page_id)
            self.page.keyboard.press("p")
            self.page.wait_for_selector("#present", state="hidden")


class PresentDiagramFirst(BrowserCase):
    """The fixture's deck with `diagram_first` and slides on its top page: the talk opens on the top diagram, then the top
    page's slides, then enters the first block through the diagram again, lit on it."""

    present, settled, press, hash, diagram_blocks, status = (Present.present, Present.settled, Present.press, Present.hash,
                                                             Present.diagram_blocks, Present.status)

    FIRST_PATH = [PATH[0], "#p=first-argument&s=1", "#p=first-argument&s=2", "#p=first-argument&s=diagram&lit=p-bit-array", *PATH[1:]]

    @classmethod
    def data_root(cls, root: Path) -> Path:
        story = PAGES["pages/story/first-argument.md"].replace("## Step two", "---\n\n## Step two")
        return write_data(root, {**PRESENT_OVERRIDES, "deck.toml": 'label = "Setup"\ndiagram_first = true\n' + PRESENT_OVERRIDES["deck.toml"],
                                 "pages/story/first-argument.md": story, "demos/share.html": tall_demo(DEMO_HEIGHT)})

    def test_the_walk_opens_on_the_top_diagram_then_the_top_slides_then_the_first_block_lit(self):
        self.present(PATH[5])
        self.press("g")
        self.assertEqual(self.hash(), self.FIRST_PATH[0])
        self.assertEqual(self.diagram_blocks(), [["Array", ""], ["Sweep", ""], ["Question", ""]])  # the next stop is the top page's own slide
        walked = [self.hash()]
        for _ in range(len(self.FIRST_PATH) - 1):
            self.press("ArrowRight")
            walked.append(self.hash())
        self.assertEqual(walked, self.FIRST_PATH)
        self.present(self.FIRST_PATH[3])
        self.assertEqual(self.diagram_blocks(), [["Array", "lit"], ["Sweep", ""], ["Question", ""]])
        self.present("p=first-argument&s=2")
        self.assertEqual(self.status(), "Setup 2")


if __name__ == "__main__":
    unittest.main()
