# ABOUTME: Unit tests of the build (wikedeck.build) on the fixture tree: what it derives (mentions, mentioned-by, headings and slugs, refs, figures, demos), every error it must fail on, the site it writes (with the repo root, figures and demos) and the bundle (without the root, demos inlined); also serve's rebuild (the build code as on disk, a broken build.py an error), URL and detached browser opener and check_refs's offline checks.
# ABOUTME: Entry point: `just test` in wikedeck; never reads or writes a content repository.
import json
import re
import shutil
import tempfile
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from wikedeck import bib, build, check_refs, serve
from site_fixture import DECK, DEMO, SCHEMA, write_data


def page_text(front: str, body: str = "Text.\n") -> str:
    return f"+++\n{front}\n+++\n{body}"


class _Fixture(unittest.TestCase):
    def build(self, overrides=None):
        with tempfile.TemporaryDirectory() as folder:
            return build.build(write_data(Path(folder), overrides))

    def assertFails(self, overrides, *fragments):
        """The build reports an error holding every fragment."""
        _, errors = self.build(overrides)
        self.assertTrue(errors, "the build passed")
        for fragment in fragments:
            self.assertTrue(any(fragment in error for error in errors), f"no error holds {fragment!r}: {list(errors)}")


class Derives(_Fixture):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.graph, cls.errors = build.build(write_data(Path(cls.folder.name)))
        cls.pages = {page["id"]: page for page in cls.graph["pages"]}

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_fixture_builds_clean(self):
        self.assertEqual(list(self.errors), [])
        self.assertEqual(self.graph["meta"]["counts"], {"pages": 6, "mentions": 8, "refs": 2})

    def test_kind_is_the_directory_and_pages_sort_by_kind_then_title(self):
        self.assertEqual([page["id"] for page in self.graph["pages"]],
                         ["p-bit-array", "gibbs-sweep", "berkeley-ref", "first-argument", "clock-tree", "open-question"])
        self.assertEqual(self.pages["berkeley-ref"]["kind"], "reference")
        self.assertEqual(self.graph["kinds"][0], {"id": "hardware", "label": "Hardware", "colour": "cat-1", "blurb": "", "pinned": []})

    def test_mentions_are_derived_once_per_pair_and_skip_self_and_code(self):
        mentions = {(mention["source"], mention["target"]) for mention in self.graph["mentions"]}
        self.assertIn(("p-bit-array", "berkeley-ref"), mentions)        # [[berkeley-ref#the-chip]]
        self.assertIn(("first-argument", "gibbs-sweep"), mentions)      # [[gibbs-sweep\|the sweep]] in a table cell
        self.assertIn(("gibbs-sweep", "p-bit-array"), mentions)         # a link in the tagline
        self.assertNotIn(("gibbs-sweep", "gibbs-sweep"), mentions)      # [[#open-points]] is this page
        self.assertEqual(len(mentions), len(self.graph["mentions"]))
        mentioned_by = sorted(mention["source"] for mention in self.graph["mentions"] if mention["target"] == "p-bit-array")
        self.assertEqual(mentioned_by, ["berkeley-ref", "first-argument", "gibbs-sweep"])

    def test_headings_in_order_with_slugs_and_none_from_code(self):
        self.assertEqual(self.pages["gibbs-sweep"]["headings"], [
            {"level": 2, "text": "Cost", "slug": "cost", "slide": None},
            {"level": 2, "text": "Open points", "slug": "open-points", "slide": None},
            {"level": 3, "text": "A deeper heading: µ-bits & code", "slug": "a-deeper-heading-bits-code", "slide": None},
        ])

    def test_a_page_with_no_marker_is_all_reference(self):
        page = self.pages["gibbs-sweep"]
        self.assertEqual(page["slides"], [])
        self.assertTrue(page["reference"].startswith("One sweep of $N$ updates"))
        self.assertNotIn("body", page)

    def test_slug_rule(self):
        self.assertEqual(build.slug("Where one neuron pays"), "where-one-neuron-pays")
        self.assertEqual(build.slug("What the paper claims, and how far it carries"), "what-the-paper-claims-and-how-far-it-carries")
        self.assertEqual(build.slug("  Énergie: 0.33 pJ / update (µW²)  "), "energie-0-33-pj-update-w2")
        self.assertEqual(build.slug("**Bold** and `code`"), "bold-and-code")
        self.assertEqual(build.slug("µ"), "")

    def test_refs_gather_from_front_matter_citations_and_numbers(self):
        self.assertEqual(self.pages["p-bit-array"]["refs"], ["2024patel_pass"])
        self.assertEqual(self.pages["berkeley-ref"]["refs"], ["2026garg_multi"])
        ref = next(ref for ref in self.graph["refs"] if ref["id"] == "2024patel_pass")
        self.assertEqual((ref["label"], ref["url"], ref["cited_by"]), ("Patel 2024", "https://doi.org/10.1000/pass.2024", ["p-bit-array"]))
        self.assertEqual(self.graph["meta"]["uncited_refs"], [])

    def test_as_of_numbers_and_figures(self):
        page = self.pages["p-bit-array"]
        self.assertEqual(page["as_of"], "2026-12-01")
        self.assertIsNone(self.pages["gibbs-sweep"]["as_of"])
        self.assertEqual([number["source"] for number in page["numbers"]], ["modeled", "paper", "projected"])
        self.assertEqual(self.pages["gibbs-sweep"]["figures"], {"figures/sweep.svg": {
            "light": "data/figures/sweep-light.svg", "dark": "data/figures/sweep-dark.svg", "raster": False}})
        self.assertEqual(self.pages["berkeley-ref"]["figures"]["figures/chip.png"]["raster"], True)

    def test_demos_take_their_height_from_the_file_and_are_not_figures(self):
        self.assertEqual(self.pages["clock-tree"]["demos"], {"demos/share.html": {"src": "data/demos/share.html", "height": 120}})
        self.assertEqual(self.pages["clock-tree"]["figures"], {})
        self.assertEqual(self.pages["gibbs-sweep"]["demos"], {})


