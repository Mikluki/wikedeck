# ABOUTME: Compiles a content repository's data/ tree (pages, schema, refs, figures, demos) into the one JSON file the viewer reads; any error and nothing is written.
# ABOUTME: Entry point: `wikedeck build` (write site/: the viewer and site/data/), `wikedeck check` (validate only), `wikedeck bundle` (also dist/deck.html, one file to send); run in the content repository, or name it with --content-root.
"""Build the deck and its pages.

Source (data/ of the content repository, the only thing an author edits):

    schema.toml              [meta] title and landing page, the kinds (label, colour token) and the number sources
    deck.toml                optional: the talk's map, a tree of blocks (label, page) that present mode draws and walks
    refs.bib                 reference registry, BibTeX: the key is the id a page cites
    pages/<kind>/<id>.md     one page per file: TOML front matter between `+++` lines, then Markdown;
                             or a symlink to such a file in another repository (a linked page)
    figures/                 what a page shows with ![what it shows](figures/x.svg); a linked page
                             shows files beside the file it links to, ![what it shows](x.svg)
    demos/                   interactive demos, one self-contained HTML file each, embedded the way a
                             figure is: ![what it shows](demos/x.html); the viewer runs it in a sandboxed iframe

Output (site/ of the content repository, never edited by hand: a copy of the viewer, and in site/data/):

    graph.json   every page (its slides and reference part), its headings, the mentions between pages, the refs, the
                 deck; the viewer's only input
    graph.js     the same as `window.GRAPH = ...`, so site/index.html opens from file://
    figures/     the figures the pages show, by file name
    demos/       the demos the pages embed, by file name

The one relation is derived: page A mentions page B when A's prose holds [[b]] (or [[b#heading]]);
the viewer reads it both ways ("Mentioned by", the mentions pane). Every link, heading anchor, ref,
figure and front-matter key is checked, and any error writes nothing.
"""

import argparse
import base64
import datetime
import json
import re
import shutil
import sys
import tomllib
import unicodedata
from pathlib import Path

from wikedeck.bib import REF_KEY, Refs

# The viewer's source, shipped inside the package; a build copies it into the content repository's site/.
VIEWER = Path(__file__).resolve().parent / "viewer"
VIEWER_PARTS = ("index.html", "style", "app", "vendor")
TOKENS_CSS = VIEWER / "style" / "tokens.css"
# A content repository: data/ is its source, site/ (the viewer and site/data/) and dist/ what a build writes.
DATA_DIR = "data"
SITE_DIR = "site"
DIST_DIR = "dist"

PAGES_DIR = "pages"
FIGURES_DIR = "figures"
# Where figures are copied, relative to site/; a figure's site path is this plus its file name.
SITE_FIGURES_DIR = "data/figures"
DEMOS_DIR = "demos"
SITE_DEMOS_DIR = "data/demos"
BUNDLE_NAME = "deck.html"

FRONT = re.compile(r"\A\+\+\+\n(.*?)\n\+\+\+\n?(.*)\Z", re.S)
# A page or kind id: lower case, digits, `-` and `_` (an id keeps the name of a linked file's directory,
# `re_hwgraph`). A heading slug has no `_` (slug()).
PAGE_ID = re.compile(r"[a-z0-9][a-z0-9_-]*")

# ==== the page contract ====

PAGE_KEYS = ("title", "tagline", "as_of", "refs", "numbers")
REQUIRED_KEYS = ("title", "tagline")
NUMBER_KEYS = ("value", "unit", "label", "source", "ref", "page")
SCHEMA_TABLES = ("meta", "kind", "numbers")
# [meta]: the index's heading, and the page shown when the address names none (no `landing`: the index).
META_KEYS = ("title", "landing")
KIND_KEYS = ("id", "label", "colour", "blurb", "pinned")
SOURCE_KEYS = ("id", "label", "blurb", "requires")
# What a number source's `requires` may name: the number key every number of that source carries.
SOURCE_REQUIRES = {"ref": "\"<key in refs.bib>\"", "page": "\"<id of the page holding its working>\""}

FIGURE_MEDIA_TYPES = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                      ".webp": "image/webp"}
FIGURE_THEMES = ("light", "dark")

# A demo is one HTML file, run in a sandboxed iframe; the bundle inlines it as a data URI, so it loads nothing
# else: no attribute src="file" or href="file" (only "#…" and "data:…"), no CSS url(file) or @import.
DEMO_SUFFIX = ".html"
DEMO_MEDIA_TYPES = {DEMO_SUFFIX: "text/html;charset=utf-8"}
# The iframe's height in CSS px, declared by the demo: <meta name="demo-height" content="320">.
DEMO_HEIGHT = re.compile(r"""<meta\s+name=["']demo-height["']\s+content=["'](\d+)["']\s*/?>""", re.I)
DEMO_FILE_REFERENCE = re.compile(r"""\s(?:src|href)\s*=\s*["']([^"']*)["']|url\(\s*["']?([^"')\s]*)|@import\s+(?:url\(\s*)?["']?([^"');\s]*)""", re.I)
DEMO_INLINE_TARGETS = ("#", "data:")

# `[[id]]`, `[[id#slug]]`, `[[#slug]]` (this page), each with an optional `|shown text`; in a table
# cell the bar is written `\|`. Groups: 1 the page id, 2 the heading slug, 3 the shown text.
LINK = re.compile(r"\[\[([a-z0-9][a-z0-9_-]*)?(?:#([a-z0-9][a-z0-9-]*))?(?:\\?\|([^\]\n]*))?\]\]")
# Anything written like a link; each must be a LINK.
LINK_LIKE = re.compile(r"\[\[[^\]\n]*\]\]")
REF_CITE = re.compile(rf"\[@({REF_KEY})\]")
MARKDOWN_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]*)\)")

# Markdown structure: fences (``` or ~~~, three or more), ATX headings, setext underlines.
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
ATX_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
SETEXT_UNDERLINE = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
CODE_SPAN = re.compile(r"(`+).+?\1", re.S)
# A blockquote line, its text after the `>`; and an alert marker opening it (only NOTE is one).
QUOTE_LINE = re.compile(r"^ {0,3}> ?(.*)$")
ALERT = re.compile(r"\[!([A-Za-z]+)\](.*)$")
NOTE_ALERT = "NOTE"

# Math is LaTeX between $…$ (and $$…$$ in Markdown), as pandoc reads it; \$ is a dollar sign.
DISPLAY_MATH = re.compile(r"\$\$.+?\$\$", re.S)
INLINE_MATH = re.compile(r"(?<!\\)\$(?=[^\s$])(?:\\.|[^\\$])*?(?<=[^\s\\])\$(?!\d)", re.S)
URL = re.compile(r"<?https?://[^\s>)]+>?")
LINK_TARGET = re.compile(r"\]\([^)\s]*\)")
SUB_SUP_TAG = re.compile(r"</?su[bp]\b", re.I)
SUBSCRIPT = re.compile(r"[A-Za-z0-9]_[A-Za-z0-9{]")
UNICODE_SUP_SUB = re.compile(r"[\u2070-\u209f\u00b9\u00b2\u00b3]")
ASCII_TIMES = re.compile(r"\d[ \t]*x[ \t]*\d")


class Errors(list):
    """Build errors (nothing is written) plus `notes`, which are reported but do not block."""

    def __init__(self):
        super().__init__()
        self.notes = []

    def add(self, where, message):
        self.append(f"{where}: {message}")


def listed(names) -> str:
    return ", ".join(str(name) for name in names) or "(none)"


def slug(text: str) -> str:
    """A heading's anchor: accents folded, anything not ASCII dropped, lower case, every run of
    other characters one `-`, none at either end. viewer/app/model.js (`model.slug`) computes the same."""
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")


def heading_label(text: str) -> str:
    """A heading as quick-open and heading links show it: emphasis and code marks gone, math kept."""
    return re.sub(r"\*\*|__|(?<!\\)\*|`", "", text).strip()


# ==== Markdown structure ====


def prose_lines(body: str):
    """(line number, line, in_fence) for every line of `body`; fence lines count as inside."""
    fence = None
    for number, line in enumerate(body.split("\n"), 1):
        opener = FENCE.match(line)
        if fence is None and opener:
            fence = opener.group(1)
            yield number, line, True
        elif fence is not None:
            if opener and opener.group(1)[0] == fence[0] and len(opener.group(1)) >= len(fence) and not line.strip(" `~"):
                fence = None
            yield number, line, True
        else:
            yield number, line, False


