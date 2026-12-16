// ABOUTME: The mentions pane: the current page and the pages one mention away (pages that mention it above, pages it mentions below), coloured by kind, joined by arcs whose dash and arrowheads show the direction; a click goes there.
// ABOUTME: Entry point: VIEWER.mentionsPane.mount(#mentions-pane, #mentions-divider, #layout) once; .toggle() (the `gm` keys and the pane's × button); the pane's open state and width are preferences (frame.prefs.mentionsOpen, .mentionsWidth).
(function () {
  'use strict';
  const VIEWER = window.VIEWER;
  const model = VIEWER.model;
  const frame = VIEWER.frame;
  const el = frame.el;
  const svg = frame.svg;
  const mentionsPane = (VIEWER.mentionsPane = {});

  // Row height in px, the dots' x, and the widest an arc bulges left of the dots.
  const ROW = 38;
  const DOT_X = 70;
  const BULGE_MAX = 62;

  let mentionsPaneElement = null;
  let mentionsDividerElement = null;
  let layoutElement = null;
  let mentionsBody = null;

  // The rows top to bottom: a group's label, then its pages; the current page sits between
  // the pages that mention it (direction 'in') and the pages it mentions ('out').
  function rowsFor(pageId) {
    const mentionIds = model.mentions(pageId);
    const mentionedByIds = model.mentionedBy(pageId);
    const both = mentionIds.filter((targetId) => mentionedByIds.indexOf(targetId) >= 0);
    const onlyIn = mentionedByIds.filter((sourceId) => both.indexOf(sourceId) < 0);
    const onlyOut = mentionIds.filter((targetId) => both.indexOf(targetId) < 0);
    const rows = [];
    const group = (label, ids, direction) => {
      if (!ids.length) return;
      rows.push({ type: 'label', label: label });
      for (const id of ids) rows.push({ type: 'page', page: model.page(id), direction: direction });
    };
    group('Mentioned by', onlyIn, 'in');
    rows.push({ type: 'page', page: model.page(pageId), direction: 'self' });
    group('Both ways', both, 'both');
    group('Mentions', onlyOut, 'out');
    return rows;
  }

  function arcs(rows) {
    const centre = rows.findIndex((row) => row.direction === 'self');
    const yOf = (index) => index * ROW + ROW / 2;
    const farthest = Math.max(1, ...rows.map((row, index) => Math.abs(index - centre)));
    const shapes = [
      svg('defs', null, ['out', 'in'].map((direction) => svg('marker', {
        id: 'mentions-arrow-' + direction, viewBox: '0 0 10 10', refX: '9', refY: '5', markerWidth: '7', markerHeight: '7', orient: 'auto-start-reverse'
      }, svg('path', { d: 'M0,0 L10,5 L0,10 z', class: 'mentions-arrowhead-' + direction }))))
    ];
    rows.forEach((row, index) => {
      if (row.type !== 'page' || row.direction === 'self') return;
      const bulge = 14 + (BULGE_MAX - 14) * Math.abs(index - centre) / farthest;
      // Arcs coming in meet the current dot above its middle, arcs going out leave below it.
      const centreY = yOf(centre) + (row.direction === 'in' ? -4 : 4);
      const from = row.direction === 'in' ? yOf(index) : centreY;
      const to = row.direction === 'in' ? centreY : yOf(index);
      const startX = DOT_X - (row.direction === 'in' ? 7 : 9);
      const endX = DOT_X - (row.direction === 'in' ? 9 : 7);
      shapes.push(svg('path', {
        class: 'mentions-arc mentions-arc-' + row.direction,
        d: 'M' + startX + ',' + from + ' C' + (DOT_X - bulge) + ',' + from + ' ' + (DOT_X - bulge) + ',' + to + ' ' + endX + ',' + to,
        'marker-end': 'url(#mentions-arrow-' + (row.direction === 'in' ? 'in' : 'out') + ')',
        'marker-start': row.direction === 'both' ? 'url(#mentions-arrow-out)' : null
      }));
    });
    rows.forEach((row, index) => {
      if (row.type !== 'page') return;
      shapes.push(svg('circle', {
        class: 'mentions-dot' + (row.direction === 'self' ? ' is-self' : ''), cx: String(DOT_X), cy: String(yOf(index)),
        r: row.direction === 'self' ? '8' : '6', style: { fill: model.kindColour(row.page.kind) }
      }));
    });
    return svg('svg', { class: 'mentions-arcs', width: String(DOT_X + 10), height: String(rows.length * ROW), 'aria-hidden': 'true' }, shapes);
  }

  function rowElement(row) {
    if (row.type === 'label') return el('li', { class: 'mentions-row mentions-group', text: row.label });
    const label = el('span', { class: 'mentions-title', html: VIEWER.markdown.mathHtml(row.page.title) });
    const title = model.kindLabel(row.page.kind) + ': ' + model.plainText(model.unlinked(row.page.tagline));
    if (row.direction === 'self') return el('li', { class: 'mentions-row is-self', title: title }, label);
    return el('li', { class: 'mentions-row is-' + row.direction }, el('a', { href: frame.href({ page: row.page.id }), title: title }, label));
  }

  function render() {
    if (!frame.prefs.mentionsOpen) return;
    frame.clear(mentionsBody);
    const pageId = frame.route.page;
    if (!pageId || !model.page(pageId)) {
      frame.append(mentionsBody, el('p', { class: 'mentions-note', text: 'Open a page to see what mentions it and what it mentions.' }));
      return;
    }
    const rows = rowsFor(pageId);
    frame.append(mentionsBody, el('div', { class: 'mentions-map', style: { '--row': ROW + 'px', '--dot-x': DOT_X + 'px' } }, [
      arcs(rows),
      el('ol', { class: 'mentions-rows' }, rows.map(rowElement))
    ]));
    if (rows.length === 1) frame.append(mentionsBody, el('p', { class: 'mentions-note', text: 'No page mentions this one, and it mentions none.' }));
    else frame.append(mentionsBody, el('p', { class: 'mentions-legend' }, [
      el('span', { class: 'mentions-legend-in', text: '- - ▸ mentioned by' }), el('span', { class: 'mentions-legend-out', text: '—▸ mentions' })
    ]));
  }

  // ==== open, close, width ====

  function applyLayout() {
    const open = frame.prefs.mentionsOpen;
    mentionsPaneElement.hidden = !open;
    mentionsDividerElement.hidden = !open;
    layoutElement.style.setProperty('--mentions-width', frame.prefs.mentionsWidth + 'px');
    render();
  }

  mentionsPane.toggle = () => frame.setPref('mentionsOpen', !frame.prefs.mentionsOpen);

  const clampWidth = (width) => Math.round(Math.max(frame.MENTIONS_MIN_WIDTH, Math.min(window.innerWidth * 0.6, width)));

  function dragDivider(event) {
    event.preventDefault();
    mentionsDividerElement.setPointerCapture(event.pointerId);
    const right = layoutElement.getBoundingClientRect().right;
    const move = (moveEvent) => layoutElement.style.setProperty('--mentions-width', clampWidth(right - moveEvent.clientX) + 'px');
    const stop = (upEvent) => {
      mentionsDividerElement.removeEventListener('pointermove', move);
      mentionsDividerElement.removeEventListener('pointerup', stop);
      frame.setPref('mentionsWidth', clampWidth(right - upEvent.clientX));
    };
    mentionsDividerElement.addEventListener('pointermove', move);
    mentionsDividerElement.addEventListener('pointerup', stop);
  }

  mentionsPane.mount = function (paneElement, dividerElement, layoutOfWindow) {
    mentionsPaneElement = paneElement;
    mentionsDividerElement = dividerElement;
    layoutElement = layoutOfWindow;
    mentionsBody = mentionsPaneElement.querySelector('.mentions-body');
    mentionsPaneElement.querySelector('.mentions-close').addEventListener('click', mentionsPane.toggle);
    mentionsDividerElement.addEventListener('pointerdown', dragDivider);
    mentionsDividerElement.addEventListener('keydown', (event) => {
      const step = event.key === 'ArrowLeft' ? 24 : event.key === 'ArrowRight' ? -24 : 0;
      if (!step) return;
      event.preventDefault();
      frame.setPref('mentionsWidth', clampWidth(frame.prefs.mentionsWidth + step));
    });
    frame.on('route', render);
    frame.on('prefs', (detail) => {
      if (detail.name === 'mentionsOpen' || detail.name === 'mentionsWidth') applyLayout();
    });
    applyLayout();
  };
})();
