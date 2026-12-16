// ABOUTME: A page's Markdown to HTML through marked: `[[id]]`, `[[id#slug]]`, `[[#slug]]` and `|text` become page links, `[@key]` a citation, `$…$` and `$$…$$` MathML via temml (a formula opening with a script glued to the word before it, and punctuation to the formula before it), a figure the file for the reader's theme, a demo (an image whose file is .html) a sandboxed iframe told the theme, a table a box that scrolls sideways, a heading an anchor, a `> [!NOTE] summary` blockquote a details fold (open when short).
// ABOUTME: Entry points: WIKI.markdown.render(text, page) for a page body, .inline(text, page) for a one-line field with links, .mathHtml(text) for a plain field (escaped text, its `$…$` as math).
(function () {
  'use strict';
  const WIKI = window.WIKI;
  const model = WIKI.model;
  const frame = WIKI.frame;
  const markdown = (WIKI.markdown = {});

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
  const SCRIPT_MATH = '<math data-script-of-word=""';
  const WORD_CHARACTER = /[^\s<>;"=]/;
  const WORD_MAX = 40;
  function glueScripts(html) {
    if (!html.includes(SCRIPT_MATH)) return html;
    let glued = '';
    let done = 0;
    for (let mathStart = html.indexOf(SCRIPT_MATH); mathStart >= 0; mathStart = html.indexOf(SCRIPT_MATH, mathStart + 1)) {
      let wordStart = mathStart;
      while (wordStart > done && mathStart - wordStart < WORD_MAX && WORD_CHARACTER.test(html[wordStart - 1])) wordStart--;
      const mathEnd = html.indexOf('</math>', mathStart) + '</math>'.length;
      if (wordStart === mathStart || mathEnd < mathStart) continue;
      glued += html.slice(done, wordStart) + '<span class="script-of-word">' + html.slice(wordStart, mathEnd) + '</span>';
      done = mathEnd;
    }
    return glued + html.slice(done);
  }

  // The browser may also break a line between a formula and the comma, stop or bracket right after it, which then opens
  // the next line (a word joiner does not stop it); gluePunctuation wraps the formula, or its glued word, and the mark in
  // one unbreakable span. The pattern opens with a literal, so it stays linear on the bundle's data URIs.
  const PUNCTUATION_AFTER_MATH = /<\/math>(<\/span>)?[,.;:!?)\]]/g;
  function gluePunctuation(html) {
    if (!html.includes('</math>')) return html;
    let glued = '';
    let done = 0;
    for (const found of html.matchAll(PUNCTUATION_AFTER_MATH)) {
      const end = found.index + found[0].length;
      const start = found[1] ? html.lastIndexOf('<span class="script-of-word">', found.index) : html.lastIndexOf('<math', found.index);
      if (start < done) continue;
      glued += html.slice(done, start) + '<span class="math-with-punctuation">' + html.slice(start, end) + '</span>';
      done = end;
    }
    return glued + html.slice(done);
  }

  // A formula temml cannot read shows as its source, marked .math-error, never dropped.
  function renderMath(token) {
    try {
      if (!window.temml) throw new Error('temml is not loaded');
      const mathml = window.temml.renderToString(token.tex, { displayMode: token.displayMode, throwOnError: true });
      if (token.displayMode) return '<div class="math-display">' + mathml + '</div>';
      return SCRIPT_FIRST.test(token.tex) ? mathml.replace(/^<math/, '<math data-script-of-word=""') : mathml;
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

  // A demo runs sandboxed (scripts only, in an opaque origin: it cannot reach the wiki's page or storage) at the
  // height its file declares. It learns the theme from `#theme=light|dark` when it loads and from a message
  // { theme } on every change (and on load, in case it changed while loading). On paper, its alt text instead.
  function demoHtml(demo, altText) {
    return '<iframe class="demo" src="' + escapeHtml(demo.src + '#theme=' + WIKI.theme.current()) + '" height="' + Number(demo.height) +
      '" title="' + escapeHtml(model.plainText(altText)) + '" sandbox="allow-scripts" loading="lazy"></iframe>' +
      '<span class="demo-print">Interactive in the wiki: ' + markdown.mathHtml(altText) + '</span>';
  }

  const tellTheme = (frameElement, themeName) => frameElement.contentWindow && frameElement.contentWindow.postMessage({ theme: themeName }, '*');
  document.addEventListener('load', (event) => {
    if (event.target instanceof HTMLIFrameElement && event.target.classList.contains('demo')) tellTheme(event.target, WIKI.theme.current());
  }, true);

  const renderer = {
    // A demo of the page, else a figure of the page: both theme files carried, the current theme's shown; a raster one sits on a plate in dark mode.
    image(token) {
      const demo = renderingPage && renderingPage.demos[token.href];
      if (demo) return demoHtml(demo, token.text);
      const figure = renderingPage && renderingPage.figures[token.href];
      if (!figure) return false;
      return '<img class="figure' + (figure.raster ? ' raster' : '') + '" src="' + escapeHtml(figure[WIKI.theme.current()]) +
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
    try {
      return parser.parse(text || '');
    } finally {
      renderingPage = null;
    }
  };

  // A one-line field that may hold links and math (a tagline): no paragraph around it.
  markdown.inline = function (text, page) {
    if (!parser) return escapeHtml(text);
    renderingPage = page;
    try {
      return parser.parseInline(text || '');
    } finally {
      renderingPage = null;
    }
  };

  // Every figure on screen swaps to the file drawn for the new theme; every demo is told it.
  WIKI.theme.onChange((themeName) => {
    for (const image of document.querySelectorAll('img.figure')) image.setAttribute('src', image.dataset[themeName]);
    for (const frameElement of document.querySelectorAll('iframe.demo')) tellTheme(frameElement, themeName);
  });
})();