SLIDES_BODY = """The array, slide one.

---

## Area

Most area is the sum.

---
## Power, a slide right under its marker

![A sweep](figures/sweep.svg)

--- reference

## Wide table

Text.

```
---
--- reference
```
"""


class SlidesAndReference(_Fixture):
    """A body cut by `---` into slides and by `--- reference` into the reference part."""

    def test_slides_then_reference_with_each_heading_on_its_slide(self):
        graph, errors = self.build({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', SLIDES_BODY)})
        self.assertEqual(list(errors), [])
        page = next(page for page in graph["pages"] if page["id"] == "open-question")
        self.assertEqual(page["slides"], ["The array, slide one.", "## Area\n\nMost area is the sum.",
                                          "## Power, a slide right under its marker\n\n![A sweep](figures/sweep.svg)"])
        self.assertTrue(page["reference"].startswith("## Wide table\n\nText."))
        self.assertIn("---\n--- reference\n```", page["reference"])  # markers in a code fence are text
        self.assertEqual([(heading["slug"], heading["slide"]) for heading in page["headings"]],
                         [("area", 2), ("power-a-slide-right-under-its-marker", 3), ("wide-table", None)])
        self.assertIn("figures/sweep.svg", page["figures"])

    def test_slides_without_a_reference_part(self):
        graph, errors = self.build({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "One.\n---\nTwo.\n")})
        self.assertEqual(list(errors), [])
        page = next(page for page in graph["pages"] if page["id"] == "open-question")
        self.assertEqual((page["slides"], page["reference"]), (["One.", "Two."], ""))

    def test_marker_errors(self):
        def body(text):
            return {"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', text)}
        for typo in ("----", "--- ", " ---", "--- References", "---reference", "--- Reference"):
            self.assertFails(body(f"One.\n\n{typo}\n\nTwo.\n"), "open-question.md:7", f"{typo!r} looks like a slide marker")
        self.assertFails(body("One.\n--- reference\nRef.\n--- reference\nMore.\n"), "open-question.md:8",
                         "--- reference after the --- reference on line 6")
        self.assertFails(body("One.\n--- reference\nRef.\n---\nMore.\n"), "--- after the --- reference")
        self.assertFails(body("One.\n---\n\n---\nTwo.\n"), "slide 2 is empty")
        self.assertFails(body("---\nOne.\n"), "slide 1 is empty: two markers")
        self.assertFails(body("One.\n---\n"), "slide 2 is empty")
        self.assertFails(body("--- reference\nAll reference.\n"), "slide 1 is empty; a page with no slides needs no marker")
        self.assertFails(body("One.\n--- reference\n\n"), "nothing after --- reference")
        _, errors = self.build(body("| a | b |\n---|---\n| 1 | 2 |\n"))  # a table's delimiter row is no marker
        self.assertEqual(list(errors), [])


class Deck(_Fixture):
    """data/deck.toml: the talk's map, checked and passed to the viewer."""

    def test_no_deck_file_is_no_deck(self):
        self.assertIsNone(self.build()[0]["deck"])

    def test_the_deck_as_graph_json_carries_it_with_notes_for_pages_without_slides(self):
        graph, errors = self.build({"deck.toml": DECK})
        self.assertEqual(list(errors), [])
        plain = {"carries": None, "row": None, "group": None, "shows": None, "term": None, "diagram": None, "returns": False, "blocks": []}
        self.assertEqual(graph["deck"], {"id": "first-argument", "label": None, "page": "first-argument", "diagram": "Fixture chain", "diagram_first": False, "blocks": [
            {**plain, "id": "p-bit-array", "label": "Array", "page": "p-bit-array", "carries": "s_i"},
            {**plain, "id": "gibbs-sweep", "label": "Sweep", "page": "gibbs-sweep", "carries": "h_i", "diagram": "Inside the sweep",
             "blocks": [{**plain, "id": "clock-tree", "label": "Clock", "page": "clock-tree"}]},
            {**plain, "id": "open-question", "label": "Question", "page": "open-question", "returns": True}]})
        self.assertIn("data/deck.toml: block 'Array': page 'p-bit-array' has no slides yet; present mode shows its reference part", errors.notes)
        self.assertIn("data/deck.toml: block 'Sweep': page 'gibbs-sweep' has no slides yet; present mode shows only its diagram", errors.notes)

    def test_the_tops_label_names_its_pages_own_slides(self):
        graph, errors = self.build({"deck.toml": 'label = "Setup"\n' + DECK})
        self.assertEqual(list(errors), [])
        self.assertEqual(graph["deck"]["label"], "Setup")
        self.assertFails({"deck.toml": 'label = "The whole problem set up"\n' + DECK}, "the deck's label", "at most 3 words")
        self.assertFails({"deck.toml": 'label = ""\n' + DECK}, "the deck's label")

    def test_diagram_first_opens_the_talk_on_the_top_diagram(self):
        graph, errors = self.build({"deck.toml": 'diagram_first = true\n' + DECK})
        self.assertEqual(list(errors), [])
        self.assertIs(graph["deck"]["diagram_first"], True)
        self.assertFails({"deck.toml": 'diagram_first = "yes"\n' + DECK}, "diagram_first = 'yes' must be true or false")

    def test_a_block_with_blocks_may_name_no_page_and_is_named_by_its_labels_slug(self):
        graph, errors = self.build({"deck.toml": DECK.replace('label = "Sweep"\npage = "gibbs-sweep"', 'label = "The sweep"')})
        self.assertEqual(list(errors), [])
        sweep = graph["deck"]["blocks"][1]
        self.assertEqual((sweep["id"], sweep["page"], sweep["diagram"]), ("the-sweep", None, "Inside the sweep"))
        self.assertFalse(any("'The sweep'" in note for note in errors.notes))  # no page, so no note about its slides
        self.assertFails({"deck.toml": DECK.replace('label = "Sweep"\npage = "gibbs-sweep"', 'label = "Gibbs sweep"')},
                         "block 'Gibbs sweep': a block with no page is named by its label's slug, 'gibbs-sweep', which is a page's id")
        graph, errors = self.build({"deck.toml": DECK.replace('label = "Array"\npage = "p-bit-array"', 'label = "Array"')})
        self.assertEqual(list(errors), [])  # neither page nor blocks: a placeholder, named by its label too
        self.assertEqual({key: graph["deck"]["blocks"][0][key] for key in ("id", "page", "blocks", "carries")},
                         {"id": "array", "page": None, "blocks": [], "carries": "s_i"})

    def test_a_block_with_blocks_and_no_diagram_is_a_plain_box_and_rows_are_captions(self):
        graph, errors = self.build({"deck.toml": DECK.replace('diagram = "Inside the sweep"\n', '').replace(
            'label = "Clock"\n  page = "clock-tree"', 'label = "Clock"\n  page = "clock-tree"\n  row = "The $h_i$ in time"')})
        self.assertEqual(list(errors), [])
        sweep = graph["deck"]["blocks"][1]
        self.assertEqual((sweep["diagram"], sweep["blocks"][0]["row"]), (None, "The $h_i$ in time"))

    def test_a_block_may_show_an_equation_whose_terms_its_siblings_and_their_captions_take(self):
        shows = ("  [[blocks.blocks]]\n  label = \"Rule\"\n  page = \"berkeley-ref\"\n  shows = '\\term{field}{h_i}=\\term{weight}{J}s'\n\n"
                 "  [[blocks.blocks]]\n  label = \"Clock\"\n  page = \"clock-tree\"\n  term = \"field\"\n  row = 'How $\\term{weight}{J}$ is kept'\n")
        deck = DECK.replace('  [[blocks.blocks]]\n  label = "Clock"\n  page = "clock-tree"\n', shows)
        graph, errors = self.build({"deck.toml": deck})
        self.assertEqual(list(errors), [])
        rule, clock = graph["deck"]["blocks"][1]["blocks"]
        self.assertEqual((rule["shows"], clock["term"], clock["row"]), ("\\term{field}{h_i}=\\term{weight}{J}s", "field", "How $\\term{weight}{J}$ is kept"))
        self.assertFails({"deck.toml": deck.replace('term = "field"', 'term = "noise"')},
                         "block 'Clock': term 'noise' is no \\term of an equation a block of its list shows (field, weight)")
        self.assertFails({"deck.toml": deck.replace("is kept'", "is kept'\n  shows = 'x'")}, "a block that shows an equation spans its diagram; drop its row")
        self.assertFails({"deck.toml": deck.replace("shows = '\\term", "shows = '$\\term")}, "shows is TeX already")

    def test_a_group_is_consecutive_blocks_of_one_row_drawn_in_one_frame(self):
        chain = ('page = "first-argument"\ndiagram = "Chain"\n\n'
                 '[[blocks]]\nlabel = "Array"\npage = "p-bit-array"\ngroup = "Solver"\n\n'
                 '[[blocks]]\nlabel = "Sweep"\npage = "gibbs-sweep"\ngroup = "Solver"\n\n'
                 '[[blocks]]\nlabel = "Clock"\npage = "clock-tree"\n\n'
                 '[[blocks]]\nlabel = "Question"\npage = "open-question"\nreturns = true\n')
        graph, errors = self.build({"deck.toml": chain})
        self.assertEqual(list(errors), [])
        self.assertEqual([block["group"] for block in graph["deck"]["blocks"]], ["Solver", "Solver", None, None])
        self.assertFails({"deck.toml": chain.replace('label = "Sweep"\npage = "gibbs-sweep"\ngroup = "Solver"\n', 'label = "Sweep"\npage = "gibbs-sweep"\n')
                          .replace('label = "Clock"\npage = "clock-tree"\n', 'label = "Clock"\npage = "clock-tree"\ngroup = "Solver"\n')},
                         "block 'Clock': group 'Solver' is drawn as one frame, so its blocks follow one another")
        self.assertFails({"deck.toml": chain.replace('group = "Solver"\n\n[[blocks]]\nlabel = "Sweep"', 'group = "Solver"\nrow = "First"\n\n[[blocks]]\nlabel = "Sweep"')
                          .replace('returns = true\n', '')},
                         "block 'Sweep': group 'Solver' spans two rows; a frame holds blocks of one row")
        self.assertFails({"deck.toml": chain.replace('returns = true\n', 'returns = true\ngroup = "Solver"\n')},
                         "block 'Question': a returning block is drawn under its list, alone; drop its group")
        self.assertFails({"deck.toml": chain.replace('group = "Solver"\n\n[[blocks]]\nlabel = "Clock"', 'group = "Solver"\n\n[[blocks]]\nlabel = "Clock"').replace(
            'label = "Array"\npage = "p-bit-array"\ngroup = "Solver"\n', 'label = "Array"\npage = "p-bit-array"\ngroup = "Solver"\nshows = \'\\term{x}{x}\'\n')},
                         "block 'Array': a block that shows an equation spans its diagram; drop its group")
        self.assertFails({"deck.toml": chain.replace('group = "Solver"', 'group = ""', 1)}, "block 'Array': group is one line of text")

    def test_a_missing_page_is_a_note(self):
        graph, errors = self.build({"deck.toml": DECK.replace('page = "clock-tree"', 'page = "clock-face"')})
        self.assertEqual(list(errors), [])
        self.assertIn("data/deck.toml: block 'Clock': page 'clock-face' is not a page; present mode shows it as missing", errors.notes)

    def test_deck_errors(self):
        def deck(old, new):
            assert old in DECK
            return {"deck.toml": DECK.replace(old, new, 1)}
        self.assertFails(deck('label = "Array"', 'label = "The whole array of bits"'), "block 'The whole array of bits': a label is at most 3 words")
        self.assertFails(deck('page = "clock-tree"', 'page = "p-bit-array"'),
                         "block 'Clock': page 'p-bit-array' is in the deck already (block 'Array')")
        self.assertFails(deck("carries = 's_i'", "carries = '$s_i$'"), "block 'Array': carries is TeX already; write it without $")
        self.assertFails(deck('label = "Clock"\n  page = "clock-tree"', 'label = "Clock"\n  page = "clock-tree"\n  row = "Its J_ij"'),
                         "block 'Clock': row: a subscript _ outside $…$")
        self.assertFails(deck('page = "open-question"\nreturns = true', 'page = "open-question"\nreturns = true\nrow = "Last"'),
                         "the deck: a list with rows has no returning block")
        self.assertFails(deck('label = "Array"\npage = "p-bit-array"', 'label = "Array"\npage = "p-bit-array"\ndiagram = "Inside"'),
                         "block 'Array': diagram names the diagram of the block's blocks, and it has none")
        self.assertFails(deck('label = "Array"\npage = "p-bit-array"', 'label = "Array"\npage = "p-bit-array"\nreturns = true'),
                         "block 'Array': returns = true only on the last block of a list of three or more")
        self.assertFails(deck('label = "Array"\npage = "p-bit-array"', 'label = "Array"\npage = "p-bit-array"\ncolour = "red"'),
                         "block 'Array': unknown key 'colour'")
        self.assertFails(deck('label = "Array"\n', ''), "block 1 under the deck: needs label")
        self.assertFails(deck('diagram = "Fixture chain"', 'title = "Fixture chain"'), "unknown key 'title'", "needs diagram")
        self.assertFails({"deck.toml": 'page = "first-argument"\ndiagram = "Chain"\n'}, "needs [[blocks]]")
        self.assertFails({"deck.toml": "page = \n"}, "data/deck.toml", "not valid TOML")


CARD = """$$-\\nabla\\cdot(\\term{lateral}{K\\nabla T})+\\term{sink}{\\mathcal Y_{\\rm sub}T}=\\term{source}{p}$$

- {lateral} heat carried sideways along the sheet
- {sink: \\mathcal Y_{\\rm sub}} heat drained into the substrate,
  per kelvin
- {source} the absorbed power

Then $\\term{sink}{\\mathcal Y_{\\rm sub}}$ sets the depth.
"""


class TermCards(_Fixture):
    """A display equation with `\\term{key}{…}` and a legend of `{key}` items under it."""

    def card_page(self, body):
        return {"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', body)}

    def test_a_card_and_a_reuse_after_it_pass(self):
        _, errors = self.build(self.card_page(CARD))
        self.assertEqual(list(errors), [])
        # one blank line between equation and legend, or none
        _, errors = self.build(self.card_page(CARD.replace("$$\n\n- {lateral}", "$$\n- {lateral}")))
        self.assertEqual(list(errors), [])

    def test_a_legend_row_may_carry_a_symbol_for_a_term_the_equation_lacks(self):
        _, errors = self.build(self.card_page(CARD.replace("- {source} the absorbed power", "- {source} the absorbed power\n- {depth: 1/k} how deep")))
        self.assertEqual(list(errors), [])

    def test_the_unknown_in_a_term_a_legend_symbol_and_inline_math_passes(self):
        unknown = (CARD.replace("K\\nabla T})", "K\\nabla \\unknown{T}})").replace("- {sink: ", "- {sink: \\unknown{T}\\,")
                   + "\nThe source heats $\\unknown{T}$ where $\\unknown{p}>0$.\n")
        self.assertIn("\\unknown{T}})", unknown)
        _, errors = self.build(self.card_page(unknown))
        self.assertEqual(list(errors), [])

    def test_plain_rows_need_no_key_and_may_define_a_symbol_the_equation_lacks(self):
        plain = CARD.replace("- {source} the absorbed power", "- $p$ the absorbed power\n- {source} the absorbed power\n- $\\langle p\\rangle$ its mean")
        _, errors = self.build(self.card_page(plain))
        self.assertEqual(list(errors), [])
        # an equation with no term: plain rows alone are its key; a list that only begins with one is an ordinary list
        _, errors = self.build(self.card_page("$$E=mc^2$$\n\n- $E$ the rest energy\n- $m$ the mass\n"))
        self.assertEqual(list(errors), [])
        _, errors = self.build(self.card_page("$$E=mc^2$$\n\n- $E$ is the rest energy\n- per unit mass, nothing\n"))
        self.assertEqual(list(errors), [])
        # with terms, every item of the list is a row
        self.assertFails(self.card_page(CARD.replace("- {source} the absorbed power", "- {source} the absorbed power\n- $p$ the power\n- the last, with no symbol")),
                         "every item of a legend opens with {key}, {key: TeX} or $TeX$")
        # plain rows do not stand in for a term's row, and colour only a key of their card
        self.assertFails(self.card_page(CARD.replace("- {source} the absorbed power", "- $p$ the absorbed power")), "\\term{source} has no legend row")
        self.assertFails(self.card_page(CARD.replace("- {source} the absorbed power", "- {source} the absorbed power\n- $\\term{depth}{d}$ how deep")),
                         "\\term{depth} outside a card")

    def test_card_errors(self):
        self.assertFails(self.card_page(CARD.replace("- {source} the absorbed power", "- {source} the absorbed power\n- {depth} how deep")),
                         "open-question.md:11", "legend row {depth}: no \\term{depth}{…} in the equation above and no symbol of its own")
        self.assertFails(self.card_page(CARD.replace("- {source} the absorbed power\n", "")),
                         "open-question.md:5", "\\term{source} has no legend row")
        self.assertFails(self.card_page("$$\\term{lateral}{K}$$\n\nText.\n"), "\\term{lateral}: a term outside a card")
        self.assertFails(self.card_page("Before $\\term{sink}{Y}$ any card.\n\n" + CARD), "open-question.md:5",
                         "\\term{sink} outside a card")
        self.assertFails(self.card_page(CARD.replace("Then $", "---\n\nThen $")), "\\term{sink} outside a card")  # another slide
        self.assertFails(self.card_page(CARD.replace("Then $\\term{sink}", "Then $\\term{depth}")), "\\term{depth} outside a card")
        many = "$$" + "+".join(f"\\term{{t{index}}}{{x_{index}}}" for index in range(7)) + "$$\n\n" + "".join(f"- {{t{index}}} term {index}\n" for index in range(7))
        self.assertFails(self.card_page(many), "a card colours 7 terms")
        self.assertFails(self.card_page(CARD.replace("- {source} the absorbed power", "- {source} the absorbed power\n- the last, with no key")),
                         "every item of a legend opens with {key}")
        self.assertFails(self.card_page(CARD.replace("\\term{source}{p}", "\\term{source}p")), "write a term as \\term{key}{TeX}")
        self.assertFails(self.card_page(CARD.replace("- {lateral}", "- {lateral sheet}")), "{lateral sheet} is not a key")

    def test_every_term_colour_reads_on_every_background_of_both_themes(self):
        css = build.TOKENS_CSS.read_text(encoding="utf-8")
        light = dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-f]{6})", css.split("@media screen")[0]))
        dark = dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-f]{6})", css.split(':root[data-theme="dark"]')[1]))

        def luminance(colour):
            channels = [int(colour[index:index + 2], 16) / 255 for index in (1, 3, 5)]
            linear = [channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4 for channel in channels]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        def contrast(first, second):
            brighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
            return (brighter + 0.05) / (darker + 0.05)

        for theme, tokens in (("light", light), ("dark", dark)):
            for index in range(1, build.TERM_COLOURS + 1):
                for background in ("bg", "surface", "surface-2"):
                    ratio = contrast(tokens[f"term-{index}"], tokens[background])
                    self.assertGreaterEqual(ratio, 4.5, f"{theme} --term-{index} on --{background}: {ratio:.2f}")
            # the unknown's red is text in math on the slide (--bg) and in a term card (--surface)
            for background in ("bg", "surface"):
                ratio = contrast(tokens["unknown"], tokens[background])
                self.assertGreaterEqual(ratio, 4.5, f"{theme} --unknown on --{background}: {ratio:.2f}")

    def test_a_legend_row_may_pin_a_palette_slot(self):
        _, errors = self.build(self.card_page(CARD.replace("- {sink: ", "- {sink@5: ").replace("- {source}", "- {source@1}")))
        self.assertEqual(list(errors), [])
        self.assertFails(self.card_page(CARD.replace("- {source}", "- {source@7}")), "@7 is no palette slot; pin one of 1 to 6")
        self.assertFails(self.card_page(CARD.replace("- {source}", "- {source@x}")), "@x is no palette slot")
        self.assertFails(self.card_page(CARD.replace("- {lateral}", "- {lateral@2}").replace("- {source}", "- {source@2}")),
                         "legend row {source@2}: slot 2 is pinned to {lateral} already on this card")

    def test_term_inside_code_is_text(self):
        _, errors = self.build(self.card_page("Write `\\term{key}{x}` in a card.\n"))
        self.assertEqual(list(errors), [])


