// ABOUTME: The talk's map (graph.json `deck`, from data/deck.toml): its tree of blocks with their parents and groups; the talk's path, the tree depth first (a block with a diagram shows it, then its page's slides, or its reference part while it has none, then each of its blocks); and a diagram, drawn from one block's blocks as SVG: rows left to right stacked top to bottom, what each block carries on its outgoing arrow, colour by group, a legend line.
// ABOUTME: Entry point: WIKI.deck.build() once after the model; .root (null with no deck), .path (stops { page, slide }: `page` a block's id, its page or, for a block with no page, its label's slug), .nodeOf(id), .stopIndex(stop), .lastStopIndex(node), .ancestors(node), .blocksAbove(node), .diagramTitle(node), .holds(node, stop), .firstStop(node), .groupColour(key), .diagram(node, options).
(function () {
  'use strict';
  const WIKI = window.WIKI;
  const model = WIKI.model;
  const frame = WIKI.frame;
  const svg = frame.svg;
  const deck = (WIKI.deck = { root: null, path: [] });

  let nodeByPage = {};

  // A node: { id, label, page, group, carries, row, diagram, returns, parent, blocks }; the root's label is its
  // diagram's name. `id` names the node in a stop and the address: its page, or for a block with no page its label's
  // slug (the build's). `group` is resolved by the build (inherited from the parent when the block names none).
  function adopt(entry, parent) {
    const node = { id: entry.id || entry.page, label: entry.label || entry.diagram, page: entry.page || null, group: entry.group || null,
      carries: entry.carries || null, row: entry.row || null, diagram: entry.diagram || null,
      returns: Boolean(entry.returns), parent: parent, blocks: [] };
    nodeByPage[node.id] = node;
    node.blocks = (entry.blocks || []).map((block) => adopt(block, node));
    return node;
  }

  // A node's own stops: its diagram when it has one, then its page's slides; with neither, its reference part (a
  // page that is missing too: present mode says so there); a block with no page and no diagram has none, its
  // blocks being walked straight away.
  function ownStops(node) {
    const page = model.page(node.page);
    const stops = node.diagram ? [{ page: node.id, slide: 'diagram' }] : [];
    (page ? page.slides : []).forEach((unused, index) => stops.push({ page: node.id, slide: index + 1 }));
    if (stops.length || (!node.page && node.blocks.length)) return stops;
    return [{ page: node.id, slide: 'reference' }];
  }

  const pathFrom = (node) => ownStops(node).concat(...node.blocks.map(pathFrom));

  deck.build = function () {
    nodeByPage = {};
    deck.root = model.deck ? adopt(model.deck, null) : null;
    deck.groups = model.deck ? model.deck.groups || [] : [];
    deck.path = deck.root ? pathFrom(deck.root) : [];
  };

  deck.nodeOf = (pageId) => nodeByPage[pageId] || null;
  deck.stopIndex = (stop) => deck.path.findIndex((entry) => entry.page === stop.page && entry.slide === stop.slide);
  // The last stop of a node and everything under it, on the path; and the first.
  deck.lastStopIndex = function (node) {
    let index = -1;
    deck.path.forEach((stop, at) => {
      if (deck.holds(node, stop)) index = at;
    });
    return index;
  };
  deck.firstStop = (node) => deck.path.find((stop) => deck.holds(node, stop)) || null;
  // A group's colour: the term palette (tokens.css) in the order [groups] declares them; null for no group.
  deck.groupColour = function (groupKey) {
    const index = deck.groups.findIndex((group) => group.key === groupKey);
    return index < 0 ? null : 'var(--term-' + (index + 1) + ')';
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

  // One list of blocks, drawn in a coordinate space DIAGRAM_WIDTH wide (the canvas's width) and as tall as it needs:
  // an optional title; the blocks left to right, an arrow between each two, in rows when they name one (consecutive
  // blocks with one caption: the caption over the row, the rows top to bottom, a quiet elbow from the end of each to
  // the start of the next); a `returns` block under the row, an arrow down from the last block into it and one from it
  // up into the first. What a block carries is written on its outgoing arrow, which grows to hold it. A block's group
  // gives its colour; a block with a diagram of its own has a second card behind it. A legend line under it all names
  // the groups the diagram shows, and the stacked card when there is one.
  deck.DIAGRAM_WIDTH = 1600;
  const SIDE = 80;
  const BLOCK_HEIGHT = 150;
  const ROW_BLOCK_HEIGHT = 96;
  const TITLE_HEIGHT = 96;
  const CAPTION_HEIGHT = 42;
  const ROW_GAP = 40;
  const RETURN_DROP = 110;
  const STACK_OFFSET = 10;
  const CARRIES_PAD = 22;
  const CARRIES_HEIGHT = 40;
  const LEGEND_GAP = 58;
  const MEASURE_SIZE = 100;
  let diagramCount = 0;

  // The width of `html` set in `className` (present.css), in px, unscaled: laid out once, out of sight.
  function measure(html, className) {
    const probe = frame.el('span', { class: 'deck-measure ' + className, html: html });
    document.body.appendChild(probe);
    const width = probe.offsetWidth;
    probe.remove();
    return width;
  }
  const textWidth = (text, fontSize) => (measure(WIKI.markdown.escapeHtml(text), 'deck-measure-label') * fontSize) / MEASURE_SIZE;

  // A label in lines no wider than `room` at `fontSize`, words never split (a longer word gets a line of its own).
  function labelLines(label, fontSize, room) {
    const lines = [];
    for (const word of label.split(/\s+/)) {
      const last = lines[lines.length - 1];
      if (last !== undefined && textWidth(last + ' ' + word, fontSize) <= room) lines[lines.length - 1] = last + ' ' + word;
      else lines.push(word);
    }
    return lines;
  }

  const foreign = (x, y, width, height, className, html) =>
    svg('foreignObject', { x: x, y: y, width: width, height: height }, frame.el('div', { class: className, html: html }));

  // `options`: `title` (text over the diagram, or none), `lit` (the id of the block to light, or none),
  // `dimmed(block)` (true: drawn faint, a block already visited), `onPick(block)` (a click, or Enter on the
  // focused block).
  deck.diagram = function (node, options) {
    const settings = options || {};
    const width = deck.DIAGRAM_WIDTH;
    const chain = node.blocks.filter((block) => !block.returns);
    const returning = node.blocks.find((block) => block.returns) || null;
    const rowed = chain.some((block) => block.row);
    const rows = [];
    for (const block of chain) {
      const last = rows[rows.length - 1];
      if (last && last.caption === block.row) last.blocks.push(block);
      else rows.push({ caption: block.row, blocks: [block] });
    }
    const blockHeight = rowed ? ROW_BLOCK_HEIGHT : BLOCK_HEIGHT;
    const carriesHtml = (block) => WIKI.markdown.mathHtml('$' + block.carries + '$');
    const carriesWidth = new Map(node.blocks.map((block) => [block, block.carries ? measure(carriesHtml(block), 'deck-carries') : 0]));
    const minimumGap = rowed ? 48 : chain.length > 5 ? 40 : 84;
    const gapAfter = (block) => Math.max(minimumGap, carriesWidth.get(block) + 2 * CARRIES_PAD);
    const rowGaps = rows.map((row) => row.blocks.slice(0, -1).reduce((sum, block) => sum + gapAfter(block), 0));
    const blockWidth = Math.min(rowed ? 340 : 300, ...rows.map((row, index) => (width - 2 * SIDE - rowGaps[index]) / row.blocks.length));
    const left = (width - Math.max(...rows.map((row, index) => row.blocks.length * blockWidth + rowGaps[index]))) / 2;
    // One size for every label of the diagram, small enough that the longest word of each fits its box.
    const room = blockWidth - 28;
    const fontSize = Math.min(rowed ? 30 : 33, ...node.blocks.map((block) => Math.min(...block.label.split(/\s+/).map((word) => (room * MEASURE_SIZE) / Math.max(1, textWidth(word, MEASURE_SIZE))))));
    const markerId = 'deck-arrowhead-' + (++diagramCount);
    const arrow = (pathData, className) => svg('path', { class: className || 'deck-arrow', d: pathData, 'marker-end': 'url(#' + markerId + ')' });
    const parts = [svg('defs', null, svg('marker', { id: markerId, viewBox: '0 0 10 10', refX: '8', refY: '5', markerWidth: '6', markerHeight: '6', orient: 'auto-start-reverse' },
      svg('path', { class: 'deck-arrowhead', d: 'M0,0 L10,5 L0,10 z' })))];
    const blockGroups = [];

    function blockGroup(block, blockLeft, top) {
      const page = model.page(block.page);
      const lines = labelLines(block.label, fontSize, room);
      const lineHeight = fontSize * 1.18;
      const centreX = blockLeft + blockWidth / 2;
      const firstBaseline = top + blockHeight / 2 - ((lines.length - 1) * lineHeight) / 2 + fontSize * 0.35;
      const classes = ['deck-block'];
      if (block.diagram) classes.push('has-diagram');
      if (!page && block.page) classes.push('missing');
      if (settings.lit === block.id) classes.push('lit');
      else if (settings.dimmed && settings.dimmed(block)) classes.push('dimmed');
      const pick = () => settings.onPick && settings.onPick(block);
      blockGroups.push(svg('g', {
        class: classes.join(' '), tabindex: settings.onPick ? '0' : null, role: settings.onPick ? 'button' : null,
        'aria-label': block.label, 'data-block': block.id, style: { '--group': deck.groupColour(block.group) || 'var(--ink-2)' },
        onclick: pick,
        onkeydown: (event) => {
          if (event.key !== 'Enter') return;
          event.preventDefault();
          pick();
        }
      }, [
        block.diagram ? svg('rect', { class: 'deck-block-behind', x: blockLeft + STACK_OFFSET, y: top + STACK_OFFSET, width: blockWidth, height: blockHeight, rx: 16 }) : null,
        svg('rect', { class: 'deck-block-box', x: blockLeft, y: top, width: blockWidth, height: blockHeight, rx: 16 }),
        svg('text', { class: 'deck-block-label', 'font-size': fontSize, 'text-anchor': 'middle' },
          lines.map((line, index) => svg('tspan', { x: centreX, y: firstBaseline + index * lineHeight, text: line }))),
        svg('title', { text: page ? model.plainText(page.title) : block.page ? 'No page ' + block.page : block.diagram ? deck.diagramTitle(block) : block.label })
      ]));
    }

    // What `block` carries, centred over the stretch of arrow from x `from` to `to` at height `lineY`.
    const carriesOver = (block, from, to, lineY) => block.carries &&
      parts.push(foreign((from + to) / 2 - carriesWidth.get(block) / 2 - 4, lineY - CARRIES_HEIGHT - 4, carriesWidth.get(block) + 8, CARRIES_HEIGHT, 'deck-carries', carriesHtml(block)));

    if (settings.title) parts.push(svg('text', { class: 'deck-title', x: left, y: 48, text: settings.title.toUpperCase() }));
    let y = settings.title ? TITLE_HEIGHT : 16;
    rows.forEach((row, rowIndex) => {
      if (row.caption) {
        parts.push(foreign(left, y, width - left - SIDE / 2, CAPTION_HEIGHT, 'deck-row-caption', WIKI.markdown.inline(row.caption, null)));
        y += CAPTION_HEIGHT;
      }
      row.top = y;
      row.middle = y + blockHeight / 2;
      row.lefts = [];
      let x = left;
      row.blocks.forEach((block, index) => {
        row.lefts.push(x);
        blockGroup(block, x, y);
        if (index < row.blocks.length - 1) {
          const next = x + blockWidth + gapAfter(block);
          parts.push(arrow('M' + (x + blockWidth + 10) + ',' + row.middle + ' H' + (next - 12)));
          carriesOver(block, x + blockWidth, next, row.middle);
          x = next;
        }
      });
      row.bottom = y + blockHeight;
      y = row.bottom;
      if (rowIndex < rows.length - 1) y += ROW_GAP;
    });
    rows.slice(0, -1).forEach((row, rowIndex) => {
      const next = rows[rowIndex + 1];
      const last = row.blocks[row.blocks.length - 1];
      const lastCentre = row.lefts[row.lefts.length - 1] + blockWidth / 2;
      const turn = row.bottom + ROW_GAP / 2;
      parts.push(arrow('M' + lastCentre + ',' + (row.bottom + 6) + ' V' + turn + ' H' + (left - 30) + ' V' + next.middle + ' H' + (left - 12), 'deck-arrow deck-elbow'));
      if (last.carries) parts.push(foreign(lastCentre + 12, row.bottom, carriesWidth.get(last) + 8, CARRIES_HEIGHT, 'deck-carries', carriesHtml(last)));
    });
    let bottom = y;
    if (returning) {
      const row = rows[0];
      const lastBlock = row.blocks[row.blocks.length - 1];
      const returnTop = row.bottom + RETURN_DROP;
      const returnLeft = (width - blockWidth) / 2;
      const returnMiddle = returnTop + blockHeight / 2;
      const firstCentre = row.lefts[0] + blockWidth / 2;
      const lastCentre = row.lefts[row.lefts.length - 1] + blockWidth / 2;
      parts.push(arrow('M' + lastCentre + ',' + (row.bottom + STACK_OFFSET + 8) + ' V' + returnMiddle + ' H' + (returnLeft + blockWidth + 14)));
      parts.push(arrow('M' + (returnLeft - 8) + ',' + returnMiddle + ' H' + firstCentre + ' V' + (row.bottom + 14)));
      if (lastBlock.carries) {
        parts.push(foreign(lastCentre + 14, (row.bottom + returnMiddle) / 2 - CARRIES_HEIGHT / 2, carriesWidth.get(lastBlock) + 8, CARRIES_HEIGHT, 'deck-carries deck-carries-beside', carriesHtml(lastBlock)));
      }
      carriesOver(returning, firstCentre, returnLeft, returnMiddle);
      blockGroup(returning, returnLeft, returnTop);
      bottom = returnTop + blockHeight;
    }
    bottom += STACK_OFFSET;

    // The legend: the groups this diagram shows, in their declared order, then the stacked card if it has one.
    const shownGroups = deck.groups.filter((group) => node.blocks.some((block) => block.group === group.key));
    const stacked = node.blocks.some((block) => block.diagram);
    if (shownGroups.length || stacked) {
      const baseline = bottom + LEGEND_GAP;
      let x = left;
      const entry = (swatch, name) => {
        parts.push(swatch(x, baseline));
        parts.push(svg('text', { class: 'deck-legend-name', x: x + 40, y: baseline, text: name }));
        x += 40 + measure(WIKI.markdown.escapeHtml(name), 'deck-legend-name') + 40;
      };
      shownGroups.forEach((group) => entry((swatchX, swatchBaseline) => svg('rect', { class: 'deck-legend-swatch', x: swatchX, y: swatchBaseline - 19, width: 28, height: 22, rx: 5,
        style: { '--group': deck.groupColour(group.key) } }), group.name));
      if (stacked) {
        entry((swatchX, swatchBaseline) => svg('g', { class: 'deck-legend-stack' }, [
          svg('rect', { x: swatchX + 5, y: swatchBaseline - 14, width: 24, height: 18, rx: 4 }),
          svg('rect', { x: swatchX, y: swatchBaseline - 19, width: 24, height: 18, rx: 4 })]), 'opens a diagram');
      }
      bottom = baseline + 16;
    }
    parts.push(...blockGroups);
    return svg('svg', { class: 'deck-diagram', viewBox: '0 0 ' + width + ' ' + (bottom + 16), role: 'group', 'aria-label': settings.title || node.label }, parts);
  };
})();
