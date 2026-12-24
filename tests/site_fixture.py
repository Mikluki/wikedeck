# ABOUTME: A small data/ tree in the page format (schema, refs, six pages across the kinds (two open ones, so a kind's pages can be listed and narrowed), linking each other, with headings, tables, math, numbers (a rerun among them), a unit with exponents, figures, a demo (also in a note) and notes), written to a temp dir for tests; and, for present mode, a deck and slides on two pages.
# ABOUTME: Entry point: write_data(root, overrides=None) -> the data dir; an override maps a path under data/ to new text (or None to delete it); DECK and PRESENT_OVERRIDES add the talk's map and slides; tests never read a content repository (wikedeck slides-fit does: it checks the content).
import struct
import zlib
from pathlib import Path

SCHEMA = '''
[meta]
title = "Fixture deck"

[[kind]]
id = "hardware"
label = "Hardware"
colour = "cat-1"

[[kind]]
id = "algorithm"
label = "Algorithms"
colour = "cat-3"

[[kind]]
id = "reference"
label = "References"
colour = "cat-2"

[[kind]]
id = "story"
label = "Stories"
colour = "cat-7"

[[kind]]
id = "open"
label = "Open"
colour = "cat-other"

[numbers]
label = "Number source"
question = "Where does this number come from?"
sources = [
  { id = "measured", label = "measured", blurb = "A run of ours." },
  { id = "modeled", label = "modeled", blurb = "Our calculation." },
  { id = "projected", label = "projected", blurb = "Our cost model.", requires = "page" },
  { id = "paper", label = "paper", blurb = "A published result.", requires = "ref" },
  { id = "claimed", label = "claimed", blurb = "A company's own figure.", requires = "ref" },
  { id = "rerun", label = "rerun", blurb = "A rerun of a published model." },
]
'''

REFS = '''
@article{2024patel_pass,
  title   = {{PASS}: An Asynchronous Probabilistic Processor},
  author  = {Patel, Saavan and Salahuddin, Sayeef},
  journal = {Some Journal},
  year    = {2024},
  doi     = {10.1000/pass.2024},
}

@misc{2026garg_multi,
  title  = {Scaling Probabilistic {Ising} Machines},
  author = {Garg, Chirag},
  year   = {2026},
}
'''

# Wide enough that its box scrolls sideways at any window size.
WIDE_TABLE = ("| " + " | ".join(f"column {index} with a long header" for index in range(14)) + " |\n"
              + "|" + "---|" * 14 + "\n"
              + "| " + " | ".join(f"value {index} in mW" for index in range(14)) + " |\n")

PAGES = {
    "pages/hardware/p-bit-array.md": f'''+++
title = "p-bit array"
tagline = "Many p-bits on one die, each updating on its own noise."
as_of = 2026-12-01
numbers = [
  {{ value = "0.33", unit = "pJ", label = "per update", source = "modeled" }},
  {{ value = "12.6", unit = "mW", label = "one chip", source = "paper", ref = "2024patel_pass" }},
  {{ value = "4", unit = "W", label = "board", source = "projected", page = "gibbs-sweep" }},
]
+++
The array runs a [[gibbs-sweep]] in place; the chip is in [[berkeley-ref#the-chip]].

## Wide table

{WIDE_TABLE}
## Area

Most area is the sum [@2024patel_pass].

## Power budget

| part | share of current (%) |
|---|---|
| noise | 89 |
| sum | 1 |
''',
    "pages/algorithm/gibbs-sweep.md": '''+++
title = "Gibbs sweep"
tagline = "Update every variable once, in order; see [[p-bit-array]]."
+++
One sweep of $N$ updates; the local field is $h_i = \\sum_j J_{ij} s_j$.

$$E = -\\sum_{i<j} J_{ij} s_i s_j$$

![A sweep, drawn per theme](figures/sweep.svg)

*A caption under the figure.*

## Cost

Each update reads $k$ weights. See [[#open-points|the open points]] and [[open-question]].

> [!NOTE] Reads only, as [[#open-points]] says; writes add $k$ more.
> A short body that shows open.

> [!NOTE] Why reads dominate, at length.
> Line one of the reasons.
> Line two.
> Line three.
> Line four makes it long.

> [!NOTE] The reads per part, in a table.
> | part | reads per update (count) |
> |---|---|
> | sum | 1 |

> [!NOTE] The sweep again, as a figure.
> ![The sweep inside a note](figures/sweep.svg)

> A plain quotation, not a note.

## Open points

What `[[not-a-page]]` would do is a question; code is not checked.

```
[[also-not-checked]]
## not a heading
```

### A *deeper* heading: µ-bits & `code`

Text.
''',
    "pages/reference/berkeley-ref.md": '''+++
title = "Berkeley chip"
tagline = "An outside chip."
refs = ["2026garg_multi"]
+++
## The chip

![The chip, a raster figure](figures/chip.png)

It feeds [[p-bit-array|the array]].

## Results

Claims 600 W m$^{-1}$K$^{-1}$.
''',
    "pages/story/first-argument.md": '''+++
title = "The first argument"
tagline = "One argument, in order."
as_of = 2026-11-30
+++
## Step one

| step | page |
|---|---|
| sweep | [[gibbs-sweep\\|the sweep]] |
| array | [[p-bit-array#power-budget]] |

## Step two

Then [[berkeley-ref]].
''',
    "pages/open/clock-tree.md": '''+++
title = "Clock tree"
tagline = "How far one clock reaches."
numbers = [
  { value = "0.2", unit = "W", label = "the clock, rerun", source = "rerun" },
]
+++
One clock for the whole array.

![A slider setting the clock's share of the power](demos/share.html)

*Drag it.*
''',
    "pages/open/open-question.md": '''+++
title = "Open question"
tagline = "Does the sweep need a clock?"
+++
Nothing yet.

> [!NOTE] The clock's share, to try.
> ![The clock's share, in a note](demos/share.html)
''',
}