def without_code(body: str) -> str:
    """The body with fenced blocks blanked and code spans spaced out, so a check reads only prose."""
    lines = [("" if in_fence else line) for _, line, in_fence in prose_lines(body)]
    return CODE_SPAN.sub(lambda span: " " * len(span.group(0)), "\n".join(lines))


def headings(body: str, where: str, first_line: int, errors: Errors, slide_of_line: dict[int, int] | None = None) -> list[dict]:
    """Every heading of the body, in order: {level, text, slug, slide}. A body holds `## ` to `###### `
    only (the title is the page's one level 1), written with #; links and citations stay out.
    `first_line` is the file's line number of the body's first line, for the messages; `slide_of_line`
    (Slides) gives each heading the slide it is on, `slide` None in the reference part."""
    found, previous = [], ""
    for number, line, in_fence in prose_lines(body):
        slide_number = (slide_of_line or {}).get(number)
        number += first_line - 1
        at = f"{where}:{number}"
        if in_fence:
            previous = ""
            continue
        heading = ATX_HEADING.match(line)
        if heading:
            level, text = len(heading.group(1)), heading.group(2).strip()
            if level == 1:
                errors.add(at, f"'# {text}': the title is the page's only level-1 heading; start the body's headings at ##")
            elif LINK_LIKE.search(text) or REF_CITE.search(text):
                errors.add(at, f"heading {text!r} holds a [[link]] or [@cite]; keep headings plain so their anchors are stable")
            elif not slug(text):
                errors.add(at, f"heading {text!r} has no letter or digit to make its anchor from")
            else:
                found.append({"level": level, "text": heading_label(text), "slug": slug(text), "slide": slide_number, "_line": number})
        elif (SETEXT_UNDERLINE.match(line) and previous.strip() and not LIST_ITEM.match(previous)
              and "|" not in previous and not ATX_HEADING.match(previous)):
            errors.add(at, "a line of = or - right under text makes a heading the build cannot anchor; "
                           "write headings with ##, or leave a blank line above a rule")
        previous = line
    first = {}
    for heading in found:
        if heading["slug"] in first:
            errors.add(f"{where}:{heading['_line']}", f"heading {heading['text']!r} has the anchor {heading['slug']!r}, "
                                                      f"as the heading on line {first[heading['slug']]} does; rename one")
        else:
            first[heading["slug"]] = heading["_line"]
    for heading in found:
        del heading["_line"]
    return found


# ==== slides ====

# A page body is its slides, then its reference part: a line of exactly SLIDE_BREAK separates two slides, a line of
# exactly REFERENCE_BREAK ends the slides and starts the reference part. A body with neither is all reference.
SLIDE_BREAK = "---"
REFERENCE_BREAK = "--- reference"
# A line that looks like either marker without being one (`----`, `--- `, ` ---`, `--- References`); an error, so a
# typo never passes as a horizontal rule. A table's delimiter row holds a `|` and is not matched.
BREAK_LIKE = re.compile(r"^\s*-{3,}[ \t]*(?:[A-Za-z].*)?$")


class Slides:
    """A body cut at its markers: the slides (Markdown each), the reference part, and the slide each body line is on."""

    def __init__(self, body: str, where: str, first_line: int, errors: Errors):
        self.slides: list[str] = []
        self.reference = body
        # Body line number (1 = the body's first line) -> the slide it is on (1 = the first), absent in the reference part.
        self.slide_of_line: dict[int, int] = {}
        # The body with each marker line blanked, so a heading check reads no `---` as a setext underline.
        self.unmarked = body
        # Body line numbers of the markers, where one slide (or the reference part) ends and the next starts.
        self.break_lines: set[int] = set()
        lines = body.split("\n")
        breaks = [(number, line) for number, line, in_fence in prose_lines(body) if not in_fence and BREAK_LIKE.match(line)]
        for number, line in breaks:
            if line not in (SLIDE_BREAK, REFERENCE_BREAK):
                errors.add(f"{where}:{number + first_line - 1}",
                           f"{line!r} looks like a slide marker: a line of exactly {SLIDE_BREAK} separates two slides, "
                           f"exactly {REFERENCE_BREAK} starts the reference part")
        breaks = [(number, line) for number, line in breaks if line in (SLIDE_BREAK, REFERENCE_BREAK)]
        self.break_lines = {number for number, _ in breaks}
        if not breaks:
            return
        reference_at = None
        slide_starts = [1]  # body line numbers each slide starts on
        for number, line in breaks:
            at = f"{where}:{number + first_line - 1}"
            if reference_at is not None:
                errors.add(at, f"{line} after the {REFERENCE_BREAK} on line {reference_at + first_line - 1}: slides come first, "
                               "then one reference part")
                continue
            if line == REFERENCE_BREAK:
                reference_at = number
            slide_starts.append(number + 1)
        slide_ends = [start - 1 for start in slide_starts[1:]]  # the marker line closing each slide
        if reference_at is None:
            slide_ends.append(len(lines) + 1)
        for index, (start, end) in enumerate(zip(slide_starts, slide_ends)):
            text = "\n".join(lines[start - 1:end - 1]).strip("\n")
            if not text.strip():
                closing = end + first_line - 1
                errors.add(f"{where}:{min(closing, len(lines) + first_line - 1)}",
                           f"slide {index + 1} is empty; a page with no slides needs no marker"
                           if index == 0 and end == reference_at else f"slide {index + 1} is empty: two markers with nothing between, "
                           "or a marker at the start or end of the body")
            self.slides.append(text)
            for number in range(start, end):
                self.slide_of_line[number] = index + 1
        self.reference = "\n".join(lines[reference_at:]).strip("\n") if reference_at is not None else ""
        if reference_at is not None and not self.reference.strip():
            errors.add(f"{where}:{reference_at + first_line - 1}", f"nothing after {REFERENCE_BREAK}; drop the marker, "
                                                                     "or put the reference part under it")
        marker_lines = {number for number, _ in breaks}
        self.unmarked = "\n".join("" if number in marker_lines else line for number, line in enumerate(lines, 1))


# ==== term cards ====

# A term card: a display equation `$$…$$` on lines of its own whose terms are wrapped `\term{key}{…}`, then, directly
# under it (at most one blank line between), a legend: a list whose every item opens with `{key}` or `{key: TeX}`
# and goes on with the term's meaning, or is a plain row: `$TeX$`, a space, and the symbol's meaning, in ink. An
# equation with no `\term` and a list of plain rows alone under it is a card too, the full key to its equation; a list
# under it that only begins with plain rows is an ordinary list. The viewer draws the two as one card, each term and its legend row in one
# colour of the palette (tokens.css --term-1 … --term-6): the slot a legend row pins (`{key@3}`), else the lowest free
# slot by order of first appearance in the equation, then by the legend's order for a key with a symbol of its own. After a card, inline math on the same slide (or in the same
# reference part) may colour a term again with `\term{key}{…}`, one of that card's keys.
TERM = re.compile(r"\\term(?![A-Za-z])")
TERM_HEAD = re.compile(r"\\term\{([A-Za-z][A-Za-z0-9_-]*)\}\{")
TERM_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
TERM_COLOURS = 6
DISPLAY_OPEN = re.compile(r"^ {0,3}\$\$")
PLAIN_ROW = re.compile(r"(" + INLINE_MATH.pattern + r")[ \t]+\S", re.S)
LEGEND_ITEM = re.compile(r"^ {0,3}[-*+][ \t]+(\{.*|" + INLINE_MATH.pattern + r"[ \t]+\S.*)$")
LIST_ITEM_START = re.compile(r"^ {0,3}[-*+][ \t]+")
# A legend item's head, `{key}` or `{key: TeX}` with braces nested up to three deep, for the notation check to read past.
LEGEND_HEAD = re.compile(r"^ {0,3}[-*+][ \t]+\{(?:[^{}\n]|\{(?:[^{}\n]|\{[^{}\n]*\})*\})*\}", re.M)


