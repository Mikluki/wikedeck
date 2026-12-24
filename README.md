# wikedeck

Long, cross-linked pages for one person presenting to colleagues: wide tables, figures and
math, a jump to any heading in a few keystrokes, and a small pane showing which pages mention
which. A page may also be a short talk, and a deck map walks a talk across pages. The page is
the main thing; the mentions pane sits at the side.

wikedeck is the engine: the build, the viewer and the checks. The content lives in content
repositories of its own, each holding a `data/` tree; `wikedeck` runs in one of them.

## Layout

A content repository:

```
data/                     the content; the only thing an author edits
  schema.toml             [meta] title and landing page, the kinds (label, colour) and the number sources
  deck.toml               optional: a talk's map, a tree of blocks that present mode draws ("Slides")
  refs.bib                paper registry, BibTeX; the entry key is the id a page cites
  pages/<kind>/<id>.md    one page per file; the directory is its kind, the file name its id;
                          or a symlink to another repository's file (pages/research/, pages/repro/; "Linked pages")
  figures/                what pages show: x.svg | x.png | x.jpg | x.jpeg | x.webp, or an x-light / x-dark pair
  demos/                  interactive demos pages embed: x.html, one self-contained file each
justfile                  one recipe per wikedeck command
CLAUDE.md                 its content rules; imports wikedeck's
site/                     written by `wikedeck build`, never committed: the viewer, and data/
                          (graph.json, graph.js, figures/, demos/)
dist/                     deck.html, one self-contained file (`wikedeck bundle`), never committed
```

wikedeck:

```
src/wikedeck/
  cli.py                  the `wikedeck` command: build, check, bundle, serve, refs, slides-fit
  build.py                data/ -> site/; any error and nothing is written
  bib.py                  the refs.bib reader (build.py and check_refs.py share it)
  serve.py                loopback server that rebuilds on every page load
  check_refs.py           deeper checks of refs.bib, optionally against Crossref and arXiv
  slides_fit.py           does every slide fit the canvas (headless Chromium, on the content)
  browser_case.py         what slides_fit and the browser tests share
  viewer/                 index.html, app/, style/, vendor/; reads only data/graph.js (or graph.json)
tests/                    unit tests of the build, browser tests of the viewer, on site_fixture.py
```

`site/index.html` opens straight from disk after a build (it loads `data/graph.js`), on the
`[meta] landing` page if the schema names one, else on the index.
Python 3.11+, standard library only; no npm, no bundler. The viewer's vendored code, marked and
KaTeX (`viewer/vendor/`, each with its licence), loads from disk. Playwright, for slides-fit
and the browser tests only, comes with the `browser` extra.

## Commands

`just install` in wikedeck puts the `wikedeck` command on PATH, editable: it runs this checkout
as it is on disk, so an engine edit reaches every content repository at once. In a content
repository, `just --list` lists the recipes; `wikedeck` with no command lists the commands,
and `--content-root PATH` runs one on a repository other than the current directory. In
wikedeck, `just test` and `just test-all` run the engine's tests.

## Writing a page