# The talk's map over the fixture: a top diagram of three blocks, the last returning, the middle one holding one block;
# two blocks saying what they carry.
DECK = """page = "first-argument"
diagram = "Fixture chain"

[[blocks]]
label = "Array"
page = "p-bit-array"
carries = 's_i'

[[blocks]]
label = "Sweep"
page = "gibbs-sweep"
diagram = "Inside the sweep"
carries = 'h_i'

  [[blocks.blocks]]
  label = "Clock"
  page = "clock-tree"

[[blocks]]
label = "Question"
page = "open-question"
returns = true
"""

# Slides sized to the canvas, off the deck: a first slide opening with a table's units caption (no heading of its
# own), a table too long for any size, a formula and one line on a mostly empty slide, a short figure over one line.
TABLE_SLIDES = ("+++\ntitle = \"Table slides\"\ntagline = \"Tables on slides.\"\n+++\n"
                "### Shares of the power (%)\n\n| part | share (%) |\n|---|---|\n| noise | 89 |\n| sum | 1 |\n\n---\n\n"
                "## Too many rows\n\n| row | power (W) |\n|---|---|\n" + "".join(f"| {row} | {row} |\n" for row in range(60)) + "\n---\n\n"
                "## Mostly empty\n\n$$E = m c^2$$\n\n- One line under the formula.\n\n---\n\n"
                "![A sweep](figures/sweep.svg)\n\n- One line under the figure.\n\n--- reference\n\nText.\n")

# A term card on a slide, a closing line reusing one of its colours; a second slide whose card of six long rows must
# step its legend down to fit; a card pinning one key's colour; a card whose terms and legend rows hold the unknown,
# and a line with it inline; a card mixing plain rows with a keyed one; an equation with no term whose plain rows make
# a card, over one whose list only begins with a plain row and stays a list; a reference part. The example of the syntax.
TERM_CARD = r"""+++
title = "Term card"
tagline = "One equation broken down term by term."
+++
## Heat spreads sideways and drains down

$$-\nabla\cdot(\term{lateral}{K\nabla T})+\term{sink}{\mathcal Y_{\rm sub}T}=\term{source}{p-\langle p\rangle}$$

- {lateral} heat carried sideways along the sheet, $K$ its sheet conductance
- {sink: \mathcal Y_{\rm sub}} heat drained into the substrate, per kelvin of surface temperature
- {source} the absorbed power, its mean removed

The drain $\term{sink}{\mathcal Y_{\rm sub}}$ sets how far the heat spreads.

---

## Six terms, crowded

$$\term{t0}{x_0}+\term{t1}{x_1}+\term{t2}{x_2}+\term{t3}{x_3}+\term{t4}{x_4}+\term{t5}{x_5}=0$$

- {t0} a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide
- {t1} a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide
- {t2} a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide
- {t3} a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide
- {t4} a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide
- {t5} a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide a meaning long enough to run over several lines of the legend, so that six of them crowd the slide

---

## Pinned

$$\term{weight}{w}+\term{field}{E}$$

- {weight@3} the weight, in the colour it has on its figure
- {field} the field

---

## The unknown in red

$$-\nabla\cdot(\term{lateral}{K\nabla \unknown{T}})+\term{sink}{\mathcal Y_{\rm sub}\unknown{T}}=\term{source}{p}$$

- {lateral} heat carried sideways along the sheet
- {sink} heat drained into the substrate
- {source} the absorbed power

On an absorption slide the unknown is the power, $\unknown{p}$.

---

## Plain rows

$$-\nabla\cdot(\term{lateral}{K\nabla \unknown{T}})=p-\langle p\rangle$$

- $\unknown{T}$ the temperature of the sheet
- {lateral} heat carried sideways along the sheet
- $p$ the power the light leaves per unit area
- $\langle p\rangle$ its unit-cell mean

---

## An equation and its key

$$E=mc^2$$

- $E$ the rest energy
- $m$ the mass

$$F=ma$$

- $F$ the force, in an ordinary list
- an item with no symbol

--- reference

The heat equation in words.
"""