class TermCards:
    """The term cards of a page body, checked: every `\\term` in a card's equation has a legend row, every keyed legend
    row a term or a symbol of its own, at most TERM_COLOURS keys a card, and any other `\\term` follows a card on its slide."""

    @staticmethod
    def braced(text: str, start: int) -> int:
        """The index just past the `}` closing the group whose `{` is at `start`, or -1 if it never closes."""
        depth = 0
        for index in range(start, len(text)):
            if text[index] == "{" and (index == 0 or text[index - 1] != "\\"):
                depth += 1
            elif text[index] == "}" and text[index - 1] != "\\":
                depth -= 1
                if depth == 0:
                    return index + 1
        return -1

    @staticmethod
    def term_keys(tex: str, at: str, errors: Errors) -> list[str]:
        """The keys of the `\\term{key}{…}` in `tex`, in order, each once; a malformed one reported."""
        keys = []
        for found in TERM.finditer(tex):
            head = TERM_HEAD.match(tex, found.start())
            if not head or TermCards.braced(tex, head.end() - 1) < 0:
                errors.add(at, f"{tex[found.start():found.start() + 30]!r}: write a term as \\term{{key}}{{TeX}}, the key a word")
                continue
            if head.group(1) not in keys:
                keys.append(head.group(1))
        return keys

    @staticmethod
    def legend_row(item: str, at: str, errors: Errors) -> tuple[str, str | None, int | None] | None:
        """A legend item's key, its own symbol (or None) and its pinned palette slot (or None), from the text after its
        list mark: `{key}`, `{key: TeX}`, either with `@<slot>` after the key."""
        end = TermCards.braced(item, 0)
        if end < 0:
            errors.add(at, f"legend item {item!r}: its {{key}} never closes")
            return None
        key, colon, symbol = item[1:end - 1].partition(":")
        key, at_sign, slot = key.strip().partition("@")
        key = key.strip()
        if not TERM_KEY.fullmatch(key):
            errors.add(at, f"legend item {item!r}: {{{key}}} is not a key; write {{key}} or {{key: TeX}}, the key a word")
            return None
        pinned = None
        if at_sign:
            if not slot.strip().isdigit() or not 1 <= int(slot) <= TERM_COLOURS:
                errors.add(at, f"legend item {item!r}: @{slot.strip()} is no palette slot; pin one of 1 to {TERM_COLOURS}")
            else:
                pinned = int(slot)
        if colon and not symbol.strip():
            errors.add(at, f"legend item {item!r}: {{{key}:}} names no symbol; write {{{key}}} to show the term's own TeX")
        return key, symbol.strip() if colon else None, pinned

    @staticmethod
    def check(body: str, break_lines: set[int], where: str, first_line: int, errors: Errors):
        lines = without_code(body).split("\n")
        card_keys: set[str] = set()  # the keys of the last card on this slide (or in the reference part)
        index = 0
        while index < len(lines):
            number = index + 1
            at = f"{where}:{number + first_line - 1}"
            if number in break_lines:
                card_keys = set()
                index += 1
                continue
            if DISPLAY_OPEN.match(lines[index]):
                start = index
                text = lines[index].strip()[2:]
                while "$$" not in text and index + 1 < len(lines):
                    index += 1
                    text += "\n" + lines[index]
                tex = text.split("$$", 1)[0]
                after = index + 1
                if after < len(lines) and not lines[after].strip() and after + 1 < len(lines) and LEGEND_ITEM.match(lines[after + 1]):
                    after += 1
                legend = []  # (line index, item text)
                while after < len(lines) and LEGEND_ITEM.match(lines[after]):
                    legend.append((after, LEGEND_ITEM.match(lines[after]).group(1)))
                    after += 1
                    while after < len(lines) and lines[after][:1] in (" ", "\t") and lines[after].strip() and not LIST_ITEM_START.match(lines[after]):
                        after += 1
                list_goes_on = after < len(lines) and LIST_ITEM_START.match(lines[after])
                if legend and not TERM.search(tex) and all(item.startswith("$") for _, item in legend) and list_goes_on:
                    legend = []  # a list that only begins with plain rows: no card, an ordinary list
                elif legend and list_goes_on:
                    errors.add(f"{where}:{after + first_line}", "every item of a legend opens with {key}, {key: TeX} or $TeX$ "
                                                                "and its meaning")
                if legend or TERM.search(tex):
                    card_keys = TermCards.card(tex, legend, f"{where}:{start + first_line}", where, first_line, errors)
                    index = after
                    continue
                index = start  # an equation that is no card: its \term, if any, is read as a reuse below
                lines_text = text
                TermCards.reuses(lines_text, card_keys, at, errors)
                index = index + lines_text.count("\n") + 1
                continue
            TermCards.reuses(LEGEND_HEAD.sub(" ", lines[index]), card_keys, at, errors)
            index += 1

    @staticmethod
    def card(tex: str, legend: list, at: str, where: str, first_line: int, errors: Errors) -> set[str]:
        keys = TermCards.term_keys(tex, at, errors)
        rows, pins = {}, {}
        plain_symbols = []  # (where, a plain row's TeX)
        for line_index, item in legend:
            if plain := PLAIN_ROW.match(item):
                plain_symbols.append((f"{where}:{line_index + first_line}", plain.group(1)))
                continue
            row = TermCards.legend_row(item, f"{where}:{line_index + first_line}", errors)
            if row is None:
                continue
            key, symbol, slot = row
            if slot is not None and slot in pins.values():
                other = next(pinned_key for pinned_key, pinned_slot in pins.items() if pinned_slot == slot)
                errors.add(f"{where}:{line_index + first_line}", f"legend row {{{key}@{slot}}}: slot {slot} is pinned to {{{other}}} already on this card")
            elif slot is not None:
                pins[key] = slot
            if key in rows:
                errors.add(f"{where}:{line_index + first_line}", f"legend row {{{key}}} twice; one row a term")
            rows[key] = symbol
            if key not in keys and symbol is None:
                errors.add(f"{where}:{line_index + first_line}", f"legend row {{{key}}}: no \\term{{{key}}}{{…}} in the equation above "
                                                                f"and no symbol of its own; write {{{key}: TeX}}, or wrap the term")
        if not legend:
            errors.add(at, f"\\term{{{keys[0] if keys else '…'}}}: a term outside a card; put a legend under the equation, "
                           "a list whose items open with {key}")
        for key in keys:
            if legend and key not in rows:
                errors.add(at, f"\\term{{{key}}} has no legend row: add - {{{key}}} <its meaning> under the equation")
        colours = list(dict.fromkeys(keys + list(rows)))
        if len(colours) > TERM_COLOURS:
            errors.add(at, f"a card colours {len(colours)} terms ({listed(colours)}); the palette has {TERM_COLOURS}")
        for plain_at, symbol in plain_symbols:
            TermCards.reuses(symbol, set(colours), plain_at, errors)
        return set(colours)

    @staticmethod
    def reuses(text: str, card_keys: set[str], at: str, errors: Errors):
        """A `\\term` outside a card's equation names a key of the last card above it on the slide."""
        for found in TERM.finditer(text):
            head = TERM_HEAD.match(text, found.start())
            key = head.group(1) if head else None
            if key is None:
                errors.add(at, f"{text[found.start():found.start() + 30]!r}: write a term as \\term{{key}}{{TeX}}, the key a word")
            elif key not in card_keys:
                errors.add(at, f"\\term{{{key}}} outside a card: a term is coloured in a card's equation, or after a card on "
                               f"the same slide with one of its keys ({listed(sorted(card_keys))})")


def check_notes(body: str, where: str, first_line: int, errors: Errors):
    """A note is `> [!NOTE] summary` then `>` body lines: the summary is required, NOTE is the only
    alert type, and a note holds no heading (its anchor would sit in a fold the heading folds ignore)."""
    in_note = False
    for number, line, in_fence in prose_lines(body):
        at = f"{where}:{number + first_line - 1}"
        quote = None if in_fence else QUOTE_LINE.match(line)
        if quote is None:
            in_note = False
            continue
        alert = ALERT.match(quote.group(1))
        if alert and alert.group(1) != NOTE_ALERT:
            errors.add(at, f"[!{alert.group(1)}] is not an alert type the pages have; write [!{NOTE_ALERT}], or a plain > for a quotation")
        elif alert:
            in_note = True
            if not alert.group(2).strip():
                errors.add(at, f"[!{NOTE_ALERT}] needs its summary on the same line: > [!{NOTE_ALERT}] One-line summary.")
        elif in_note and ATX_HEADING.match(quote.group(1)):
            errors.add(at, f"a heading inside a note: {quote.group(1).strip()!r}; move it out of the note, or make it prose")


# ==== notation ====


