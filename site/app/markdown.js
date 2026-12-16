// ABOUTME: A page's Markdown to HTML through marked: `[[id]]`, `[[id#slug]]`, `[[#slug]]` and `|text` become page links, `[@key]` a citation, `$…$` and `$$…$$` typeset by KaTeX (a formula opening with a script glued to the word before it, and punctuation to the formula before it), a figure the file for the reader's theme, a demo (an image whose file is .html) a sandboxed iframe told the theme, a table a box that scrolls sideways, a heading an anchor, a `> [!NOTE] summary` blockquote a details fold (open when short), a display equation with `\term{key}{…}` and a `{key}` legend under it a term card, each term and its legend row in one colour (a legend row may be plain, `$TeX$ meaning`, in ink; plain rows alone under an equation make a card too), and `\unknown{…}` anywhere in math the quantity a slide solves for, in the one red.
// ABOUTME: Entry points: VIEWER.markdown.render(text, page) for a page body, .inline(text, page) for a one-line field with links, .mathHtml(text) for a plain field (escaped text, its `$…$` as math).
(function () {
  'use strict';
  const VIEWER = window.VIEWER;
  const model = VIEWER.model;
  const frame = VIEWER.frame;
  const markdown = (VIEWER.markdown = {});

  const escapeHtml = (text) => String(text).replace(/[&<>"']/g, (character) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[character]));
  markdown.escapeHtml = escapeHtml;

  // ==== math ====

  const INLINE_MATH = new RegExp('^(?:' + model.INLINE_MATH.source + ')');
  const DISPLAY_MATH = /^\$\$([\s\S]+?)\$\$/;
  const DISPLAY_MATH_BLOCK = /^\$\$([\s\S]+?)\$\$[^\S\n]*(?:\n+|$)/;
  const UNESCAPED_DOLLAR = /(?<!\\)\$/;

  // An inline formula that opens with a script (`K$^{-1}$`, `m$^2$`) is the exponent or index of the word right before
  // it; the browser may break a line between text and a formula, so glueScripts wraps the two in one unbreakable span.
  // A scan, not a regular expression: the bundle's figures are data URIs, runs of a million characters that a
  // pattern looking back over the word would retry from every position.
  const SCRIPT_FIRST = /^\s*[\^_]/;
  const SCRIPT_MATH = '<span class="katex" data-script-of-word=""';
  // KaTeX's markup nests spans; renderMath ends each formula with this mark, so a scan finds where it closes.
  const MATH_END = '<!--/math-->';
  const WORD_CHARACTER = /[^\s<>;"=]/;
  const WORD_MAX = 40;
  function glueScripts(html) {
    if (!html.includes(SCRIPT_MATH)) return html;
    let glued = '';
    let done = 0;
    for (let mathStart = html.indexOf(SCRIPT_MATH); mathStart >= 0; mathStart = html.indexOf(SCRIPT_MATH, mathStart + 1)) {
      let wordStart = mathStart;
      while (wordStart > done && mathStart - wordStart < WORD_MAX && WORD_CHARACTER.test(html[wordStart - 1])) wordStart--;
      const mathEnd = html.indexOf(MATH_END, mathStart) + MATH_END.length;
      if (wordStart === mathStart || mathEnd < mathStart + MATH_END.length) continue;
      glued += html.slice(done, wordStart) + '<span class="script-of-word">' + html.slice(wordStart, mathEnd) + '</span>';
      done = mathEnd;
    }
    return glued + html.slice(done);
  }

  // The browser may also break a line between a formula and the comma, stop or bracket right after it, which then opens
  // the next line (a word joiner does not stop it); gluePunctuation wraps the formula, or its glued word, and the mark in
  // one unbreakable span. The pattern opens with a literal, so it stays linear on the bundle's data URIs.
  const PUNCTUATION_AFTER_MATH = /<!--\/math-->(<\/span>)?[,.;:!?)\]]/g;
  function gluePunctuation(html) {
    if (!html.includes(MATH_END)) return html;
    let glued = '';
    let done = 0;
    for (const found of html.matchAll(PUNCTUATION_AFTER_MATH)) {
      const end = found.index + found[0].length;
      const start = found[1] ? html.lastIndexOf('<span class="script-of-word">', found.index) : html.lastIndexOf('<span class="katex"', found.index);
      if (start < done) continue;
      glued += html.slice(done, start) + '<span class="math-with-punctuation">' + html.slice(start, end) + '</span>';
      done = end;
    }
    return glued + html.slice(done);
  }

  // ==== term cards ====

  // A term card (README, Writing slides): `\term{key}{TeX}` in a display equation, a legend of `{key}` rows under it,
  // among them plain rows, `$TeX$ meaning`, which take no colour.
  // Each key gets a colour of the palette, tokens.css --term-1 … --term-6: a key pinned in the legend (`{key@3}`) its
  // slot, the others the lowest free slots by order of first appearance in the equation, then the legend's order. A
  // term is drawn as KaTeX's `\htmlClass{term term-<n>}{TeX}`, which page.css colours from the token. KaTeX lets
  // through no other \htmlClass, nor any other command that needs trust (katexTrust), but the unknown's below.
  const TERM_COLOURS = 6;
  const TERM_HEAD = /\\term\{([A-Za-z][A-Za-z0-9_-]*)\}/g;
  const TERM_CLASS = /^term term-[1-6]$/;
  // The unknown (README, Term cards): `\unknown{TeX}`, the quantity a slide solves for, a macro for
  // `\htmlClass{unknown}{TeX}`, which page.css colours from tokens.css --unknown, the deck's one red. Its own class
  // inside a term's, it keeps its red there, while the rest of the term inherits the term's colour.
  const UNKNOWN_CLASS = 'unknown';
  const KATEX_MACROS = Object.freeze({ '\\unknown': '\\htmlClass{' + UNKNOWN_CLASS + '}{#1}' });
  const katexTrust = (context) => context.command === '\\htmlClass' && (TERM_CLASS.test(context.class) || context.class === UNKNOWN_CLASS);
  // LaTeX's own rules, strictly: anything KaTeX would read only by bending them is an error, but for the one HTML
  // extension a term and the unknown need, which katexTrust already narrows.
  const katexStrict = (errorCode) => (errorCode === 'htmlExtension' ? 'ignore' : 'error');
  // The colours of the last card rendered in this render() (one slide, or a reference part): key -> its number.
  let cardColours = null;

  // `tex` with each `\term{key}` of a known key as the class of its colour; an unknown key stays, so KaTeX reports it.
  const colourTerms = (tex, colours) => tex.replace(TERM_HEAD, (whole, key) => (colours && colours[key] ? '\\htmlClass{term term-' + colours[key] + '}' : whole));

  // The index just past the `}` closing the group whose `{` is at `start`, or -1.
  function braced(text, start) {
    let depth = 0;
    for (let index = start; index < text.length; index++) {
      if (text[index] === '{' && text[index - 1] !== '\\') depth += 1;
      else if (text[index] === '}' && text[index - 1] !== '\\') {
        depth -= 1;
        if (depth === 0) return index + 1;
      }
    }
    return -1;
  }

  // The TeX of the first `\term{key}{…}` in `tex`, without its braces, or null.
  function termTex(tex, key) {
    for (const found of tex.matchAll(TERM_HEAD)) {
      if (found[1] !== key) continue;
      const end = braced(tex, found.index + found[0].length);
      return end < 0 ? null : tex.slice(found.index + found[0].length + 1, end - 1);
    }
    return null;
  }

  // A legend item, `{key} meaning`, `{key: TeX} meaning`, either with `@<slot>` after the key, or a plain row,
  // `$TeX$ meaning` (its lines joined), as { key, slot, symbol, meaning }; slot null when unpinned, key null when plain.
  function legendRow(item) {
    const plain = PLAIN_ROW.exec(item);
    if (plain) return { key: null, slot: null, symbol: plain[1].slice(1, -1), meaning: item.slice(plain[1].length).trim() };
    const end = braced(item, 0);
    if (end < 0) return null;
    const head = item.slice(1, end - 1);
    const colon = head.indexOf(':');
    const [key, slot] = (colon < 0 ? head : head.slice(0, colon)).trim().split('@');
    return { key: key.trim(), slot: slot ? Number(slot) : null, symbol: colon < 0 ? null : head.slice(colon + 1).trim(), meaning: item.slice(end).trim() };
  }

  // Each key its palette slot: the pinned ones theirs, the rest the lowest free slots in the order given.
  function termSlots(keys, pinned) {
    const slots = Object.assign({}, pinned);
    const taken = new Set(Object.values(slots));
    for (const key of keys) {
      if (slots[key]) continue;
      let slot = 1;
      while (taken.has(slot) && slot < TERM_COLOURS) slot += 1;
      slots[key] = slot;
      taken.add(slot);
    }
    return slots;
  }
  const termKeys = (tex) => Array.from(tex.matchAll(TERM_HEAD), (found) => found[1]);

  // A display equation with `\term`s, outside any card (a deck block's `shows`): its MathML, and its keys' slots.
  markdown.termEquation = function (tex) {
    const colours = termSlots(termKeys(tex), {});
    return { html: renderMath({ raw: '$$' + tex + '$$', tex: colourTerms(tex, colours), displayMode: true }), colours: colours };
  };

  const CARD_EQUATION = /^ {0,3}\$\$([\s\S]+?)\$\$[^\S\n]*(?:\n|$)/;
  // A plain row: inline math, then its meaning after a space.
  const PLAIN_ROW = new RegExp('^(' + model.INLINE_MATH.source + ')(?=[ \\t]+\\S)');
  const LEGEND_ITEM = new RegExp('^ {0,3}[-*+][ \\t]+(\\{[^\\n]*|' + model.INLINE_MATH.source + '[ \\t]+\\S[^\\n]*)(?:\\n|$)');
  const LIST_ITEM_START = /^ {0,3}[-*+][ \t]+/;
  const LEGEND_CONTINUATION = /^[ \t]+(?![-*+][ \t])(\S[^\n]*)(?:\n|$)/;

  // The card: the equation, each term in its colour, over a two-column legend: the term's TeX (its own symbol,
  // if the row names one) in the same colour, and its meaning; a plain row's symbol in ink, in the author's order.
  function cardHtml(token) {
    const pinned = Object.fromEntries(token.rows.filter((row) => row.slot).map((row) => [row.key, row.slot]));
    const colours = termSlots(termKeys(token.tex).concat(token.rows.filter((row) => row.key).map((row) => row.key)), pinned);
    cardColours = colours;
    const equation = renderMath({ raw: '$$' + token.tex + '$$', tex: token.tex, displayMode: true });
    const legend = token.rows.map((row) => {
      if (!row.key) {
        const plainHtml = renderMath({ raw: '$' + row.symbol + '$', tex: row.symbol, displayMode: false });
        return '<dt class="term-card-plain">' + plainHtml + '</dt><dd>' + this.parser.parseInline(row.meaningTokens) + '</dd>';
      }
      const symbol = row.symbol || termTex(token.tex, row.key) || '';
      const symbolHtml = renderMath({ raw: '$' + symbol + '$', tex: '\\htmlClass{term term-' + colours[row.key] + '}{' + colourTerms(symbol, colours) + '}', displayMode: false });
      return '<dt data-term="' + escapeHtml(row.key) + '">' + symbolHtml + '</dt><dd>' + this.parser.parseInline(row.meaningTokens) + '</dd>';
    }).join('');
    return '<div class="term-card"><div class="term-card-equation">' + equation + '</div><dl class="term-card-legend">' + legend + '</dl></div>\n';
  }

  // A formula KaTeX cannot read, or reads only by bending LaTeX (strict), shows as its source, marked .math-error,
  // never dropped. A `\term` takes the colour its key has on the last card above it in this render (one slide, or a
  // reference part).
  function renderMath(token) {
    try {
      if (!window.katex) throw new Error('KaTeX is not loaded');
      const tex = colourTerms(token.tex, cardColours);
      const html = window.katex.renderToString(tex, { displayMode: token.displayMode, throwOnError: true, strict: katexStrict, trust: katexTrust, macros: Object.assign({}, KATEX_MACROS) }) + MATH_END;
      if (token.displayMode) return '<div class="math-display">' + html + '</div>';
      return SCRIPT_FIRST.test(tex) ? html.replace(/^<span class="katex"/, SCRIPT_MATH) : html;
    } catch (error) {
      return '<code class="math-error" title="' + escapeHtml(error.message) + '">' + escapeHtml(token.raw.trim()) + '</code>';
    }
  }

  // A plain field (a title, a tagline, a number) as HTML: escaped text, each inline `$…$` as math.
  markdown.mathHtml = function (fieldText) {
    const source = String(fieldText === null || fieldText === undefined ? '' : fieldText);
    const plainPart = (part) => escapeHtml(part.replace(/\\\$/g, '$'));
    let html = '';
    let last = 0;
    for (const formula of source.matchAll(model.INLINE_MATH)) {
      html += plainPart(source.slice(last, formula.index)) +
        renderMath({ raw: formula[0], tex: formula[0].slice(1, -1), displayMode: false });
      last = formula.index + formula[0].length;
    }
    return gluePunctuation(glueScripts(html + plainPart(source.slice(last))));
  };

  // ==== links and citations ====

  // The build's LINK (tools/build.py): page id, heading slug, shown text; a table cell's bar is `\|`.
  const PAGE_LINK = /^\[\[([a-z0-9][a-z0-9_-]*)?(?:#([a-z0-9][a-z0-9-]*))?(?:\\?\|([^\]\n]*))?\]\]/;
  const REF_CITE = /^\[@([A-Za-z0-9][A-Za-z0-9_.:-]*)\]/;

  // The page being rendered: `[[#slug]]` links within it, and its figures are looked up on it.
  let renderingPage = null;

  function linkHtml(token) {
    const pageId = token.pageId || (renderingPage && renderingPage.id);
    const target = model.page(pageId);
    const heading = model.heading(target, token.heading);
    let shown;
    if (token.shown) shown = markdown.mathHtml(token.shown.trim());
    else if (!target) shown = escapeHtml(token.raw);
    else if (heading && renderingPage && target.id === renderingPage.id) shown = markdown.mathHtml(heading.text);
    else if (heading) shown = markdown.mathHtml(target.title) + ' › ' + markdown.mathHtml(heading.text);
    else shown = markdown.mathHtml(target.title);
    if (!target) return '<span class="broken-link">' + shown + '</span>';
    return '<a class="page-link" href="' + escapeHtml(frame.href({ page: target.id, heading: token.heading })) +
      '" style="--kind: ' + model.kindColour(target.kind) + '" title="' + escapeHtml(model.plainText(target.tagline)) + '">' + shown + '</a>';
  }

  // ==== notes ====

  // A note opens by default when its body is at most this many non-blank source lines and holds
  // no figure, demo or table; otherwise it shows only its summary.
  const NOTE_OPEN_MAX_LINES = 3;
  const NOTE_START = /^ {0,3}> ?\[!NOTE\]/;
  const QUOTE_LINES = /^(?: {0,3}>[^\n]*(?:\n|$))+/;
  const QUOTE_MARK = /^ {0,3}> ?/;

  function noteHtml(token) {
    const summaryHtml = this.parser.parseInline(token.summaryTokens);
    const bodyHtml = this.parser.parse(token.bodyTokens);
    const opensByDefault = token.bodyLineCount <= NOTE_OPEN_MAX_LINES && !/<(?:img|iframe|table)\b/.test(bodyHtml);
    return '<details class="note"' + (opensByDefault ? ' open' : '') + '><summary>' + summaryHtml + '</summary>' +
      (bodyHtml ? '<div class="note-body">' + bodyHtml + '</div>' : '') + '</details>\n';
  }

  const extensions = [
    {
      // `> [!NOTE] summary` and the `>` lines right under it (its body).
      name: 'note',
      level: 'block',
      start: (source) => { const found = source.match(/^ {0,3}> ?\[!NOTE\]/m); return found ? found.index : undefined; },
      tokenizer(source) {
        if (!NOTE_START.test(source)) return;
        const raw = QUOTE_LINES.exec(source)[0];
        const lines = raw.replace(/\n$/, '').split('\n').map((line) => line.replace(QUOTE_MARK, ''));
        const summary = lines[0].replace(/^\[!NOTE\]/, '').trim();
        const bodyLines = lines.slice(1);
        return {
          type: 'note', raw: raw,
          summaryTokens: this.lexer.inline(summary),
          bodyTokens: this.lexer.blockTokens(bodyLines.join('\n'), []),
          bodyLineCount: bodyLines.filter((line) => line.trim()).length
        };
      },
      childTokens: ['summaryTokens', 'bodyTokens'],
      renderer: noteHtml
    },
    {
      name: 'mathBlock',
      level: 'block',
      start: (source) => { const found = source.match(/^\$\$/m); return found ? found.index : undefined; },
      tokenizer(source) {
        const found = DISPLAY_MATH_BLOCK.exec(source);
        if (found) return { type: 'mathBlock', raw: found[0], tex: found[1].trim(), displayMode: true };
      },
      renderer: renderMath
    },
    {
      // A term card: a display equation, then (at most one blank line between) a legend whose items open with
      // {key} or are plain rows, `$TeX$ meaning`, each item's indented lines its own. After mathBlock in this list: marked tries the extensions last
      // registered first, so a card is tried before mathBlock takes its equation alone.
      name: 'termCard',
      level: 'block',
      start: (source) => { const found = source.match(/^ {0,3}\$\$/m); return found ? found.index : undefined; },
      tokenizer(source) {
        const equation = CARD_EQUATION.exec(source);
        if (!equation) return;
        let consumed = equation[0].length;
        const blank = /^[^\S\n]*\n/.exec(source.slice(consumed));
        if (blank && LEGEND_ITEM.test(source.slice(consumed + blank[0].length))) consumed += blank[0].length;
        const rows = [];
        for (let item = LEGEND_ITEM.exec(source.slice(consumed)); item; item = LEGEND_ITEM.exec(source.slice(consumed))) {
          let text = item[1];
          consumed += item[0].length;
          for (let more = LEGEND_CONTINUATION.exec(source.slice(consumed)); more; more = LEGEND_CONTINUATION.exec(source.slice(consumed))) {
            text += ' ' + more[1];
            consumed += more[0].length;
          }
          const row = legendRow(text.trim());
          if (row) rows.push(row);
        }
        if (!rows.length) return;
        // plain rows alone under an equation with no \term make a card only when they are the whole list
        if (!termKeys(equation[1]).length && rows.every((row) => !row.key) && LIST_ITEM_START.test(source.slice(consumed))) return;
        rows.forEach((row) => (row.meaningTokens = this.lexer.inline(row.meaning)));
        return { type: 'termCard', raw: source.slice(0, consumed), tex: equation[1].trim(), rows: rows };
      },
      renderer: cardHtml
    },
    {
      name: 'mathInline',
      level: 'inline',
      start: (source) => { const found = UNESCAPED_DOLLAR.exec(source); return found ? found.index : undefined; },
      tokenizer(source) {
        const display = DISPLAY_MATH.exec(source);
        if (display) return { type: 'mathInline', raw: display[0], tex: display[1].trim(), displayMode: true };
        const inline = INLINE_MATH.exec(source);
        if (inline) return { type: 'mathInline', raw: inline[0], tex: inline[0].slice(1, -1), displayMode: false };
      },
      renderer: renderMath
    },
    {
      name: 'pageLink',
      level: 'inline',
      start: (source) => { const at = source.indexOf('[['); return at < 0 ? undefined : at; },
      tokenizer(source) {
        const found = PAGE_LINK.exec(source);
        if (found && (found[1] || found[2])) return { type: 'pageLink', raw: found[0], pageId: found[1], heading: found[2], shown: found[3] };
      },
      renderer: linkHtml
    },
    {
      name: 'cite',
      level: 'inline',
      start: (source) => { const at = source.indexOf('[@'); return at < 0 ? undefined : at; },
      tokenizer(source) {
        const found = REF_CITE.exec(source);
        if (found) return { type: 'cite', raw: found[0], refId: found[1] };
      },
      renderer: (token) => '<button type="button" class="cite" data-ref="' + escapeHtml(token.refId) + '" title="' +
        escapeHtml((model.refById[token.refId] || {}).title || '') + '">' + escapeHtml(model.citeLabel(model.refById[token.refId])) + '</button>'
    }
  ];

  // marked looks for emphasis closers in a masked copy of the line; masking math there too keeps a
  // `_` or `*` inside a formula from closing an emphasis that opened outside it.
  const MATH_ANYWHERE = new RegExp('\\$\\$[\\s\\S]+?\\$\\$|' + model.INLINE_MATH.source, 'g');
  const maskMath = (source) => source.replace(MATH_ANYWHERE, (formula) => '$' + 'a'.repeat(formula.length - 2) + '$');

  // ==== demos ====

  // A demo runs sandboxed (scripts only, in an opaque origin: it cannot reach the viewer's page or storage) at the
  // height its file declares. It learns the theme from `#theme=light|dark` when it loads and from a message
  // { theme } on every change (and on load, in case it changed while loading). On paper, its alt text instead.
  function demoHtml(demo, altText) {
    return '<iframe class="demo" src="' + escapeHtml(demo.src + '#theme=' + VIEWER.theme.current()) + '" height="' + Number(demo.height) +
      '" title="' + escapeHtml(model.plainText(altText)) + '" sandbox="allow-scripts" loading="lazy"></iframe>' +
      '<span class="demo-print">Interactive in the deck: ' + markdown.mathHtml(altText) + '</span>';
  }

  const tellTheme = (frameElement, themeName) => frameElement.contentWindow && frameElement.contentWindow.postMessage({ theme: themeName }, '*');
  document.addEventListener('load', (event) => {
    if (event.target instanceof HTMLIFrameElement && event.target.classList.contains('demo')) tellTheme(event.target, VIEWER.theme.current());
  }, true);

  const renderer = {
    // A demo of the page, else a figure of the page: both theme files carried, the current theme's shown; a raster one sits on a plate in dark mode.
    image(token) {
      const demo = renderingPage && renderingPage.demos[token.href];
      if (demo) return demoHtml(demo, token.text);
      const figure = renderingPage && renderingPage.figures[token.href];
      if (!figure) return false;
      return '<img class="figure' + (figure.raster ? ' raster' : '') + '" src="' + escapeHtml(figure[VIEWER.theme.current()]) +
        '" data-light="' + escapeHtml(figure.light) + '" data-dark="' + escapeHtml(figure.dark) + '" alt="' + escapeHtml(token.text) + '">';
    },
    // A heading carries its anchor (data-slug) and a mark that links to it.
    heading(token) {
      const headingSlug = model.slug(token.text);
      const href = renderingPage ? frame.href({ page: renderingPage.id, heading: headingSlug }) : '#';
      return '<h' + token.depth + ' data-slug="' + escapeHtml(headingSlug) + '">' + this.parser.parseInline(token.tokens) +
        '<a class="anchor" href="' + escapeHtml(href) + '" title="Link to this heading (copies it)" aria-label="Link to this heading">#</a></h' + token.depth + '>\n';
    }
  };

  // Every table in a box of its own that scrolls sideways when the table is wider than the page.
  const wrapTables = (html) => html.replace(/<table>/g, '<div class="table-wrap"><table>').replace(/<\/table>/g, '</table></div>');

  const parser = window.marked && window.marked.Marked
    ? new window.marked.Marked({ gfm: true, breaks: false, extensions: extensions, renderer: renderer,
      hooks: { emStrongMask: maskMath, postprocess: (html) => gluePunctuation(glueScripts(wrapTables(html))) } })
    : null;

  markdown.render = function (text, page) {
    if (!parser) return '<pre>' + escapeHtml(text) + '</pre>';
    renderingPage = page;
    cardColours = null;
    try {
      return parser.parse(text || '');
    } finally {
      renderingPage = null;
      cardColours = null;
    }
  };

  // A one-line field that may hold links and math (a tagline): no paragraph around it.
  // `termColours` (key -> palette slot, as termEquation gives) colours the field's `\term`s.
  markdown.inline = function (text, page, termColours) {
    if (!parser) return escapeHtml(text);
    renderingPage = page;
    cardColours = termColours || null;
    try {
      return parser.parseInline(text || '');
    } finally {
      renderingPage = null;
      cardColours = null;
    }
  };

  // Every figure on screen swaps to the file drawn for the new theme; every demo is told it.
  VIEWER.theme.onChange((themeName) => {
    for (const image of document.querySelectorAll('img.figure')) image.setAttribute('src', image.dataset[themeName]);
    for (const frameElement of document.querySelectorAll('iframe.demo')) tellTheme(frameElement, themeName);
  });
})();