# For present mode, with DECK: the array in two slides (the first with no heading of its own, a link to a page with no
# slides) and a reference part; the clock in one slide holding a demo taller than the canvas and a link to a slide's
# heading; the chip's page long enough above its heading that the canvas must scroll to it; TABLE_SLIDES; TERM_CARD. The talk's path: the top diagram, the array's two slides, the top diagram
# again lit on the sweep, the sweep's diagram, the clock's slide, the top diagram again lit on the question, the question's
# reference part.
PRESENT_OVERRIDES = {
    "deck.toml": DECK,
    "pages/hardware/p-bit-array.md": PAGES["pages/hardware/p-bit-array.md"].replace(
        "The array runs a [[gibbs-sweep]] in place; the chip is in [[berkeley-ref#the-chip]].\n\n## Wide table\n",
        "The array runs a [[gibbs-sweep]] in place; the chip is in [[berkeley-ref#the-chip]].\n\n---\n\n## Area\n\n"
        "Most area is the sum [@2024patel_pass].\n\n--- reference\n\n## Wide table\n").replace(
        "## Area\n\nMost area is the sum [@2024patel_pass].\n\n## Power budget", "## Power budget"),
    "pages/open/clock-tree.md": PAGES["pages/open/clock-tree.md"].replace(
        "One clock for the whole array.\n\n![A slider", "## The clock is one\n\n![A slider").replace(
        "*Drag it.*\n", "*Drag it; the area is on [[p-bit-array#area]].*\n\n--- reference\n\nOne clock for the whole array.\n"),
    "pages/open/table-slides.md": TABLE_SLIDES,
    "pages/open/term-card.md": TERM_CARD,
    "pages/reference/berkeley-ref.md": PAGES["pages/reference/berkeley-ref.md"].replace(
        "+++\n## The chip", "+++\n" + "A paragraph above the chip.\n\n" * 30 + "## The chip"),
}

# A demo: a slider and its value, and the theme the viewer tells it (#theme=… on load, a message on a change).
DEMO = '''<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="demo-height" content="120">
<style>:root { color-scheme: light; } :root[data-theme="dark"] { color-scheme: dark; }</style>
<script>
const applyTheme = (theme) => { if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme; };
applyTheme(new URLSearchParams(location.hash.slice(1)).get('theme') || 'light');
addEventListener('message', (event) => applyTheme(event.data && event.data.theme));
</script></head>
<body><input id="share" type="range" min="0" max="100" value="30"><output id="shown">30</output>
<script>
const share = document.getElementById('share');
share.addEventListener('input', () => { document.getElementById('shown').textContent = share.value; });
</script></body></html>
'''

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="120"><rect width="400" height="120" fill="{fill}"/></svg>\n'


def png_bytes(width: int = 64, height: int = 32) -> bytes:
    """A small grey PNG, so the fixture holds a raster figure without a binary file in the repo."""
    def chunk(tag: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
    rows = b"".join(b"\x00" + b"\x90" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def tall_demo(height: int) -> str:
    """The demo declaring another height."""
    return DEMO.replace('content="120"', f'content="{height}"')


def write_data(root: Path, overrides: dict | None = None) -> Path:
    data = Path(root) / "data"
    files = {"schema.toml": SCHEMA, "refs.bib": REFS, **PAGES,
             "figures/sweep-light.svg": SVG.format(fill="#dddddd"), "figures/sweep-dark.svg": SVG.format(fill="#222222"),
             "figures/chip.png": png_bytes(), "demos/share.html": DEMO}
    files.update(overrides or {})
    for relative, content in files.items():
        if content is None:
            continue
        path = data / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return data