class Notation:
    """Every ^, subscript `_`, Unicode superscript or subscript and $ sits inside $…$ math, and a
    product of numbers is written with ×, not x; code, links, citations and URLs are read past."""

    PROSE_SKIPS = (DISPLAY_MATH, INLINE_MATH, LINK_LIKE, REF_CITE, URL, LINK_TARGET, LEGEND_HEAD)
    PLAIN_SKIPS = (INLINE_MATH, LINK_LIKE, REF_CITE, URL)

    @staticmethod
    def near(text: str, start: int) -> str:
        return repr(text[max(0, start - 20):start + 20].replace("\n", " "))

    @staticmethod
    def check(text: str, skipped: tuple, where: str, field: str, errors: Errors):
        if match := SUB_SUP_TAG.search(text):
            errors.add(where, f"{field}: HTML <sub>/<sup> near {Notation.near(text, match.start())}; write the math as LaTeX in $…$")
        rest = text
        for pattern in skipped:
            rest = pattern.sub(" ", rest)
        rest = rest.replace("\\$", "  ")
        for pattern, what in ((re.compile(r"\^"), "^"), (SUBSCRIPT, "a subscript _")):
            if match := pattern.search(rest):
                errors.add(where, f"{field}: {what} outside $…$ near {Notation.near(rest, match.start())}; "
                                  "write math as LaTeX, e.g. $10^6$, $J_{ij}$, and a name in `code`")
        if match := UNICODE_SUP_SUB.search(rest):
            errors.add(where, f"{field}: Unicode superscript or subscript {match.group(0)!r} outside $…$ near "
                              f"{Notation.near(rest, match.start())}; write it as LaTeX, e.g. $n^3$")
        if match := ASCII_TIMES.search(rest):
            errors.add(where, f"{field}: x between numbers near {Notation.near(rest, match.start())}; write ×, e.g. 2 × 2 mm")
        if match := re.search(r"\$", rest):
            errors.add(where, f"{field}: a $ that opens no formula near {Notation.near(rest, match.start())}; "
                              "close the math, or write \\$ for a dollar sign")

    @staticmethod
    def markdown(text: str, where: str, field: str, errors: Errors):
        Notation.check(without_code(text), Notation.PROSE_SKIPS, where, field, errors)

    @staticmethod
    def plain(text: str, where: str, field: str, errors: Errors):
        if match := DISPLAY_MATH.search(text):
            errors.add(where, f"{field}: display math $$…$$ near {Notation.near(text, match.start())}; a one-line field takes inline $…$ only")
            return
        Notation.check(text, Notation.PLAIN_SKIPS, where, field, errors)


# ==== schema ====


def css_tokens(path: Path = TOKENS_CSS) -> set[str]:
    """The custom properties tokens.css defines, without the leading --."""
    if not path.exists():
        return set()
    return set(re.findall(r"^\s*--([a-z0-9-]+)\s*:", path.read_text(encoding="utf-8"), re.M))


def check_schema(schema: dict, where: str, tokens: set[str], errors: Errors) -> tuple[dict, dict]:
    """The kinds and number sources by id, after reporting anything the build cannot honour."""
    for key in schema:
        if key not in SCHEMA_TABLES:
            errors.add(where, f"unknown table or key {key!r}; schema.toml holds {listed(SCHEMA_TABLES)}")
    if not str(schema.get("meta", {}).get("title", "")).strip():
        errors.add(where, "[meta] needs a title (the index page's heading)")
    for key in schema.get("meta", {}):
        if key not in META_KEYS:
            errors.add(where, f"[meta]: unknown key {key!r} (allowed: {listed(META_KEYS)})")
    kinds = {}
    for kind in schema.get("kind", []):
        kind_id = kind.get("id")
        if not isinstance(kind_id, str) or not PAGE_ID.fullmatch(kind_id):
            errors.add(where, f"a [[kind]] needs an id of a-z, 0-9, - and _: {kind}")
            continue
        for key in kind:
            if key not in KIND_KEYS:
                errors.add(where, f"kind {kind_id!r}: unknown key {key!r} (allowed: {listed(KIND_KEYS)})")
        if not kind.get("label"):
            errors.add(where, f"kind {kind_id!r} needs a label")
        colour = kind.get("colour")
        if not isinstance(colour, str) or colour not in tokens:
            errors.add(where, f"kind {kind_id!r}: colour = {colour!r} is not a token in wikedeck's viewer/style/tokens.css (e.g. \"cat-1\")")
        if kind_id in kinds:
            errors.add(where, f"kind {kind_id!r} is declared twice")
        pinned = kind.get("pinned", [])
        if not isinstance(pinned, list) or not all(isinstance(page_id, str) for page_id in pinned):
            errors.add(where, f"kind {kind_id!r}: pinned must be a list of page ids")
            pinned = []
        kinds[kind_id] = {"id": kind_id, "label": kind.get("label", kind_id), "colour": colour, "blurb": kind.get("blurb", ""),
                          "pinned": list(dict.fromkeys(pinned))}
    if not kinds:
        errors.add(where, "no [[kind]] declared")
    sources = {}
    for source in schema.get("numbers", {}).get("sources", []):
        if not source.get("id") or not source.get("label") or not source.get("blurb"):
            errors.add(where, f"a [numbers] source needs id, label and blurb: {source}")
            continue
        for key in source:
            if key not in SOURCE_KEYS:
                errors.add(where, f"source {source['id']!r}: unknown key {key!r} (allowed: {listed(SOURCE_KEYS)})")
        if "requires" in source and source["requires"] not in SOURCE_REQUIRES:
            errors.add(where, f"source {source['id']!r}: requires = {source['requires']!r}, want one of {listed(SOURCE_REQUIRES)}")
        sources[source["id"]] = source
    if not sources:
        errors.add(where, "no [numbers] source declared")
    return kinds, sources


# ==== pages ====


def load_page(path: Path, data_root: Path, errors: Errors) -> dict | None:
    """One page file as {id, kind, source, front, body}, or None after reporting why it cannot be read."""
    where = path.relative_to(data_root.parent).as_posix()
    relative = path.relative_to(data_root / PAGES_DIR)
    if len(relative.parts) != 2:
        errors.add(where, f"a page lives at data/{PAGES_DIR}/<kind>/<id>.md")
        return None
    match = FRONT.match(path.read_text(encoding="utf-8"))
    if not match:
        errors.add(where, "missing +++ front matter (the file must start with a line '+++')")
        return None
    try:
        front = tomllib.loads(match.group(1))
    except tomllib.TOMLDecodeError as exc:
        errors.add(where, f"front matter is not valid TOML: {exc}")
        return None
    return {"id": path.stem, "kind": relative.parts[0], "source": where, "front": front, "body": match.group(2),
            "body_line": match.string.count("\n", 0, match.start(2)) + 1,
            "linked_dir": path.resolve().parent if path.is_symlink() else None}


def check_numbers(numbers, sources: dict, where: str, errors: Errors) -> list[dict]:
    if not isinstance(numbers, list):
        errors.add(where, "numbers must be a list of tables { value, unit, label, source, ... }")
        return []
    kept = []
    for number in numbers:
        if not isinstance(number, dict):
            errors.add(where, f"number {number!r} must be a table {{ value, unit, label, source, ... }}")
            continue
        shown = number.get("value")
        source = number.get("source")
        if shown is None or shown == "":
            errors.add(where, "a number without a value")
        if source not in sources:
            errors.add(where, f"number {shown!r}: source = {source!r}, want one of {listed(sources)}")
        for key in number:
            if key not in NUMBER_KEYS:
                errors.add(where, f"number {shown!r}: unknown key {key!r} (allowed: {listed(NUMBER_KEYS)})")
        required_key = sources.get(source, {}).get("requires")
        if required_key in SOURCE_REQUIRES and not number.get(required_key):
            errors.add(where, f"number {shown!r}: a {source} number needs {required_key} = {SOURCE_REQUIRES[required_key]}")
        for key in ("unit", "label"):
            Notation.plain(str(number.get(key, "")), where, f"number {shown!r} {key}", errors)
        Notation.plain(str(shown), where, "number value", errors)
        kept.append({key: (str(entry) if key == "value" else entry) for key, entry in number.items()})
    return kept