class Fails(_Fixture):
    """Every rule the build holds, broken once."""

    def test_link_to_an_unknown_page(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "See [[nowhere]].\n")},
                         "open-question.md", "[[nowhere]]: no page has the id 'nowhere'")

    def test_link_to_an_unknown_heading(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "See [[gibbs-sweep#costs]].\n")},
                         "page 'gibbs-sweep' has no heading 'costs'", "cost, open-points")

    def test_link_to_an_unknown_heading_on_this_page(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "See [[#nothing]].\n")},
                         "page 'open-question' has no heading 'nothing'")

    def test_text_written_like_a_link_that_is_not_one(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "See [[Gibbs Sweep]].\n")},
                         "[[Gibbs Sweep]] is not a link")

    def test_unknown_ref_key(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "As [@nobody2020] says.\n")},
                         "[@nobody2020] is not in refs.bib")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."\nrefs = ["nobody2020"]')},
                         "refs: 'nobody2020' is not in refs.bib")

    def test_missing_figure_and_missing_alt_text(self):
        self.assertFails({"figures/chip.png": None}, "berkeley-ref.md", "figure 'figures/chip.png' is not a file")
        self.assertFails({"figures/sweep-dark.svg": None}, "sweep-light.svg has no sweep-dark.svg")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "![](figures/chip.png)\n")},
                         "has no alt text")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "![x](https://example.org/x.png)\n")},
                         "is not figures/<file name>")

    def test_demo_rules(self):
        embeds = {"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "![A demo](demos/gone.html)\n")}
        self.assertFails(embeds, "open-question.md", "demo 'demos/gone.html' is not a file in data/")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "![A demo](figures/share.html)\n")},
                         "demo 'figures/share.html' is not demos/<file name>.html")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "![](demos/share.html)\n")},
                         "has no alt text")
        self.assertFails({"demos/share.html": DEMO.replace('<meta name="demo-height" content="120">', "")},
                         "clock-tree.md", "demo 'demos/share.html' declares no height")
        for loads in ('<script src="share.js"></script>', '<link rel="stylesheet" href="share.css">',
                      "<style>body { background: url(grid.png); }</style>", "<style>@import 'share.css';</style>"):
            self.assertFails({"demos/share.html": DEMO.replace("</head>", loads + "</head>")}, "demo 'demos/share.html' loads", "a demo is one file")

    def test_demo_may_hold_fragment_and_data_references(self):
        inline = '<svg><use href="#dot"/></svg><img src="data:image/png;base64,AAAA" alt="">'
        _, errors = self.build({"demos/share.html": DEMO.replace("</body>", inline + "</body>")})
        self.assertEqual(list(errors), [])

    def test_note_without_a_summary(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "Text.\n\n> [!NOTE]\n> The body.\n")},
                         "open-question.md:7", "[!NOTE] needs its summary on the same line")

    def test_alert_type_other_than_note(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "> [!WARNING] Careful.\n")},
                         "[!WARNING] is not an alert type")

    def test_heading_inside_a_note(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "> [!NOTE] A summary.\n> ## Inside\n")},
                         "a heading inside a note: '## Inside'")

    def test_plain_quotes_and_notes_in_code_pass(self):
        _, errors = self.build({"pages/open/open-question.md": page_text(
            'title = "Q"\ntagline = "Q."', "> ## A quoted heading line\n\n```\n> [!TIP]\n```\n\n> [!NOTE] Fine.\n> Body.\n")})
        self.assertEqual(list(errors), [])

    def test_unknown_front_matter_key(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."\nstatus = "new"')},
                         "unknown front-matter key 'status'")

    def test_missing_title_or_tagline(self):
        self.assertFails({"pages/open/open-question.md": page_text('tagline = "Q."')}, "missing title")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"')}, "missing tagline")

    def test_as_of_must_be_a_date(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."\nas_of = "2026-12-01"')},
                         "as_of = '2026-12-01' is not a date")

    def test_duplicate_id_across_kinds(self):
        self.assertFails({"pages/hardware/open-question.md": page_text('title = "Q2"\ntagline = "Q."')},
                         "id 'open-question' is taken by data/pages/hardware/open-question.md")

    def test_duplicate_heading(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "## Cost\n\n### Cost!\n")},
                         "open-question.md:7", "has the anchor 'cost', as the heading on line 5 does")

    def test_level_one_heading_and_setext_heading_and_linked_heading(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "# Big\n")},
                         "the title is the page's only level-1 heading")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "Heading\n-------\n")},
                         "a line of = or - right under text")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "## See [[gibbs-sweep]]\n")},
                         "holds a [[link]] or [@cite]")

    def test_numbers(self):
        def with_number(number):
            return {"pages/open/open-question.md": page_text(f'title = "Q"\ntagline = "Q."\nnumbers = [ {number} ]')}
        self.assertFails(with_number('{ value = "1", unit = "W", label = "x", source = "guess" }'), "source = 'guess'")
        self.assertFails(with_number('{ value = "1", unit = "W", label = "x", source = "paper" }'), "a paper number needs ref")
        self.assertFails(with_number('{ value = "1", unit = "W", label = "x", source = "claimed" }'), "a claimed number needs ref")
        self.assertFails(with_number('{ value = "1", unit = "W", label = "x", source = "projected" }'), "a projected number needs page")
        self.assertFails(with_number('{ value = "1", unit = "W", label = "x", source = "projected", page = "nope" }'), "page 'nope' is not a page id")
        self.assertFails(with_number('{ value = "1", label = "x", source = "measured", note = "y" }'), "unknown key 'note'")
        self.assertFails(with_number('{ value = "1", label = "x", source = "paper", ref = "nobody" }'), "[@nobody] is not in refs.bib")

    def test_unknown_kind_and_schema_rules(self):
        self.assertFails({"pages/concept/thing.md": page_text('title = "T"\ntagline = "T."')}, "kind 'concept'")
        self.assertFails({"schema.toml": build_schema_with('colour = "cat-1"', 'colour = "purple"')},
                         "colour = 'purple' is not a token")
        self.assertFails({"schema.toml": build_schema_with('blurb = "Our calculation." }', 'blurb = "Our calculation.", requires = "pages" }')},
                         "source 'modeled': requires = 'pages', want one of ref, page")
        self.assertFails({"schema.toml": build_schema_with('blurb = "Our calculation." }', 'blurb = "Our calculation.", colour = "cat-1" }')},
                         "source 'modeled': unknown key 'colour'")
        self.assertFails({"schema.toml": build_schema_with('colour = "cat-other"', 'colour = "cat-other"\npinned = ["gibbs-sweep"]')},
                         "kind 'open' pins 'gibbs-sweep', which is not a page of that kind")

    def test_pinned_pages_lead_their_kind(self):
        graph, errors = self.build({"schema.toml": build_schema_with('colour = "cat-other"', 'colour = "cat-other"\npinned = ["open-question"]')})
        self.assertEqual(list(errors), [])
        self.assertEqual([page["id"] for page in graph["pages"] if page["kind"] == "open"], ["open-question", "clock-tree"])
        self.assertEqual(next(kind for kind in graph["kinds"] if kind["id"] == "open")["pinned"], ["open-question"])

    def test_landing_page_is_a_page_id_passed_to_the_viewer(self):
        graph, errors = self.build({"schema.toml": build_schema_with('title = "Fixture deck"', 'title = "Fixture deck"\nlanding = "first-argument"')})
        self.assertEqual(list(errors), [])
        self.assertEqual(graph["meta"]["landing"], "first-argument")
        self.assertEqual(self.build()[0]["meta"]["landing"], "")  # none declared: the index
        self.assertFails({"schema.toml": build_schema_with('title = "Fixture deck"', 'title = "Fixture deck"\nlanding = "nowhere"')},
                         "[meta] landing = 'nowhere' is not a page id")
        self.assertFails({"schema.toml": build_schema_with('title = "Fixture deck"', 'title = "Fixture deck"\nhome = "first-argument"')},
                         "[meta]: unknown key 'home'")

    def test_math_outside_dollars(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "It costs $5.\n")},
                         "a $ that opens no formula")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "Coupling J_ij here.\n")},
                         "a subscript _ outside $…$")

    def test_unicode_superscript_or_subscript_outside_math(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "It needs n² spins.\n")},
                         "Unicode superscript or subscript '²' outside $…$", "write it as LaTeX, e.g. $n^3$")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Coupling J₁₂."')},
                         "tagline: Unicode superscript or subscript '₁'")
        self.assertFails({"pages/open/open-question.md": page_text(
            'title = "Q"\ntagline = "Q."\nnumbers = [ { value = "2,100", unit = "µm²", label = "x", source = "measured" } ]')},
                         "unit: Unicode superscript or subscript '²'")

    def test_ascii_x_between_numbers(self):
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "A 16 x 16 grid.\n")},
                         "x between numbers", "write ×")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Q"\ntagline = "Q."', "| shape |\n|---|\n| 25x5 |\n")},
                         "body: x between numbers")
        self.assertFails({"pages/open/open-question.md": page_text('title = "Chip, 2 x 2 mm"\ntagline = "Q."')},
                         "title: x between numbers")
        self.assertFails({"pages/open/open-question.md": page_text(
            'title = "Q"\ntagline = "Q."\nnumbers = [ { value = "105 x 51", unit = "cells", label = "x", source = "measured" } ]')},
                         "value: x between numbers")

    def test_math_code_and_times_sign_pass(self):
        body = ("Each spin has about $4n$ neighbours, $2n^3$ weights, area 2,100 µm$^2$; $$n^4 = 2 \\times 3$$\n"
                "A 16 × 16 grid at 25 × 5, the `n²` and `0x10` in code, the ships x berths in words.\n\n"
                "```\nshape = 25x5  # n²\n```\n")
        front = ('title = "Chip, $n^2$ spins, 2 × 2 mm"\ntagline = "About $2n$ times, at 25 × 5."\n'
                 'numbers = [ { value = "105 × 51", unit = "µm$^2$", label = "$J_{12}$ at 16 × 16", source = "measured" } ]')
        _, errors = self.build({"pages/open/open-question.md": page_text(front, body)})
        self.assertEqual(list(errors), [])

    def test_bad_refs_bib(self):
        self.assertFails({"refs.bib": "@article{broken,\n  title = {No close\n"}, "refs.bib", "never closes")


