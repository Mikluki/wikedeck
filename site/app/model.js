// ABOUTME: Indexes graph.json for the viewer: pages, kinds and refs by id, the deck as built, mentions both ways, headings, and the entries quick-open searches; knows nothing of the DOM.
// ABOUTME: Entry point: VIEWER.model.build(graph) once at boot, then VIEWER.model.page(id), .mentions(pageId), .mentionedBy(pageId), .entries.pages and .entries.headings, .slug(text).
(function () {
  'use strict';
  const VIEWER = window.VIEWER;
  const model = (VIEWER.model = {});

  // Inline math as pandoc reads it, the build's rule too (tools/build.py INLINE_MATH): `$` opens
  // before a non-space and closes after one, never right before a digit; `\$` is a dollar sign.
  model.INLINE_MATH = /(?<!\\)\$(?=[^\s$])(?:\\[\s\S]|[^\\$])*?(?<=[^\s\\])\$(?!\d)/g;

  // A heading's anchor, as tools/build.py `slug` makes it: accents folded, other non-ASCII
  // dropped, lower case, each run of anything but a-z and 0-9 one `-`, none at either end.
  model.slug = (text) => String(text).normalize('NFKD').replace(/[^\x00-\x7f]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');

  // A plain field as text only (search, a tooltip): its math as the TeX source without the `$`.
  model.plainText = (text) => String(text || '').replace(model.INLINE_MATH, (formula) => formula.slice(1, -1)).replace(/\\\$/g, '$');

  // A one-line field with its `[[links]]` read as what they show (their text, else the page's title), for places that take no link.
  const PAGE_LINK = /\[\[([a-z0-9][a-z0-9_-]*)?(?:#([a-z0-9][a-z0-9-]*))?(?:\\?\|([^\]\n]*))?\]\]/g;
  model.unlinked = (text) => String(text || '').replace(PAGE_LINK, (whole, pageId, headingSlug, shown) =>
    shown || (model.pageById[pageId] ? model.pageById[pageId].title : pageId || headingSlug));

  model.build = function (graph) {
    model.meta = graph.meta || {};
    model.kinds = graph.kinds || [];
    model.pages = graph.pages || [];
    model.refs = graph.refs || [];
    model.numberSources = (graph.number_sources && graph.number_sources.values) || [];
    model.deck = graph.deck || null;
    model.kindById = Object.fromEntries(model.kinds.map((kind) => [kind.id, kind]));
    model.pageById = Object.fromEntries(model.pages.map((page) => [page.id, page]));
    model.refById = Object.fromEntries(model.refs.map((ref) => [ref.id, ref]));
    model.sourceById = Object.fromEntries(model.numberSources.map((source) => [source.id, source]));
    // A mention: page `source` links page `target` (one per pair, however many [[links]]).
    const mentionsOf = {};
    const mentionedByOf = {};
    for (const mention of graph.mentions || []) {
      (mentionsOf[mention.source] = mentionsOf[mention.source] || []).push(mention.target);
      (mentionedByOf[mention.target] = mentionedByOf[mention.target] || []).push(mention.source);
    }
    model.mentions = (pageId) => mentionsOf[pageId] || [];
    model.mentionedBy = (pageId) => mentionedByOf[pageId] || [];

    // What quick-open matches, by mode: `pages` (a page's title, id and its kind's label, so
    // "schem" lists every schematic) and `headings` (a heading's own text only).
    model.entries = { pages: [], headings: [] };
    for (const page of model.pages) {
      model.entries.pages.push({ pageId: page.id, heading: null, label: page.title, context: page.tagline,
        haystack: (model.plainText(page.title) + ' ' + page.id + ' ' + model.kindLabel(page.kind)).toLowerCase() });
      for (const heading of page.headings) {
        model.entries.headings.push({ pageId: page.id, heading: heading.slug, level: heading.level, label: heading.text, context: page.title,
          haystack: model.plainText(heading.text).toLowerCase() });
      }
    }
  };

  model.page = (pageId) => model.pageById[pageId] || null;
  model.kindColour = (kindId) => 'var(--' + ((model.kindById[kindId] || {}).colour || 'cat-other') + ')';
  model.kindLabel = (kindId) => (model.kindById[kindId] || {}).label || kindId;
  model.heading = (page, headingSlug) => (page && page.headings.find((heading) => heading.slug === headingSlug)) || null;
  model.citeLabel = (ref) => (ref ? ref.label || ref.id : '?');
})();
