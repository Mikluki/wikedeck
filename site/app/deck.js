// ABOUTME: The talk's map (graph.json `deck`, from data/deck.toml): its tree of blocks with their parents; the talk's path, the tree depth first (a block's page's slides, then its diagram when it has one, the reference part standing in for the slides while a page has none and no diagram, then each of its blocks; so the talk opens on the top page's slides, which lead up to the top diagram), the top diagram shown again before each of its blocks after the first, lit on the block entered; and a diagram, drawn from one block's blocks as SVG: plain boxes in rows left to right stacked top to bottom, what each block carries on its outgoing arrow, a group's blocks inside one named frame, the lit block marked; the title is the caller's; a block with neither page nor blocks a placeholder, drawn dashed and never walked.
// ABOUTME: Entry point: VIEWER.deck.build() once after the model; .root (null with no deck), .path (stops { page, slide, lit }: `page` a block's id, its page or, for a block with no page, its label's slug; `lit` only on the top diagram shown again, the id of the block it enters), .nodeOf(id), .stopIndex(stop), .branchOf(stop), .ancestors(node), .blocksAbove(node), .diagramTitle(node), .holds(node, stop), .isPlaceholder(node), .firstStop(node), .diagram(node, options).
(function () {
  'use strict';
  const VIEWER = window.VIEWER;
  const model = VIEWER.model;
  const frame = VIEWER.frame;
  const svg = frame.svg;
  const deck = (VIEWER.deck = { root: null, path: [] });

  let nodeByPage = {};

  // A node: { id, label, page, carries, row, group, shows, term, diagram, diagram_first, returns, parent, blocks }; the root's label
  // names its page's own slides in the status line (deck.toml's top `label`), else it is its diagram's name. `id` names
  // the node in a stop and the address: its page, or for a block with no page its label's slug (the build's).
  function adopt(entry, parent) {
    const node = { id: entry.id || entry.page, label: entry.label || entry.diagram, page: entry.page || null,
      carries: entry.carries || null, row: entry.row || null, group: entry.group || null, shows: entry.shows || null, term: entry.term || null, diagram: entry.diagram || null,
      diagram_first: Boolean(entry.diagram_first), returns: Boolean(entry.returns), parent: parent, blocks: [] };
    nodeByPage[node.id] = node;
    node.blocks = (entry.blocks || []).map((block) => adopt(block, node));
    return node;
  }

  // A node's own stops: its page's slides, then its diagram when it has one, so the slides lead up to the diagram
  // that opens its blocks (the root with `diagram_first`: the diagram, then the slides); with neither, its reference
  // part (a page that is missing too: present mode says so there); a block with no page and no diagram has none, its
  // blocks being walked straight away.
  function ownStops(node) {
    const page = model.page(node.page);
    const stops = (page ? page.slides : []).map((unused, index) => ({ page: node.id, slide: index + 1 }));
    if (node.diagram) stops[node.diagram_first ? 'unshift' : 'push']({ page: node.id, slide: 'diagram' });
    if (stops.length || !node.page) return stops; // no page: walked straight into its blocks, or a placeholder
    return [{ page: node.id, slide: 'reference' }];
  }

  const pathFrom = (node) => ownStops(node).concat(...node.blocks.map(pathFrom));

  // The talk's path: the root's own stops (its page's slides, then the top diagram), then each top-level block's.
  // Entering a top-level block after the first with stops, the walk shows the top diagram again, lit on the block
  // entered (`lit`, its id), so the audience sees where the talk turns; the root's own top diagram, after its slides,
  // serves the first. With `diagram_first` the root's slides stand between that diagram and the first block, so the
  // first is entered through the lit diagram too. These stops share page and slide, so `lit` tells them apart, in a
  // stop and in the address.
  function talkPath(root) {
    const path = ownStops(root);
    let entered = root.diagram_first && path.length > 1;
    for (const block of root.blocks) {
      const stops = pathFrom(block);
      if (!stops.length) continue;
      if (entered) path.push({ page: root.id, slide: 'diagram', lit: block.id });
      entered = true;
      path.push(...stops);
    }
    return path;
  }

  deck.build = function () {
    nodeByPage = {};
    deck.root = model.deck ? adopt(model.deck, null) : null;
    deck.path = deck.root ? talkPath(deck.root) : [];
  };

  deck.nodeOf = (pageId) => nodeByPage[pageId] || null;
  deck.stopIndex = (stop) => deck.path.findIndex((entry) => entry.page === stop.page && entry.slide === stop.slide && (entry.lit || null) === (stop.lit || null));
  // A placeholder: a block with neither page nor blocks, drawn but neither walked nor clicked.
  deck.isPlaceholder = (node) => !node.page && !node.blocks.length;
  // The first stop of a node and everything under it, on the path.
  deck.firstStop = (node) => deck.path.find((stop) => deck.holds(node, stop)) || null;
  // The part of the talk a stop belongs to: the top-level block holding it (the root for the root page's own stops),
  // and the stop's number among that block's stops on the path, diagrams not counted (null off the path).
  deck.branchOf = function (stop) {
    const node = deck.nodeOf(stop.page);
    if (!node) return null;
    const topBlock = (under) => deck.blocksAbove(under)[0] || deck.root;
    const branch = topBlock(node);
    const counted = deck.path.filter((entry) => entry.slide !== 'diagram' && topBlock(deck.nodeOf(entry.page)) === branch);
    const index = counted.findIndex((entry) => entry.page === stop.page && entry.slide === stop.slide);
    return { block: branch, number: index < 0 ? null : index + 1 };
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
  // up into the first. What a block carries is written over its outgoing arrow at the size of the labels, and the
  // arrow grows to hold it. Every block is one plain box in neutral ink (where a click or the walk leads is the
  // presenter's business, not the audience's); the lit block, the one the talk enters, is the only one marked. A
  // placeholder, a block with neither page nor blocks, has a dashed frame and a faint label: a station of the loop not
  // built yet, neither clicked nor walked. Consecutive blocks of one row naming one `group` stand inside one quiet
  // frame, its name at its top left; the arrows into and out of the group cross the frame to the boxes. A group is
  // drawn only: the walk does not know it.
  //
  // A block that `shows` an equation is drawn instead as one wide box across the top, holding the equation, its
  // terms coloured as on a term card. The other blocks then answer it: a block naming a `term` takes that term's
  // colour, any other is neutral, a row caption colours its terms alike, and the rows stand side by side as parallel
  // answers, with no elbow between them.
  deck.DIAGRAM_WIDTH = 1600;
  const SIDE = 64;
  const BLOCK_HEIGHT = 150;
  const ROW_BLOCK_HEIGHT = 96;
  const SHOWS_HEIGHT = 128;
  const SHOWS_GAP = 30;
  const SHOWS_FONT = 42;
  const CAPTION_HEIGHT = 42;
  const ROW_GAP = 40;
  const RETURN_DROP = 110;
  const CARRIES_PAD = 28;
  // A group's frame: its margin around the boxes at the sides and the foot, and the band at its top holding its name.
  const FRAME_PAD = 24;
  const FRAME_TOP = 50;
  const MEASURE_SIZE = 100;
  let diagramCount = 0;

  // The width of `html` set in `className` (present.css), in px at `fontSize` (else the class's), unscaled: laid out
  // once, out of sight.
  function measure(html, className, fontSize) {
    const probe = frame.el('span', { class: 'deck-measure ' + className, html: html, style: fontSize ? { 'font-size': fontSize + 'px' } : null });
    document.body.appendChild(probe);
    const width = probe.offsetWidth;
    probe.remove();
    return width;
  }
  const textWidth = (text, fontSize) => (measure(VIEWER.markdown.escapeHtml(text), 'deck-measure-label') * fontSize) / MEASURE_SIZE;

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

  const foreign = (x, y, width, height, className, html, fontSize) =>
    svg('foreignObject', { x: x, y: y, width: width, height: height },
      frame.el('div', { class: className, html: html, style: fontSize ? { 'font-size': fontSize + 'px', 'line-height': height + 'px' } : null }));

  // `options`: `lit` (the id of the block to light, or none), `onPick(block)` (a click, or Enter on the focused
  // block). The diagram's title is the caller's to set (deck.diagramTitle).
  deck.diagram = function (node, options) {
    const settings = options || {};
    const width = deck.DIAGRAM_WIDTH;
    const showing = node.blocks.find((block) => block.shows) || null;
    const equation = showing ? VIEWER.markdown.termEquation(showing.shows) : null;
    const chain = node.blocks.filter((block) => !block.returns && !block.shows);
    const returning = node.blocks.find((block) => block.returns) || null;
    const rowed = chain.some((block) => block.row);
    const rows = [];
    for (const block of chain) {
      const last = rows[rows.length - 1];
      if (last && last.caption === block.row) last.blocks.push(block);
      else rows.push({ caption: block.row, blocks: [block] });
    }
    const blockHeight = rowed ? ROW_BLOCK_HEIGHT : BLOCK_HEIGHT;
    // The frame edges between a block and the next in its row: one where a group ends, one where a group starts.
    const nextInRow = new Map(rows.flatMap((row) => row.blocks.slice(0, -1).map((block, index) => [block, row.blocks[index + 1]])));
    const endsGroup = (block) => Boolean(block.group) && (!nextInRow.get(block) || nextInRow.get(block).group !== block.group);
    const padAfter = (block) => (endsGroup(block) ? FRAME_PAD : 0);
    const padBeforeNext = (block) => { const next = nextInRow.get(block); return next && next.group && next.group !== block.group ? FRAME_PAD : 0; };
    // A frame at a row's end stands out past its boxes: the row is laid out that much wider.
    const rowLead = (row) => (row.blocks[0].group ? FRAME_PAD : 0);
    const rowOverhang = (row) => rowLead(row) + (row.blocks[row.blocks.length - 1].group ? FRAME_PAD : 0);
    const colourOf = (block) => (equation && block.term && equation.colours[block.term] ? 'var(--term-' + equation.colours[block.term] + ')' : 'var(--ink-2)');
    const carriesHtml = (block) => VIEWER.markdown.mathHtml('$' + block.carries + '$');
    const carriesAtMeasure = new Map(node.blocks.map((block) => [block, block.carries ? measure(carriesHtml(block), 'deck-carries', MEASURE_SIZE) : 0]));
    const minimumGap = rowed ? 48 : chain.length > 5 ? 40 : 84;
    const labelled = node.blocks.filter((block) => !block.shows);
    // The label size and the box width hang on each other through the arrows, which carry quantities at the label
    // size: settle them in a few rounds, the size only ever shrinking.
    let fontSize = rowed ? 30 : 33;
    let blockWidth = 0;
    let gapAfter = null;
    let rowGaps = [];
    for (let round = 0; round < 4; round++) {
      const size = fontSize;
      gapAfter = (block) => Math.max(minimumGap, (carriesAtMeasure.get(block) * size) / MEASURE_SIZE + 2 * CARRIES_PAD) + padAfter(block) + padBeforeNext(block);
      rowGaps = rows.map((row) => row.blocks.slice(0, -1).reduce((sum, block) => sum + gapAfter(block), rowOverhang(row)));
      blockWidth = Math.min(rowed ? 340 : 300, ...rows.map((row, index) => (width - 2 * SIDE - rowGaps[index]) / row.blocks.length));
      fontSize = Math.min(fontSize, ...labelled.map((block) => Math.min(...block.label.split(/\s+/).map((word) => ((blockWidth - 28) * MEASURE_SIZE) / Math.max(1, textWidth(word, MEASURE_SIZE))))));
    }
    const room = blockWidth - 28;
    const carriesWidth = (block) => (carriesAtMeasure.get(block) * fontSize) / MEASURE_SIZE;
    const carriesHeight = Math.round(fontSize * 1.5);
    // An equation spans the rows, and is never narrower than it needs at its full size.
    const shownWidth = equation ? measure(equation.html, 'deck-shows', SHOWS_FONT) : 0;
    const rowWidth = Math.max(Math.min(width - 2 * SIDE, shownWidth + 120), ...rows.map((row, index) => row.blocks.length * blockWidth + rowGaps[index]));
    const left = (width - rowWidth) / 2;
    const markerId = 'deck-arrowhead-' + (++diagramCount);
    const arrow = (pathData, className) => svg('path', { class: className || 'deck-arrow', d: pathData, 'marker-end': 'url(#' + markerId + ')' });
    const parts = [svg('defs', null, svg('marker', { id: markerId, viewBox: '0 0 10 10', refX: '8', refY: '5', markerWidth: '6', markerHeight: '6', orient: 'auto-start-reverse' },
      svg('path', { class: 'deck-arrowhead', d: 'M0,0 L10,5 L0,10 z' })))];
    const blockGroups = [];

    function blockGroup(block, blockLeft, top, boxWidth, boxHeight, inside) {
      const page = model.page(block.page);
      const placeholder = deck.isPlaceholder(block);
      const classes = ['deck-block'];
      if (placeholder) classes.push('placeholder');
      if (block.shows) classes.push('shows');
      if (!page && block.page) classes.push('missing');
      if (settings.lit === block.id) classes.push('lit');
      const clickable = settings.onPick && !placeholder;
      const pick = () => clickable && settings.onPick(block);
      blockGroups.push(svg('g', {
        class: classes.join(' '), tabindex: clickable ? '0' : null, role: clickable ? 'button' : null,
        'aria-label': block.label, 'data-block': block.id, style: { '--block-colour': block.shows ? 'var(--ink-2)' : colourOf(block) },
        onclick: pick,
        onkeydown: (event) => {
          if (event.key !== 'Enter') return;
          event.preventDefault();
          pick();
        }
      }, [
        svg('rect', { class: 'deck-block-box', x: blockLeft, y: top, width: boxWidth, height: boxHeight, rx: 16 }),
        inside,
        svg('title', { text: page ? model.plainText(page.title) : block.page ? 'No page ' + block.page : placeholder ? block.label + ': not built yet' : block.diagram ? deck.diagramTitle(block) : block.label })
      ]));
    }

    function labelledBlock(block, blockLeft, top) {
      const lines = labelLines(block.label, fontSize, room);
      const lineHeight = fontSize * 1.18;
      const firstBaseline = top + blockHeight / 2 - ((lines.length - 1) * lineHeight) / 2 + fontSize * 0.35;
      blockGroup(block, blockLeft, top, blockWidth, blockHeight, svg('text', { class: 'deck-block-label', 'font-size': fontSize, 'text-anchor': 'middle' },
        lines.map((line, index) => svg('tspan', { x: blockLeft + blockWidth / 2, y: firstBaseline + index * lineHeight, text: line }))));
    }

    // What `block` carries, centred over the stretch of arrow from x `from` to `to` at height `lineY`.
    const carriesOver = (block, from, to, lineY) => block.carries &&
      parts.push(foreign((from + to) / 2 - carriesWidth(block) / 2 - 4, lineY - carriesHeight - 2, carriesWidth(block) + 8, carriesHeight, 'deck-carries', carriesHtml(block), fontSize));

    let y = 16;
    if (showing) {
      const size = Math.min(SHOWS_FONT, (SHOWS_FONT * (rowWidth - 60)) / Math.max(1, shownWidth));
      blockGroup(showing, left, y, rowWidth, SHOWS_HEIGHT, foreign(left, y, rowWidth, SHOWS_HEIGHT, 'deck-shows', equation.html, size));
      y += SHOWS_HEIGHT + SHOWS_GAP;
    }
    const captionHtml = (caption) => VIEWER.markdown.inline(caption, null, equation ? equation.colours : null);
    rows.forEach((row, rowIndex) => {
      if (row.caption) {
        parts.push(foreign(left, y, width - left - SIDE / 2, CAPTION_HEIGHT, 'deck-row-caption', captionHtml(row.caption)));
        y += CAPTION_HEIGHT;
      }
      row.framed = row.blocks.some((block) => block.group);
      if (row.framed) y += FRAME_TOP;
      row.top = y;
      row.middle = y + blockHeight / 2;
      row.lefts = [];
      let x = left + rowLead(row);
      row.blocks.forEach((block, index) => {
        row.lefts.push(x);
        labelledBlock(block, x, y);
        if (index < row.blocks.length - 1) {
          const next = x + blockWidth + gapAfter(block);
          parts.push(arrow('M' + (x + blockWidth + 10) + ',' + row.middle + ' H' + (next - 12)));
          carriesOver(block, x + blockWidth + padAfter(block), next - padBeforeNext(block), row.middle);
          x = next;
        }
      });
      row.bottom = y + blockHeight;
      row.end = row.bottom + (row.framed ? FRAME_PAD : 0);
      y = row.end;
      if (rowIndex < rows.length - 1) y += ROW_GAP;
    });
    // The groups' frames, under the arrows: each run of consecutive blocks of a row naming one group.
    const frames = [];
    rows.forEach((row) => row.blocks.forEach((block, index) => {
      if (!block.group || (index > 0 && row.blocks[index - 1].group === block.group)) return;
      let last = index;
      while (last + 1 < row.blocks.length && row.blocks[last + 1].group === block.group) last += 1;
      const frameLeft = row.lefts[index] - FRAME_PAD;
      const frameTop = row.top - FRAME_TOP;
      frames.push(svg('g', { class: 'deck-group', 'aria-label': block.group }, [
        svg('rect', { class: 'deck-group-frame', x: frameLeft, y: frameTop, width: row.lefts[last] + blockWidth + FRAME_PAD - frameLeft, height: row.end - frameTop, rx: 10 }),
        svg('text', { class: 'deck-group-name', x: frameLeft + 18, y: frameTop + 32, text: block.group })
      ]));
    }));
    // Rows in order: an elbow from the end of each to the start of the next; rows answering an equation stand apart.
    if (!showing) {
      rows.slice(0, -1).forEach((row, rowIndex) => {
        const next = rows[rowIndex + 1];
        const last = row.blocks[row.blocks.length - 1];
        const lastCentre = row.lefts[row.lefts.length - 1] + blockWidth / 2;
        const turn = row.end + ROW_GAP / 2;
        parts.push(arrow('M' + lastCentre + ',' + (row.bottom + 6) + ' V' + turn + ' H' + (left - 30) + ' V' + next.middle + ' H' + (left - 12), 'deck-arrow deck-elbow'));
        if (last.carries) parts.push(foreign(lastCentre + 12, row.end, carriesWidth(last) + 8, carriesHeight, 'deck-carries', carriesHtml(last), fontSize));
      });
    }
    let bottom = y;
    if (returning) {
      const row = rows[0];
      const lastBlock = row.blocks[row.blocks.length - 1];
      const returnTop = row.end + Math.max(RETURN_DROP, carriesHeight + 60);
      const returnLeft = (width - blockWidth) / 2;
      const returnMiddle = returnTop + blockHeight / 2;
      const firstCentre = row.lefts[0] + blockWidth / 2;
      const lastCentre = row.lefts[row.lefts.length - 1] + blockWidth / 2;
      parts.push(arrow('M' + lastCentre + ',' + (row.bottom + 8) + ' V' + returnMiddle + ' H' + (returnLeft + blockWidth + 14)));
      parts.push(arrow('M' + (returnLeft - 8) + ',' + returnMiddle + ' H' + firstCentre + ' V' + (row.bottom + 14)));
      if (lastBlock.carries) {
        parts.push(foreign(lastCentre + 14, (row.end + returnMiddle) / 2 - carriesHeight / 2, carriesWidth(lastBlock) + 8, carriesHeight, 'deck-carries deck-carries-beside', carriesHtml(lastBlock), fontSize));
      }
      carriesOver(returning, firstCentre, returnLeft, returnMiddle);
      labelledBlock(returning, returnLeft, returnTop);
      bottom = returnTop + blockHeight;
    }

    parts.splice(1, 0, ...frames);
    parts.push(...blockGroups);
    return svg('svg', { class: 'deck-diagram', viewBox: '0 0 ' + width + ' ' + (bottom + 16), role: 'group', 'aria-label': deck.diagramTitle(node) }, parts);
  };
})();