Create `data/pages/<kind>/<id>.md`. The directory is the kind (one of `schema.toml`'s kinds);
the file name is the id: lower case, digits, `-` and `_` (`berkeley-pass`, `re_hwgraph`),
unique across all kinds; two ids that differ only in `-` and `_` fail the build.

```
+++
title = "The Berkeley chip (PASS)"
tagline = "Two papers: the chip itself and four chips joined into one machine."
as_of = 2026-12-01
refs = ["2024patel_pass-an-asynchronous-probabilistic-processor-for-next-generation-intelligence"]
numbers = [
  { value = "12.6", unit = "mW", label = "one chip at 0.6 V", source = "paper", ref = "2024patel_pass-..." },
  { value = "0.33", unit = "pJ", label = "per neuron update", source = "modeled" },
]
+++

## The single chip

Prose, lists, tables, figures, math. Link [[other-page]], a heading [[other-page#its-heading]],
this page's heading [[#the-single-chip]], with your own text [[other-page|shown text]].
Cite a paper [@2024patel_pass-...].
```

### Front matter

TOML between two `+++` lines at the very top. These keys and no others:

| key | required | value |
|---|---|---|
| `title` | yes | one line of text; inline `$…$` math allowed |
| `tagline` | yes | one line of text, shown under the title and in the index; may hold `[[links]]` and inline math |
| `as_of` | no | a TOML date, unquoted: `as_of = 2026-12-01`; shown as "as of 2026-12-01". A page of our own position carries it |
| `refs` | no | list of `refs.bib` keys, listed under References even when the text does not cite them |
| `numbers` | no | list of inline tables, shown as tiles under the title (below) |

Any other key, a missing `title` or `tagline`, or a quoted `as_of` fails the build.

A number is `{ value, unit, label, source, ref, page }`:

- `value` (required): the figure as text, `"12.6"`; `unit` and `label` are text. All three take inline `$…$`.
- `source` (required): one of `schema.toml`'s `[numbers]` sources, shown as the tile's badge,
  its blurb on hover.
- `ref`: a `refs.bib` key; the ref joins the page's References. Required when the source declares
  `requires = "ref"` (here `paper` and `claimed`).
- `page`: a page id, shown as a link on the tile. Required when the source declares
  `requires = "page"` (here `projected`, the page holding its model); allowed on any.

### Body

Markdown (GitHub-flavoured: tables, lists, code fences, emphasis) after the front matter.

- **Headings.** Write them with `#`, from `##` to `######`. The title is the page's only level 1,
  so a `# ` in the body fails the build. Underlined (setext) headings fail too: a line of `=` or
  `-` right under text. A line of `---` is a slide marker, never a horizontal rule ("Slides").
  A heading holds no `[[link]]`
  and no `[@cite]`.
- **Anchors.** Every heading gets an anchor, its slug: the heading's source text with accents
  folded (é to e), any other non-ASCII character dropped, lower-cased, every run of characters
  other than `a-z` and `0-9` replaced by one `-`, no `-` at either end.
  `## What the paper claims, and how far it carries` is `what-the-paper-claims-and-how-far-it-carries`;
  `### Énergie: 0.33 pJ (µW$^2$)` is `energie-0-33-pj-w-2`. Two headings with the same slug on one
  page fail the build, so every anchor is unambiguous. Renaming a heading changes its slug,
  and the build then names every link to the old one.
- **Links.** `[[id]]` links a page and reads as its title. `[[id#slug]]` links a heading of that
  page and reads "Title › Heading". `[[#slug]]` links a heading of this page and reads as the
  heading. Any of them takes shown text after a bar: `[[id|text]]`, `[[id#slug|text]]`. Inside
  a table cell write the bar as `\|`: `[[id\|text]]`. An unknown id or slug fails the build, and
  so does anything else between `[[` and `]]`. Links inside code spans and code fences are
  ignored (they stay text).
- **Mentions.** A `[[link]]` is markup; the relation between pages it makes is a *mention*: page A
  mentions page B when A's prose or tagline links B (a heading link included). **Mentioned by**
  is derived from them: every page that mentions this one, listed at the end of this page (a
  fold, closed by default) and in the mentions pane. Nobody writes it.
- **Citations.** `[@key]` cites a `refs.bib` key; it shows as the paper's short label ("Patel
  2024"), adds the paper to References, and a click scrolls there. An unknown key fails the build.
- **Figures.** `![what it shows](figures/x.jpeg)`, alt text required, the file directly in
  `data/figures/` (a linked page's figures: "Linked pages"). `figures/x.svg` names either `x.svg` (both themes) or the pair `x-light.svg` and
  `x-dark.svg` (one per theme; never both forms, never half a pair). Types: `.svg`, `.png`, `.jpg`,
  `.jpeg`, `.webp`. Raster figures (papers' figures) sit on a light plate in dark mode. An
  italic paragraph right under a figure reads as its caption. A figure is never larger than
  the window. Missing files fail the build.
- **Demos.** An interactive demo is embedded the way a figure is: `![what it shows](demos/x.html)`,
  the file directly in `data/demos/` (on a linked page, `x.html` beside the linked file). The
  viewer runs it in a sandboxed iframe. The file is self-contained (no `src`, `href` or `url()`
  naming another file) and declares its height in its `<head>`:
  `<meta name="demo-height" content="320">` (CSS px).
- **Tables.** The page reads in one column centred in the window. A table (or a figure)
  narrower than the column starts at its left edge; a wider one grows out evenly on both sides,
  up to the page's full width; wider still, a table scrolls sideways in its own box. Give each
  table a heading above it, so quick-open reaches it, and state the units (in the header or the
  heading).
- **Math.** LaTeX in every field: `$…$` (inline) and, in the body, `$$…$$` (display); `\$` is
  a dollar sign. KaTeX sets it, by LaTeX's rules strictly: a formula KaTeX rejects, or reads
  only by bending them (`\text{µm}`: write `\mu\text{m}`), shows in red as its source, and
  `just slides-fit` names its file and line. Text stays text: dashes, ×, ~, µ and accented names are fine as they are. An
  exponent, a subscript, ≥ or a variable is math: `$n$` cities, `$n^2$` spins, `$J_{ij}$`,
  `µm$^2$`. A product of numbers is text with ×, `16 × 16`; `$\times$` only inside a formula.
  A `$` that opens no formula, a `^` or a subscript `_` (`J_ij`) outside math, a Unicode
  superscript or subscript (`n²`, `J₁₂`) outside math, or an `x` between numbers (`2 x 2`)
  outside math and code fails the build; put a `snake_case` name in a code span.
- **Notes.** An aside the reader can fold: a blockquote whose first line opens with `[!NOTE]`
  and holds its one-line summary (required), always visible; the `>` lines under it are the
  body, which may hold prose, a figure, a table or display math.
  ```
  > [!NOTE] Measured on one board only.
  > The second board ran without its heatsink.
  ```
  Short notes show open, longer ones fold behind their summary. A plain `>` stays a quotation.

### Linked pages

A research or repro page lives in the repository whose code it describes, beside that code;
the wiki holds a relative symlink to it, named for the page id (its directory's name):

```
data/pages/research/re_hwgraph.md -> ../../../../primitive-space/sim/re_hwgraph/README.md
data/pages/repro/repro_zhu2026.md -> ../../../../ising-anneal/main/src/instance/mimo/README.md
```

The linked file is a page like any other: front matter, the rules above, edited where it lives.
Its figures are files beside it, written `![what it shows](x.svg)`; the build copies each to
`site/data/figures/<id>-x.svg`, so a figure the page shows is committed beside it. The
symlinks assume the repositories sit side by side, and an ising-anneal one points into its
`main` worktree. When
the linked file is not on this disk, the build leaves the page out with a note, and a link to it
is a note too and shows as plain text.

## Slides

A page may also be a short talk. A line of exactly `---` separates two slides; a line of exactly
`--- reference` ends the slides and starts the reference part. A page with neither marker is all
reference and has no slides, as every page here is now. A line that looks like a marker without
being one (`----`, `--- References`), an empty slide, or a slide after `--- reference` fails the
build. Reading mode shows the slides, then the reference part; `p` (or Present) shows the page's
slides one per screen on a 16:9 canvas. `just slides-fit` names every slide that does not fit it.

`data/deck.toml`, optional, maps a talk as a tree of blocks (`label`, `page`, `blocks`); present
mode draws each list of blocks as a diagram and walks the tree: the top page's slides, then the top
diagram, then each block; `diagram_first = true` at the top opens the talk on the diagram instead.
A block with neither page nor blocks is a placeholder, drawn dashed and not walked. Two pieces of maths serve slides:
`\term{key}{TeX}` colours a term of a display equation, with a legend under it whose items open
with `{key}` (a term card), and `\unknown{TeX}` draws the quantity a slide solves for in red. The
build checks both; its error messages say what each needs.

## Kinds and number sources

`data/schema.toml` declares `[meta] title` (the index's heading, and the top line's there) and
optional `landing` (the page the bare address opens), each `[[kind]]` (`id`, `label`,
`colour`, optional `blurb` and `pinned`: page ids listed first in the kind, set apart by a rule) and the `[numbers]` sources (`id`, `label`, `blurb`, optional `requires`: `"ref"` or `"page"`, the
key every number of that source carries). A kind only
groups the index and colours the mentions pane and links; its `colour` names a token in
wikedeck's `viewer/style/tokens.css`, which the build checks. Adding a kind
is a `[[kind]]` and a directory; the viewer needs no change.

## Adding a paper

Paste the BibTeX entry at the end of `data/refs.bib`, keep or change its key (the paper corpus's
`paper_id` by convention), and cite that key. The build refuses entries it cannot read
(unbalanced braces, `@string` macros, missing title, author or year, a malformed DOI, LaTeX it
cannot decode, the same paper twice). `just refs --online` asks Crossref and arXiv
whether the entry is right and suggests a DOI; it sends only DOIs, arXiv ids and titles. The
viewer links the DOI, then the arXiv id, then `url`.

## The viewer

`?` lists the keys. The URL names the page and heading (`#p=berkeley-pass&h=the-single-chip`);
text size, theme and the mentions pane's state are kept in localStorage, not in the link.

## The code

Plain scripts under `viewer/app/`, loaded in order by `index.html`, each using only those before
it, all under `window.VIEWER`. `model.js` repeats build.py's slug rule in JS; a browser test
checks the two match. `build.py` defines graph.json, the viewer's only input.