def compile_page(raw: dict, kinds: dict, sources: dict, errors: Errors) -> dict:
    where, front = raw["source"], raw["front"]
    if not PAGE_ID.fullmatch(raw["id"]):
        errors.add(where, f"file name {raw['id']!r} is not an id (a-z, 0-9, - and _)")
    if raw["kind"] not in kinds:
        errors.add(where, f"kind {raw['kind']!r} (the directory {PAGES_DIR}/{raw['kind']}/) is not a [[kind]] in schema.toml ({listed(kinds)})")
    for key in front:
        if key not in PAGE_KEYS:
            errors.add(where, f"unknown front-matter key {key!r}; a page holds {listed(PAGE_KEYS)}")
    for key in REQUIRED_KEYS:
        if not isinstance(front.get(key), str) or not front[key].strip():
            errors.add(where, f"missing {key} (one line of text)")
    for key in REQUIRED_KEYS:
        if isinstance(front.get(key), str):
            if "\n" in front[key].strip():
                errors.add(where, f"{key} is one line")
            Notation.plain(front[key], where, key, errors)
    as_of = front.get("as_of")
    if as_of is not None and (type(as_of) is not datetime.date):
        errors.add(where, f"as_of = {as_of!r} is not a date; write it unquoted: as_of = 2026-12-01")
        as_of = None
    refs = front.get("refs", [])
    if not isinstance(refs, list) or not all(isinstance(ref, str) for ref in refs):
        errors.add(where, "refs must be a list of refs.bib keys")
        refs = []
    Notation.markdown(raw["body"], where, "body", errors)
    cut = Slides(raw["body"], where, raw["body_line"], errors)
    check_notes(cut.unmarked, where, raw["body_line"], errors)
    TermCards.check(raw["body"], cut.break_lines, where, raw["body_line"], errors)
    return {
        "id": raw["id"],
        "kind": raw["kind"],
        "title": str(front.get("title", raw["id"])).strip(),
        "tagline": str(front.get("tagline", "")).strip(),
        "as_of": as_of.isoformat() if as_of else None,
        "numbers": check_numbers(front.get("numbers", []), sources, where, errors),
        "refs": list(dict.fromkeys(refs)),
        "body": raw["body"],  # the build's own: build() drops it, the viewer reads `slides` and `reference`
        "slides": cut.slides,
        "reference": cut.reference.strip("\n"),
        "headings": headings(cut.unmarked, where, raw["body_line"], errors, cut.slide_of_line),
        "figures": {},
        "demos": {},
        "source": where,
    }


def page_mentions(page: dict, pages_by_id: dict, absent_ids: set, ref_ids: set, errors: Errors) -> list[str]:
    """Check every [[link]] and [@cite] of a page's prose; return the other pages it mentions (links to), in order.

    A link to an absent page (a linked page whose file is not on this disk) is a note, not an error.
    """
    where = page["source"]
    prose = without_code(page["body"])
    targets = []
    for link_text in LINK_LIKE.findall(prose) + LINK_LIKE.findall(page["tagline"]):
        link = LINK.fullmatch(link_text)
        if not link or not (link.group(1) or link.group(2)):
            errors.add(where, f"{link_text} is not a link: write [[page-id]], [[page-id#heading-slug]], [[#heading-slug]], "
                              "each with an optional |shown text")
            continue
        target_id, heading_slug = link.group(1) or page["id"], link.group(2)
        target = pages_by_id.get(target_id)
        if target is None and target_id in absent_ids:
            errors.notes.append(f"{where}: {link_text} links a page that is not on this disk; the viewer shows it as text")
            continue
        if target is None:
            errors.add(where, f"{link_text}: no page has the id {target_id!r}")
            continue
        if heading_slug and heading_slug not in {heading["slug"] for heading in target["headings"]}:
            errors.add(where, f"{link_text}: page {target_id!r} has no heading {heading_slug!r} "
                              f"(its anchors: {listed(heading['slug'] for heading in target['headings'])})")
            continue
        if target_id != page["id"] and target_id not in targets:
            targets.append(target_id)
    cited = REF_CITE.findall(prose)
    for number in page["numbers"]:
        if number.get("ref"):
            cited.append(number["ref"])
        holder = number.get("page")
        if holder is not None and holder in absent_ids:
            errors.notes.append(f"{where}: number {number.get('value')!r}: page {holder!r} is not on this disk")
        elif holder is not None and holder not in pages_by_id:
            errors.add(where, f"number {number.get('value')!r}: page {holder!r} is not a page id")
    for ref in cited:
        if ref not in ref_ids:
            errors.add(where, f"[@{ref}] is not in refs.bib")
        elif ref not in page["refs"]:
            page["refs"].append(ref)
    for ref in page["refs"]:
        if ref not in ref_ids and ref not in cited:
            errors.add(where, f"refs: {ref!r} is not in refs.bib")
    return targets


def checked_figure(target: str, where: str, data_root: Path, linked_dir: Path | None, errors: Errors) -> dict[str, Path] | None:
    """The figure's file for each theme, or None after reporting why `target` names none.

    `figures/x.svg` alone serves both themes; `figures/x-light.svg` with `figures/x-dark.svg`, one each.
    On a linked page (`linked_dir`, the directory of the file it links to) the image is `x.svg`, a file there.
    """
    authored = Path(target)
    if linked_dir is not None:
        if len(authored.parts) != 1 or authored.name in (".", ".."):
            errors.add(where, f"image {target!r} is not a file name: a linked page's figure is a file beside the file it links to")
            return None
        folder = linked_dir
    elif len(authored.parts) != 2 or authored.parts[0] != FIGURES_DIR:
        errors.add(where, f"image {target!r} is not {FIGURES_DIR}/<file name>: every figure is a file directly in data/{FIGURES_DIR}/")
        return None
    else:
        folder = data_root
    if authored.suffix.lower() not in FIGURE_MEDIA_TYPES:
        errors.add(where, f"image {target!r} is not a type the viewer shows ({listed(FIGURE_MEDIA_TYPES)})")
        return None
    variants = {theme: authored.with_name(f"{authored.stem}-{theme}{authored.suffix}") for theme in FIGURE_THEMES}
    present = [theme for theme in FIGURE_THEMES if (folder / variants[theme]).is_file()]
    if (folder / authored).is_file():
        if present:
            errors.add(where, f"figure {target!r} is ambiguous: keep {authored.name} alone, or only its -light and -dark pair")
            return None
        return {theme: folder / authored for theme in FIGURE_THEMES}
    if not present:
        errors.add(where, f"figure {target!r} is not a file in {'the linked directory' if linked_dir else 'data/'} (nor its -light / -dark pair)")
        return None
    if len(present) == 1:
        missing = next(theme for theme in FIGURE_THEMES if theme not in present)
        errors.add(where, f"figure {target!r}: {variants[present[0]].name} has no {variants[missing].name}; a pair needs both")
        return None
    return {theme: folder / variants[theme] for theme in FIGURE_THEMES}


def page_figures(page: dict, data_root: Path, linked_dir: Path | None, errors: Errors) -> list[tuple[str, Path]]:
    """Fill the page's `figures` (an image's target -> {light, dark, raster}); return (site path, file) pairs to copy.

    A linked page's figure is copied as `<page id>-<file name>`: two linked directories may hold the same name.
    An image whose target is an .html file is a demo (page_demos).
    """
    prefix = f"{page['id']}-" if linked_dir is not None else ""
    pairs = []
    for image in MARKDOWN_IMAGE.finditer(without_code(page["body"])):
        alt, target = image.group(1).strip(), image.group(2)
        if not alt:
            errors.add(page["source"], f"image {image.group(0)!r} has no alt text; write what it shows: ![what it shows]({target})")
        if target in page["figures"] or Path(target).suffix.lower() == DEMO_SUFFIX:
            continue
        files = checked_figure(target, page["source"], data_root, linked_dir, errors)
        if files is None:
            continue
        page["figures"][target] = {theme: f"{SITE_FIGURES_DIR}/{prefix}{files[theme].name}" for theme in FIGURE_THEMES}
        page["figures"][target]["raster"] = Path(target).suffix.lower() != ".svg"
        pairs += [(page["figures"][target][theme], files[theme]) for theme in FIGURE_THEMES]
    return pairs