class LinkedPages(unittest.TestCase):
    """A page that is a symlink to a file in another repository: its id, its figures beside the file, and a missing file."""

    LINKED = page_text('title = "Demo design"\ntagline = "A design of ours."',
                       "## Schematic\n\n![The demo schematic](step.svg)\n")

    def build_linked(self, overrides=None, linked_body=LINKED, present=True):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = write_data(root / "notes", {"pages/open/open-question.md": page_text(
                'title = "Q"\ntagline = "Q."', "See [[re_demo]] and [[re_demo#schematic]].\n"), **(overrides or {})})
            design = root / "other" / "sim" / "re_demo"
            if present:
                design.mkdir(parents=True)
                (design / "README.md").write_text(linked_body, encoding="utf-8")
                (design / "step.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>\n', encoding="utf-8")
            (data / "pages" / "open" / "re_demo.md").symlink_to("../../../../other/sim/re_demo/README.md")
            graph, errors = build.build(data)
            return graph, errors, design

    def test_linked_page_takes_its_id_from_the_link_and_its_figures_from_beside_the_file(self):
        graph, errors, design = self.build_linked()
        self.assertEqual(list(errors), [])
        page = next(page for page in graph["pages"] if page["id"] == "re_demo")
        self.assertEqual(page["source"], "data/pages/open/re_demo.md")
        self.assertEqual(page["figures"]["step.svg"]["light"], "data/figures/re_demo-step.svg")
        self.assertEqual(graph.figure_sources["data/figures/re_demo-step.svg"], (design / "step.svg").resolve())
        self.assertIn({"source": "open-question", "target": "re_demo"}, graph["mentions"])

    def test_linked_page_figure_is_a_file_name(self):
        body = page_text('title = "D"\ntagline = "D."', "![The sweep](figures/sweep.svg)\n")
        _, errors, _ = self.build_linked(linked_body=body)
        self.assertTrue(any("is not a file name" in error for error in errors), list(errors))

    def test_missing_linked_file_is_a_note_and_its_links_are_notes(self):
        graph, errors, _ = self.build_linked(present=False)
        self.assertEqual(list(errors), [])
        self.assertNotIn("re_demo", [page["id"] for page in graph["pages"]])
        self.assertTrue(any("re_demo.md: links to" in note and "not on this disk" in note for note in errors.notes), errors.notes)
        self.assertTrue(any("[[re_demo#schematic]] links a page that is not on this disk" in note for note in errors.notes), errors.notes)

    def test_ids_differing_only_in_underscore_and_hyphen(self):
        _, errors, _ = self.build_linked({"pages/hardware/re-demo.md": page_text('title = "R"\ntagline = "R."')})
        self.assertTrue(any("only in _ and -" in error for error in errors), list(errors))


def build_schema_with(old: str, new: str) -> str:
    assert old in SCHEMA
    return SCHEMA.replace(old, new, 1)


class Writes(unittest.TestCase):
    def test_site_and_bundle(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            graph, errors = build.build(write_data(root))
            self.assertEqual(list(errors), [])
            site = root / "site"
            build.Write.site(graph, site)
            self.assertEqual((site / "index.html").read_bytes(), (build.VIEWER / "index.html").read_bytes())  # the viewer, copied
            written = json.loads((site / "data" / "graph.json").read_text(encoding="utf-8"))
            self.assertEqual(written["meta"]["counts"]["pages"], 6)
            # The repo root on this machine, for the viewer's `cc`; the bundle (sent to others) leaves it out.
            self.assertEqual(written["meta"]["repo_root"], root.resolve().as_posix())
            self.assertEqual(written["meta"]["pages_dir"], "data/pages")
            self.assertTrue((site / "data" / "graph.js").read_text(encoding="utf-8").startswith("window.GRAPH = {"))
            self.assertEqual(sorted(path.name for path in (site / "data" / "figures").iterdir()),
                             ["chip.png", "sweep-dark.svg", "sweep-light.svg"])
            self.assertEqual((site / "data" / "demos" / "share.html").read_text(encoding="utf-8"), DEMO)
            bundle = build.Write.bundle(site, root / "dist")
            html = bundle.read_text(encoding="utf-8")
            self.assertIn('"src": "data:text/html;charset=utf-8;base64,', html)
            self.assertNotIn("data/demos/", html)
            self.assertNotIn('<script src="', html)
            self.assertNotIn('<link rel="stylesheet"', html)
            self.assertIn("data:image/png;base64,", html)
            self.assertIn("data:font/woff2;base64,", html)
            self.assertNotIn('"repo_root"', html)
            self.assertNotIn(root.resolve().as_posix(), html)
            self.assertIn('"pages_dir": "data/pages"', html)


class Serve(unittest.TestCase):
    def deck_copy(self) -> tuple[Path, Path]:
        """A temp content repository holding the fixture data/, and a copy of the wikedeck package that the build
        subprocess imports first (PYTHONPATH), so a test can edit the build code as it would be edited on disk."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        package = root / "engine" / "wikedeck"
        shutil.copytree(build.VIEWER.parent, package, ignore=shutil.ignore_patterns("__pycache__"))
        patched = mock.patch.dict("os.environ", {"PYTHONPATH": str(package.parent)})
        patched.start()
        self.addCleanup(patched.stop)
        content_root = root / "content"
        write_data(content_root)
        return content_root, package / "build.py"

    def test_a_rebuild_runs_the_build_code_as_it_is_on_disk_now(self):
        content_root, build_py = self.deck_copy()
        graph, errors = serve.rebuild(content_root)
        self.assertEqual(errors, [])
        self.assertEqual(graph["meta"]["counts"]["pages"], 6)
        ending = "    graph.demo_sources = demo_sources\n    return graph, errors\n"
        source = build_py.read_text(encoding="utf-8")
        self.assertIn(ending, source)
        build_py.write_text(source.replace(ending, '    errors.add("data", "a rule added while serving")\n' + ending), encoding="utf-8")
        graph, errors = serve.rebuild(content_root)
        self.assertIsNone(graph)
        self.assertEqual(errors, ["data: a rule added while serving"])
        self.assertEqual(serve.last_good(content_root / "site")["meta"]["counts"]["pages"], 6)  # the last good build stays

    def test_a_build_py_that_does_not_parse_is_a_build_error(self):
        content_root, build_py = self.deck_copy()
        build_py.write_text("def build(:\n", encoding="utf-8")
        graph, errors = serve.rebuild(content_root)
        self.assertIsNone(graph)
        self.assertEqual(errors[0], "build crashed:")
        self.assertTrue(any("SyntaxError" in line for line in errors), errors)

    def test_hash_for(self):
        graph = {"pages": [{"id": "berkeley-pass"}]}
        self.assertEqual(serve.hash_for("berkeley-pass", graph), "p=berkeley-pass")
        self.assertEqual(serve.hash_for("data/pages/reference/berkeley-pass.md", graph), "p=berkeley-pass")
        self.assertEqual(serve.hash_for("berkeley-pass#the-single-chip", graph), "p=berkeley-pass&h=the-single-chip")
        self.assertEqual(serve.hash_for("p=x&h=y", graph), "p=x&h=y")
        with self.assertRaises(SystemExit):
            serve.hash_for("nowhere", graph)

    def test_open_browser_detached_with_xdg_open(self):
        url = "http://127.0.0.1:8000/"
        with mock.patch.object(serve.shutil, "which", return_value="/usr/bin/xdg-open"), \
                mock.patch.object(serve.subprocess, "Popen") as popen, \
                mock.patch.object(serve.webbrowser, "open") as browser_open:
            serve.open_browser(url)
        popen.assert_called_once_with(["/usr/bin/xdg-open", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, start_new_session=True)
        browser_open.assert_not_called()

    def test_open_browser_falls_back_without_xdg_open(self):
        url = "http://127.0.0.1:8000/"
        with mock.patch.object(serve.shutil, "which", return_value=None), \
                mock.patch.object(serve.subprocess, "Popen") as popen, \
                mock.patch.object(serve.webbrowser, "open") as browser_open:
            serve.open_browser(url)
        browser_open.assert_called_once_with(url)
        popen.assert_not_called()


class CheckRefs(unittest.TestCase):
    def test_near_duplicate_titles_warn(self):
        text = ("@misc{one, title = {Scaling Probabilistic Ising Machines}, author = {Garg, C.}, year = {2026}}\n"
                "@misc{two, title = {Scaling Probabilistic Ising Machine}, author = {Garg, C.}, year = {2026}}\n")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "refs.bib"
            path.write_text(text, encoding="utf-8")
            refs, problems = bib.Refs.load(path)
            entries, _ = bib.Bib.parse(text)
        self.assertEqual([problem.level for problem in problems], ["warn", "warn"])  # no link on either
        found = check_refs.Offline.findings(refs, {entry["_key"]: entry for entry in entries}, {"one", "two"})
        self.assertTrue(any("nearly equals one" in problem.message for problem in found), found)


if __name__ == "__main__":
    unittest.main()
