// ABOUTME: The talk's map (graph.json `deck`, from data/deck.toml): its tree of blocks with their parents; the talk's path, the tree depth first (a block with blocks shows their diagram, then its page's slides, or its reference part while it has none, then each of its blocks); and a diagram, drawn from one block's blocks as SVG.
// ABOUTME: Entry point: WIKI.deck.build() once after the model; .root (null with no deck), .path (stops { page, slide }: `page` a block's id, its page or, for a block with no page, its label's slug), .nodeOf(id), .stopIndex(stop), .lastStopIndex(node), .ancestors(node), .blocksAbove(node), .diagramTitle(node), .holds(node, stop), .diagram(node, options).
(function () {
  'use strict';
  const WIKI = window.WIKI;
  const model = WIKI.model;
  const frame = WIKI.frame;
  const svg = frame.svg;
  const deck = (WIKI.deck = { root: null, path: [] });

  let nodeByPage = {};

  // A node: { id, label, page, diagram, returns, parent, blocks }; the root's label is its diagram's name. `id` names
  // the node in a stop and the address: its page, or for a block with no page (only the diagram of its blocks) its
  // label's slug (the build's).
  function adopt(entry, parent) {
    const node = { id: entry.id || entry.page, label: entry.label || entry.diagram, page: entry.page || null, diagram: entry.diagram,
      returns: Boolean(entry.returns), parent: parent, blocks: [] };
    nodeByPage[node.id] = node;
    node.blocks = (entry.blocks || []).map((block) => adopt(block, node));
    return node;
  }

  // A node's own stops: its diagram when it has blocks, then its page's slides; with neither, its
  // reference part (a page that is missing too: present mode says so there).
  function ownStops(node) {
    const page = model.page(node.page);
    const stops = node.blocks.length ? [{ page: node.id, slide: 'diagram' }] : [];
    (page ? page.slides : []).forEach((unused, index) => stops.push({ page: node.id, slide: index + 1 }));
    return stops.length ? stops : [{ page: node.id, slide: 'reference' }];
  }

  const pathFrom = (node) => ownStops(node).concat(...node.blocks.map(pathFrom));

  deck.build = function () {
    nodeByPage = {};
    deck.root = model.deck ? adopt(model.deck, null) : null;
    deck.path = deck.root ? pathFrom(deck.root) : [];
  };

  deck.nodeOf = (pageId) => nodeByPage[pageId] || null;
  deck.stopIndex = (stop) => deck.path.findIndex((entry) => entry.page === stop.page && entry.slide === stop.slide);
  // The last stop of a node and everything under it, on the path.
  deck.lastStopIndex = function (node) {
    let last = node;
    while (last.blocks.length) last = last.blocks[last.blocks.length - 1];
    let index = -1;
    deck.path.forEach((stop, at) => {
      if (stop.page === last.id) index = at;
    });
    return index;
  };
  // The node's ancestors, the root first.
  deck.ancestors = function (node) {
    const found = [];
    for (let up = node.parent; up; up = up.parent) found.unshift(up);
    return found;
  };
  // The blocks from the top diagram down to `node`, `node` included, the root not (it is no block).
  deck.blocksAbove = (node) => deck.ancestors(node).slice(1).concat(node.parent ? [node] : []);
  // A diagram's title: the blocks it lies in, then its own name ("Absorbed power › Electromagnetic engine").
  deck.diagramTitle = (node) => deck.blocksAbove(node).map((block) => block.label).concat([node.diagram]).join(' › ');
  // Whether `stop` is on `node` or under it.
  deck.holds = function (node, stop) {
    for (let at = deck.nodeOf(stop.page); at; at = at.parent) if (at === node) return true;
    return false;
  };

  // ==== the diagram ====

  // One list of blocks, drawn in a coordinate space DIAGRAM_WIDTH wide (the canvas's width) and as
  // tall as it needs: an optional title over the blocks in one row left to right, an arrow between
  // each two; a `returns` block under the row, an arrow down from the last block into it and one
  // from it up into the first. A block with blocks of its own has a second card behind it.
  deck.DIAGRAM_WIDTH = 1600;
  const SIDE = 80;
  const BLOCK_HEIGHT = 150;
  const TITLE_HEIGHT = 96;
  const RETURN_DROP = 110;
  const STACK_OFFSET = 10;
  // A label's width per character, in em of its size: about the average in the text font, and a
  // little more for the one long word that must fit alone (the fit check measures the real width).
  const CHARACTER_EM = 0.55;
  const WORD_EM = 0.6;
  let diagramCount = 0;

  // A label in lines of at most `maxCharacters`, words never split (a longer word gets a line of its own).
  function labelLines(label, maxCharacters) {
    const lines = [];
    for (const word of label.split(/\s+/)) {
      const last = lines[lines.length - 1];
      if (last !== undefined && (last + ' ' + word).length <= maxCharacters) lines[lines.length - 1] = last + ' ' + word;
      else lines.push(word);
    }
    return lines;
  }

  // `options`: `title` (text over the row, or none), `lit` (the id of the block to light, or
  // none), `dimmed(block)` (true: drawn faint, a block already visited), `onPick(block)` (a click,
  // or Enter on the focused block).
  deck.diagram = function (node, options) {
    const settings = options || {};
    const chain = node.blocks.filter((block) => !block.returns);
    const returning = node.blocks.find((block) => block.returns) || null;
    const count = chain.length;
    const gap = count > 5 ? 40 : 84;
    const width = deck.DIAGRAM_WIDTH;
    const blockWidth = Math.min(300, (width - 2 * SIDE - (count - 1) * gap) / count);
    const rowLeft = (width - count * blockWidth - (count - 1) * gap) / 2;
    // One size for every label of the diagram, small enough that its longest word fits its box.
    const longestWord = Math.max(...node.blocks.map((block) => Math.max(...block.label.split(/\s+/).map((word) => word.length))));
    const fontSize = Math.min(blockWidth < 200 ? 28 : 33, (blockWidth - 32) / (longestWord * WORD_EM));
    const rowTop = settings.title ? TITLE_HEIGHT : 16;
    const rowBottom = rowTop + BLOCK_HEIGHT;
    const returnTop = rowBottom + RETURN_DROP;
    const height = (returning ? returnTop + BLOCK_HEIGHT : rowBottom) + STACK_OFFSET + 16;
    const markerId = 'deck-arrowhead-' + (++diagramCount);
    const arrow = (pathData) => svg('path', { class: 'deck-arrow', d: pathData, 'marker-end': 'url(#' + markerId + ')' });

    function blockGroup(block, left, top) {
      const page = model.page(block.page);
      const lines = labelLines(block.label, Math.max(4, Math.floor((blockWidth - 24) / (fontSize * CHARACTER_EM))));
      const lineHeight = fontSize * 1.18;
      const centreX = left + blockWidth / 2;
      const firstBaseline = top + BLOCK_HEIGHT / 2 - ((lines.length - 1) * lineHeight) / 2 + fontSize * 0.35;
      const classes = ['deck-block'];
      if (block.blocks.length) classes.push('has-blocks');
      if (!page && block.page) classes.push('missing');
      if (settings.lit === block.id) classes.push('lit');
      else if (settings.dimmed && settings.dimmed(block)) classes.push('dimmed');
      const pick = () => settings.onPick && settings.onPick(block);
      return svg('g', {
        class: classes.join(' '), tabindex: settings.onPick ? '0' : null, role: settings.onPick ? 'button' : null,
        'aria-label': block.label, 'data-block': block.id, style: { '--kind': page ? model.kindColour(page.kind) : block.page ? 'var(--ink-3)' : 'var(--ink-2)' },
        onclick: pick,
        onkeydown: (event) => {
          if (event.key !== 'Enter') return;
          event.preventDefault();
          pick();
        }
      }, [
        block.blocks.length ? svg('rect', { class: 'deck-block-behind', x: left + STACK_OFFSET, y: top + STACK_OFFSET, width: blockWidth, height: BLOCK_HEIGHT, rx: 16 }) : null,
        svg('rect', { class: 'deck-block-box', x: left, y: top, width: blockWidth, height: BLOCK_HEIGHT, rx: 16 }),
        svg('text', { class: 'deck-block-label', 'font-size': fontSize, 'text-anchor': 'middle' },
          lines.map((line, index) => svg('tspan', { x: centreX, y: firstBaseline + index * lineHeight, text: line }))),
        svg('title', { text: page ? model.plainText(page.title) : block.page ? 'No page ' + block.page : deck.diagramTitle(block) })
      ]);
    }

    const parts = [svg('defs', null, svg('marker', { id: markerId, viewBox: '0 0 10 10', refX: '8', refY: '5', markerWidth: '6', markerHeight: '6', orient: 'auto-start-reverse' },
      svg('path', { class: 'deck-arrowhead', d: 'M0,0 L10,5 L0,10 z' })))];
    if (settings.title) parts.push(svg('text', { class: 'deck-title', x: rowLeft, y: 48, text: settings.title.toUpperCase() }));
    const lefts = chain.map((block, index) => rowLeft + index * (blockWidth + gap));
    const middle = rowTop + BLOCK_HEIGHT / 2;
    lefts.slice(1).forEach((left) => parts.push(arrow('M' + (left - gap + 10) + ',' + middle + ' H' + (left - 12))));
    if (returning) {
      const returnLeft = (width - blockWidth) / 2;
      const returnMiddle = returnTop + BLOCK_HEIGHT / 2;
      const firstCentre = lefts[0] + blockWidth / 2;
      const lastCentre = lefts[count - 1] + blockWidth / 2;
      parts.push(arrow('M' + lastCentre + ',' + (rowBottom + STACK_OFFSET + 8) + ' V' + returnMiddle + ' H' + (returnLeft + blockWidth + 14)));
      parts.push(arrow('M' + (returnLeft - 8) + ',' + returnMiddle + ' H' + firstCentre + ' V' + (rowBottom + 14)));
      parts.push(blockGroup(returning, returnLeft, returnTop));
    }
    chain.forEach((block, index) => parts.push(blockGroup(block, lefts[index], rowTop)));
    return svg('svg', { class: 'deck-diagram', viewBox: '0 0 ' + width + ' ' + height, role: 'group', 'aria-label': settings.title || node.label }, parts);
  };
})();