def checked_demo(target: str, where: str, data_root: Path, linked_dir: Path | None, errors: Errors) -> tuple[Path, int] | None:
    """The demo's file and its declared height, or None after reporting why `target` names no demo the bundle can inline.

    `demos/x.html` is a file directly in data/demos/; on a linked page, `x.html` is a file beside the file it links to.
    """
    authored = Path(target)
    if linked_dir is not None:
        if len(authored.parts) != 1 or authored.name in (".", ".."):
            errors.add(where, f"demo {target!r} is not a file name: a linked page's demo is a file beside the file it links to")
            return None
        path = linked_dir / authored
    elif len(authored.parts) != 2 or authored.parts[0] != DEMOS_DIR:
        errors.add(where, f"demo {target!r} is not {DEMOS_DIR}/<file name>{DEMO_SUFFIX}: every demo is a file directly in data/{DEMOS_DIR}/")
        return None
    else:
        path = data_root / authored
    if not path.is_file():
        errors.add(where, f"demo {target!r} is not a file in {'the linked directory' if linked_dir else 'data/'}")
        return None
    html = path.read_text(encoding="utf-8")
    height = DEMO_HEIGHT.search(html)
    if not height or int(height.group(1)) == 0:
        errors.add(where, f"demo {target!r} declares no height: put <meta name=\"demo-height\" content=\"320\"> (CSS px) in its <head>")
        return None
    for reference in DEMO_FILE_REFERENCE.finditer(html):
        named = next(group for group in reference.groups() if group is not None)
        if named and not named.startswith(DEMO_INLINE_TARGETS):
            errors.add(where, f"demo {target!r} loads {named!r} ({reference.group(0).strip()!r}); a demo is one file: "
                              "inline its scripts, styles and images (data: URIs)")
            return None
    return path, int(height.group(1))


def page_demos(page: dict, data_root: Path, linked_dir: Path | None, errors: Errors) -> list[tuple[str, Path]]:
    """Fill the page's `demos` (an .html image target -> {src, height}); return (site path, file) pairs to copy.

    A linked page's demo is copied as `<page id>-<file name>`, as its figures are.
    """
    prefix = f"{page['id']}-" if linked_dir is not None else ""
    pairs = []
    for image in MARKDOWN_IMAGE.finditer(without_code(page["body"])):
        target = image.group(2)
        if Path(target).suffix.lower() != DEMO_SUFFIX or target in page["demos"]:
            continue
        found = checked_demo(target, page["source"], data_root, linked_dir, errors)
        if found is None:
            continue
        path, height = found
        page["demos"][target] = {"src": f"{SITE_DEMOS_DIR}/{prefix}{path.name}", "height": height}
        pairs.append((page["demos"][target]["src"], path))
    return pairs


# ==== the deck ====

# data/deck.toml, the talk's map: a root (`page`, `diagram`, `blocks`, optionally a `label` naming its page's own
# slides in present mode's status line) and, under it, blocks, each a `label`
# and a `page`; optionally `carries` (TeX for what the block hands to the next, drawn on its outgoing arrow), `row`
# (a caption: consecutive blocks with one caption form one row of their diagram), `group` (a name: consecutive
# blocks of one row with one name are drawn inside one frame, the name at its top; visual only), `blocks` of its own (drawn as their `diagram` when it names one;
# without, the block is a plain box and its blocks are walked in order), or `returns` on the last block of a list.
# A block with blocks may name no page; a block with neither page nor blocks is a placeholder. A block may `shows` an equation (display TeX with `\term{key}{…}`): drawn
# across the top of its diagram in place of its label; its siblings may take a `term`'s colour, and their row
# captions may colour its terms with `\term`.
DECK_FILE = "deck.toml"
DECK_ROOT_KEYS = ("label", "page", "diagram", "diagram_first", "blocks")
DECK_BLOCK_KEYS = ("label", "page", "carries", "row", "group", "shows", "term", "diagram", "blocks", "returns")
DECK_LABEL_MAX_WORDS = 3


def check_deck(deck: dict, where: str, pages_by_id: dict, errors: Errors) -> dict:
    """The deck as graph.json carries it: {id, label, page, diagram, diagram_first, blocks: [{id, label, page, carries, row, group, shows,
    term, diagram, returns, blocks}]}.

    A block's `id` names it in the viewer's address: its page, or for a block with no page the slug of its label,
    which may be no page's id. A page named twice fails, since the talk's path would pass it twice. A page that is
    missing, or that has no slides yet, is a note: present mode shows its reference part (or says the page is
    missing) in its place.
    """
    seen = {}

    def claim(block_id: str, at: str, what: str):
        if block_id in seen:
            errors.add(where, f"{at}: {what} {block_id!r} is in the deck already ({seen[block_id]}); the talk passes each block once")
        seen.setdefault(block_id, at)

    def named_page(entry: dict, at: str) -> str:
        page_id = entry.get("page")
        if not isinstance(page_id, str) or not page_id:
            errors.add(where, f"{at}: needs page = \"<page id>\"" + ("" if at.startswith("the deck") else ", or blocks of its own"))
            return ""
        claim(page_id, at, "page")
        if page_id not in pages_by_id:
            errors.notes.append(f"{where}: {at}: page {page_id!r} is not a page; present mode shows it as missing")
        return page_id

    def blocks_of(entry: dict, at: str) -> list[dict]:
        listed_blocks = entry.get("blocks", [])
        if not isinstance(listed_blocks, list) or not all(isinstance(block, dict) for block in listed_blocks):
            errors.add(where, f"{at}: blocks must be a list of tables, [[blocks]]")
            return []
        kept = []
        for index, block in enumerate(listed_blocks):
            label = block.get("label")
            block_at = f"block {label!r}" if isinstance(label, str) and label.strip() else f"block {index + 1} under {at}"
            for key in block:
                if key not in DECK_BLOCK_KEYS:
                    errors.add(where, f"{block_at}: unknown key {key!r} (allowed: {listed(DECK_BLOCK_KEYS)})")
            if not isinstance(label, str) or not label.strip():
                errors.add(where, f"{block_at}: needs label = \"<two or three words>\"")
                label = ""
            elif len(label.split()) > DECK_LABEL_MAX_WORDS or "\n" in label:
                errors.add(where, f"{block_at}: a label is at most {DECK_LABEL_MAX_WORDS} words on one line, never a sentence")
            # No page: with blocks, only their diagram (or a box walked straight into them); without, a placeholder,
            # drawn but neither walked nor clicked. Either is named by its label's slug.
            pageless = "page" not in block
            if pageless:
                page_id, block_id = None, slug(label)
                if block_id in pages_by_id:
                    errors.add(where, f"{block_at}: a block with no page is named by its label's slug, {block_id!r}, "
                                      "which is a page's id; relabel it, or give it that page")
                elif block_id:
                    claim(block_id, block_at, "the label")
            else:
                page_id = block_id = named_page(block, block_at)
            page = pages_by_id.get(page_id)
            if page is not None and not page["slides"]:
                shown_instead = "only its diagram" if block.get("blocks") and block.get("diagram") else "its reference part"
                errors.notes.append(f"{where}: {block_at}: page {page_id!r} has no slides yet; present mode shows {shown_instead}")
            texts = {}
            for key in ("carries", "row", "group", "shows"):
                if key in block and (not isinstance(block[key], str) or not block[key].strip() or "\n" in block[key]):
                    errors.add(where, f"{block_at}: {key} is one line of text")
                elif key in block:
                    texts[key] = block[key].strip()
            if "carries" in texts and "$" in texts["carries"]:
                errors.add(where, f"{block_at}: carries is TeX already; write it without $: carries = '\\sigma(x,y)'")
            if "row" in texts:
                Notation.plain(TERM_HEAD.sub("{", texts["row"]), where, f"{block_at}: row", errors)
            if "shows" in texts:
                if "$" in texts["shows"]:
                    errors.add(where, f"{block_at}: shows is TeX already; write it without $$")
                TermCards.term_keys(texts["shows"], f"{where}: {block_at}: shows", errors)
                if "row" in texts:
                    errors.add(where, f"{block_at}: a block that shows an equation spans its diagram; drop its row")
                if "group" in texts:
                    errors.add(where, f"{block_at}: a block that shows an equation spans its diagram; drop its group")
            term = block.get("term")
            if "term" in block and (not isinstance(term, str) or not TERM_KEY.fullmatch(term)):
                errors.add(where, f"{block_at}: term = {term!r} is not a key (a word)")
                term = None
            returns = block.get("returns", False)
            if not isinstance(returns, bool):
                errors.add(where, f"{block_at}: returns = {returns!r} must be true or false")
                returns = False
            if returns and "group" in texts:
                errors.add(where, f"{block_at}: a returning block is drawn under its list, alone; drop its group")
            if returns and (index != len(listed_blocks) - 1 or index < 2):
                errors.add(where, f"{block_at}: returns = true only on the last block of a list of three or more: "
                                  "it closes the loop from the last block before it back to the first")
            children = blocks_of(block, block_at) if "blocks" in block else []
            diagram = block.get("diagram")
            if "diagram" in block and (not isinstance(diagram, str) or not diagram.strip()):
                errors.add(where, f"{block_at}: diagram names the diagram of the block's blocks, one line of text")
                diagram = None
            if "diagram" in block and not children:
                errors.add(where, f"{block_at}: diagram names the diagram of the block's blocks, and it has none")
            if "blocks" in block and not children and isinstance(block["blocks"], list):
                errors.add(where, f"{block_at}: blocks is empty")
            kept.append({"id": block_id, "label": label.strip(), "page": page_id,
                         "carries": texts.get("carries"), "row": texts.get("row"), "group": texts.get("group"), "shows": texts.get("shows"), "term": term,
                         "diagram": diagram.strip() if children and isinstance(diagram, str) else None,
                         "returns": returns, "blocks": children})
        if any(block["row"] for block in kept) and any(block["returns"] for block in kept):
            errors.add(where, f"{at}: a list with rows has no returning block; drop one or the other")
        # A group is one frame: its blocks follow one another in the list, all in one row.
        closed_groups = set()
        for previous, block in zip([None] + kept, kept):
            name = block["group"]
            if previous and previous["group"] and previous["group"] != name:
                closed_groups.add(previous["group"])
            if not name:
                continue
            if name in closed_groups:
                errors.add(where, f"block {block['label']!r}: group {name!r} is drawn as one frame, so its blocks follow one "
                                  "another; another block stands between this one and the group's others")
                closed_groups.discard(name)
            elif previous and previous["group"] == name and previous["row"] != block["row"]:
                errors.add(where, f"block {block['label']!r}: group {name!r} spans two rows; a frame holds blocks of one row")
        showing = [block for block in kept if block["shows"]]
        if len(showing) > 1:
            errors.add(where, f"{at}: one block of a list may show an equation; {listed(block['label'] for block in showing)} do")
        shown_keys = set(TermCards.term_keys(showing[0]["shows"], where, Errors())) if showing else set()
        for block in kept:
            used = ([block["term"]] if block["term"] else []) + [head.group(1) for head in TERM_HEAD.finditer(block["row"] or "")]
            for key in used:
                if key not in shown_keys:
                    errors.add(where, f"block {block['label']!r}: term {key!r} is no \\term of an equation a block of its list shows"
                                      + (f" ({listed(sorted(shown_keys))})" if shown_keys else ""))
        return kept

    for key in deck:
        if key not in DECK_ROOT_KEYS:
            errors.add(where, f"unknown key {key!r}; the deck's top holds {listed(DECK_ROOT_KEYS)}")
    root_page = named_page(deck, "the deck's page")
    root_label = deck.get("label")
    if "label" in deck and (not isinstance(root_label, str) or not root_label.strip()
                            or len(root_label.split()) > DECK_LABEL_MAX_WORDS or "\n" in root_label):
        errors.add(where, f"the deck's label = {root_label!r}: at most {DECK_LABEL_MAX_WORDS} words on one line, never a sentence")
        root_label = None
    if not isinstance(deck.get("diagram"), str) or not deck["diagram"].strip():
        errors.add(where, "needs diagram = \"<the name of the top diagram>\"")
    # The talk opens on the top page's slides, which lead up to the top diagram; diagram_first opens it on the diagram.
    diagram_first = deck.get("diagram_first", False)
    if not isinstance(diagram_first, bool):
        errors.add(where, f"diagram_first = {diagram_first!r} must be true or false")
        diagram_first = False
    blocks = blocks_of(deck, "the deck") if deck.get("blocks") else []
    if not blocks:
        errors.add(where, "needs [[blocks]]: the blocks of the top diagram")
    return {"id": root_page, "label": root_label.strip() if isinstance(root_label, str) else None, "page": root_page,
            "diagram": str(deck.get("diagram", "")).strip(), "diagram_first": diagram_first, "blocks": blocks}


# ==== build ====


class Graph(dict):
    """graph.json as a dict, plus `figure_sources` and `demo_sources` (a site path -> its file), not part of the JSON."""

    figure_sources: dict
    demo_sources: dict


def build(data_root: Path, tokens_css: Path = TOKENS_CSS) -> tuple[Graph, Errors]:
    """The graph from one data/ tree, and every error found in it (any error: write nothing)."""
    errors = Errors()
    base = data_root.parent
    schema_path = data_root / "schema.toml"
    schema = {}
    if not schema_path.exists():
        errors.add(schema_path.relative_to(base), "file is missing")
    else:
        try:
            schema = tomllib.loads(schema_path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            errors.add(schema_path.relative_to(base), f"not valid TOML: {exc}")
    kinds, sources = check_schema(schema, schema_path.relative_to(base).as_posix(), css_tokens(tokens_css), errors)

    refs_path = data_root / "refs.bib"
    refs, ref_problems = Refs.load(refs_path) if refs_path.exists() else ([], [])
    if not refs_path.exists():
        errors.add(refs_path.relative_to(base), "file is missing")
    for problem in ref_problems:
        (errors if problem.level == "error" else errors.notes).append(problem.text(refs_path.relative_to(base).as_posix()))
    ref_ids = {ref["id"] for ref in refs}

    page_paths = sorted((data_root / PAGES_DIR).rglob("*.md"))
    # A linked page whose file is not on this disk (its repository not checked out beside this one) is left out
    # with a note, and so is every link to it: a fresh clone still builds.
    absent_ids = set()
    for path in page_paths:
        if path.is_symlink() and not path.exists():
            absent_ids.add(path.stem)
            errors.notes.append(f"{path.relative_to(base).as_posix()}: links to {path.readlink()}, which is not on this disk; "
                                "the page is left out")
    raw_pages = [raw for path in page_paths if path.stem not in absent_ids and (raw := load_page(path, data_root, errors))]
    first_path, spelled = {}, {}
    for raw in raw_pages:
        if raw["id"] in first_path:
            errors.add(raw["source"], f"id {raw['id']!r} is taken by {first_path[raw['id']]}; ids are unique across kinds")
            continue
        first_path[raw["id"]] = raw["source"]
        other = spelled.setdefault(raw["id"].replace("_", "-"), raw["id"])
        if other != raw["id"]:
            errors.add(raw["source"], f"id {raw['id']!r} differs from {other!r} ({first_path[other]}) only in _ and -; rename one")
    pages = [compile_page(raw, kinds, sources, errors) for raw in raw_pages]
    kind_rank = {kind_id: index for index, kind_id in enumerate(kinds)}

    def pin_rank(page):
        pinned = kinds.get(page["kind"], {}).get("pinned", [])
        return pinned.index(page["id"]) if page["id"] in pinned else len(pinned)

    # A kind's pinned pages first, in the order listed; then the rest by title.
    pages.sort(key=lambda page: (kind_rank.get(page["kind"], len(kind_rank)), pin_rank(page), page["title"].casefold(), page["id"]))
    pages_by_id = {}
    for page in pages:
        pages_by_id.setdefault(page["id"], page)

    for kind in kinds.values():
        for page_id in kind["pinned"]:
            page = pages_by_id.get(page_id)
            if page_id in absent_ids:
                errors.notes.append(f"{schema_path.relative_to(base).as_posix()}: kind {kind['id']!r} pins {page_id!r}, which is not on this disk")
            elif page is None or page["kind"] != kind["id"]:
                errors.add(schema_path.relative_to(base).as_posix(), f"kind {kind['id']!r} pins {page_id!r}, which is not a page of that kind")
    landing = schema.get("meta", {}).get("landing", "")
    if not isinstance(landing, str):
        errors.add(schema_path.relative_to(base).as_posix(), f"[meta] landing = {landing!r} must be a page id in quotes")
        landing = ""
    if landing in absent_ids:
        errors.notes.append(f"{schema_path.relative_to(base).as_posix()}: [meta] landing {landing!r} is not on this disk; the index shows instead")
        landing = ""
    elif landing and landing not in pages_by_id:
        errors.add(schema_path.relative_to(base).as_posix(), f"[meta] landing = {landing!r} is not a page id")
    deck_path = data_root / DECK_FILE
    deck = None
    if deck_path.exists():
        deck_where = deck_path.relative_to(base).as_posix()
        try:
            deck = check_deck(tomllib.loads(deck_path.read_text(encoding="utf-8")), deck_where, pages_by_id, errors)
        except tomllib.TOMLDecodeError as exc:
            errors.add(deck_where, f"not valid TOML: {exc}")
    linked_dirs = {raw["id"]: raw["linked_dir"] for raw in raw_pages}
    mentions, figure_sources, demo_sources = [], {}, {}
    for page in pages:
        for target_id in page_mentions(page, pages_by_id, absent_ids, ref_ids, errors):
            mentions.append({"source": page["id"], "target": target_id})
        for site_path, figure_path in page_figures(page, data_root, linked_dirs.get(page["id"]), errors):
            if figure_sources.setdefault(site_path, figure_path) != figure_path:
                errors.add(page["source"], f"figure {figure_path} would be copied to {site_path}, which holds {figure_sources[site_path]}; rename one")
        for site_path, demo_path in page_demos(page, data_root, linked_dirs.get(page["id"]), errors):
            if demo_sources.setdefault(site_path, demo_path) != demo_path:
                errors.add(page["source"], f"demo {demo_path} would be copied to {site_path}, which holds {demo_sources[site_path]}; rename one")

    for page in pages:
        del page["body"]
    cited = {ref_id for page in pages for ref_id in page["refs"]}
    for ref in refs:
        ref["cited_by"] = [page["id"] for page in pages if ref["id"] in page["refs"]]
        del ref["_line"]

    graph = Graph({
        "meta": {
            "title": schema.get("meta", {}).get("title", ""),
            "landing": landing,
            "built": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
            "counts": {"pages": len(pages), "mentions": len(mentions), "refs": len(refs)},
            "uncited_refs": sorted(ref_ids - cited),
            # Where the page files are, for the viewer's `cc`: the pages directory from the repo root, and the
            # repo root on this machine (Write.bundle drops it: the bundle is sent to others).
            "pages_dir": (data_root / PAGES_DIR).relative_to(base).as_posix(),
            "repo_root": base.resolve().as_posix(),
        },
        "kinds": list(kinds.values()),
        "number_sources": {key: schema.get("numbers", {}).get(key, "") for key in ("label", "question")}
                          | {"values": list(sources.values())},
        "pages": pages,
        # The talk's map (data/deck.toml), or None: without one there is no present mode.
        "deck": deck,
        "mentions": mentions,
        "refs": refs,
    })
    graph.figure_sources = figure_sources
    graph.demo_sources = demo_sources
    return graph, errors


# ==== write ====


class Write:
    # The page's data script (viewer/index.html), which the bundle writes from graph.json with its figures inlined.
    GRAPH_SCRIPT = "data/graph.js"
    STYLE_ASSET_MEDIA_TYPES = {".woff2": "font/woff2"}
    STYLE_ASSET_URL = re.compile(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)")

    @staticmethod
    def data_uri(path: Path, media_types: dict[str, str]) -> str:
        media_type = media_types.get(path.suffix.lower())
        if media_type is None:
            raise ValueError(f"{path}: the bundle inlines only {', '.join(media_types)} files here")
        return f"data:{media_type};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"

    @staticmethod
    def site(graph: Graph, site_root: Path):
        """The viewer, then graph.json, graph.js, the figures and the demos (every folder is rewritten, so a dropped file goes)."""
        site_root.mkdir(parents=True, exist_ok=True)
        for part in VIEWER_PARTS:
            target = site_root / part
            if (VIEWER / part).is_dir():
                shutil.rmtree(target, ignore_errors=True)
                shutil.copytree(VIEWER / part, target)
            else:
                shutil.copyfile(VIEWER / part, target)
        out = site_root / "data"
        out.mkdir(parents=True, exist_ok=True)
        text = json.dumps(graph, ensure_ascii=False, indent=1)
        (out / "graph.json").write_text(text + "\n", encoding="utf-8")
        (out / "graph.js").write_text(f"window.GRAPH = {text};\n", encoding="utf-8")
        for folder, sources in ((SITE_FIGURES_DIR, graph.figure_sources), (SITE_DEMOS_DIR, graph.demo_sources)):
            shutil.rmtree(site_root / folder, ignore_errors=True)
            (site_root / folder).mkdir(parents=True, exist_ok=True)
            for site_path, source_path in sources.items():
                shutil.copyfile(source_path, site_root / site_path)

    @staticmethod
    def inlined_graph(site_root: Path) -> str:
        """site/data/graph.json as a script, each figure and demo file a data URI instead of a path, without the local repo root."""
        graph = json.loads((site_root / "data" / "graph.json").read_text(encoding="utf-8"))
        del graph["meta"]["repo_root"]  # a path on this machine, not for the people the bundle goes to
        for page in graph["pages"]:
            for figure in page["figures"].values():
                for theme in FIGURE_THEMES:
                    figure[theme] = Write.data_uri(site_root / figure[theme], FIGURE_MEDIA_TYPES)
            for demo in page["demos"].values():
                demo["src"] = Write.data_uri(site_root / demo["src"], DEMO_MEDIA_TYPES)
        return f"window.GRAPH = {json.dumps(graph, ensure_ascii=False)};"

    @staticmethod
    def inlined_stylesheet(stylesheet: Path) -> str:
        def asset(match):
            target = match.group(2)
            if target.startswith(("data:", "http:", "https:", "//", "#")):
                return match.group(0)
            return f'url("{Write.data_uri(stylesheet.parent / target, Write.STYLE_ASSET_MEDIA_TYPES)}")'

        return Write.STYLE_ASSET_URL.sub(asset, stylesheet.read_text(encoding="utf-8"))

    @staticmethod
    def bundle(site_root: Path, dist_root: Path) -> Path:
        """index.html with every local script and stylesheet inlined (data, figures, demos and fonts included)."""
        html = (site_root / "index.html").read_text(encoding="utf-8")

        def script(match):
            src = match.group(1)
            source = Write.inlined_graph(site_root) if src == Write.GRAPH_SCRIPT else (site_root / src).read_text(encoding="utf-8")
            return "<script>\n" + source.replace("</script", "<\\/script") + "\n</script>"

        def style(match):
            return f"<style>\n{Write.inlined_stylesheet(site_root / match.group(1))}\n</style>"

        html = re.sub(r'<script src="([^":]+)"></script>', script, html)
        html = re.sub(r'<link rel="stylesheet" href="([^":]+)">', style, html)
        dist_root.mkdir(exist_ok=True)
        path = dist_root / BUNDLE_NAME
        path.write_text(html, encoding="utf-8")
        return path


# ==== CLI ====


def add_content_root(parser: argparse.ArgumentParser) -> None:
    """The --content-root option every command shares: the repository whose data/ it reads."""
    parser.add_argument("--content-root", type=Path, default=Path.cwd(),
                        help=f"the content repository, the one holding {DATA_DIR}/ (default: the current directory)")


def content_root_of(args: argparse.Namespace) -> Path:
    """The --content-root given, resolved; one without data/ stops the command with a message saying so."""
    content_root = args.content_root.resolve()
    if not (content_root / DATA_DIR).is_dir():
        raise SystemExit(f"{content_root} holds no {DATA_DIR}/: run wikedeck in a content repository, or name one with --content-root")
    return content_root


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wikedeck build", description="Build the deck and its pages: data/ -> site/ (the viewer and site/data/graph.json).")
    parser.add_argument("--check", action="store_true", help="validate only, write nothing")
    parser.add_argument("--bundle", action="store_true", help=f"also write {DIST_DIR}/{BUNDLE_NAME}, one self-contained file")
    add_content_root(parser)
    args = parser.parse_args(argv)
    content_root = content_root_of(args)

    graph, errors = build(content_root / DATA_DIR)
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        print(f"{len(errors)} error(s); nothing written", file=sys.stderr)
        return 1
    summary = ", ".join(f"{count} {name}" for name, count in graph["meta"]["counts"].items())
    for note in errors.notes:
        print(f"note: {note}")
    if graph["meta"]["uncited_refs"]:
        print(f"note: cited by no page: {listed(graph['meta']['uncited_refs'])}")
    if args.check:
        print(f"ok: {summary}")
        return 0
    Write.site(graph, content_root / SITE_DIR)
    print(f"wrote {SITE_DIR}/ and {SITE_DIR}/data/graph.json: {summary}")
    if args.bundle:
        path = Write.bundle(content_root / SITE_DIR, content_root / DIST_DIR)
        print(f"wrote {path.relative_to(content_root)} ({path.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
