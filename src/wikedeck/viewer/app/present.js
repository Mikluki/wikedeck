// ABOUTME: Present mode: a fixed 16:9 canvas over the whole window, scaled to fit and letterboxed, showing one stop of the talk at a time: a diagram of the deck under its title set as a slide's heading (its blocks to click or enter), or a page's slide (one per screen, figures and demos scaled to fit) or reference part (scrolling inside the canvas) over a status line naming the part of the talk it belongs to (the top-level block and the slide's number in it, the top's label on the talk's opening slides ("Setup 2"), "Backup" off the talk); a slide's tables and term-card legends are sized to fit it and its content centred when it leaves room. The corner's controls show while the pointer moves.
// ABOUTME: Entry point: VIEWER.present.mount(overlay) once; it follows the frame's route (`s` and `lit` in the URL); .toggle() (`p`: in at the slide being read, out at the place presented), .step(+1 or -1) along the talk's path (the top page's slides, then the top diagram, then the blocks), .jump(+1 or -1) to its first or last stop, .isActive(), .scrollBox() (the reference part's box, for j k d u).
(function () {
  'use strict';
  const VIEWER = window.VIEWER;
  const model = VIEWER.model;
  const frame = VIEWER.frame;
  const markdown = VIEWER.markdown;
  const deck = VIEWER.deck;
  const el = frame.el;
  const present = (VIEWER.present = {});

  // The canvas in CSS px before scaling, as Slidev's: 16:9.
  const CANVAS_WIDTH = 1600;
  const CANVAS_HEIGHT = 900;
  // A demo lays out for a width of 500 to 1000 px at its declared height (README, Demos).
  const DEMO_MIN_WIDTH = 500;
  const DEMO_MAX_WIDTH = 1000;
  // A slide's tables and term-card legends (--fit-size), in em of its text: the first size at which the slide
  // fits, largest first.
  const FIT_SIZES = [0.85, 0.8, 0.75, 0.7, 0.65, 0.6, 0.55];

  let overlay = null;
  let canvas = null;
  let shown = null; // the stop on the canvas: { page, slide, heading, lit }
  let dropped = null; // the stop `p` left from, so `p` on that page returns to it
  let pendingDrop = null; // the stop to find in the reading view once it is shown
  let renderCount = 0;
  let pointerTimer = null;
  // How long the corner's controls stay after the pointer last moved, in ms.
  const CONTROLS_LINGER = 2000;

  present.isActive = () => frame.route.slide !== null && frame.route.slide !== undefined;
  present.scrollBox = () => (present.isActive() && canvas ? canvas.querySelector('.present-scroll') : null);

  const stopKey = (stop) => stop.page + ' ' + stop.slide;
  const sameStop = (first, second) => Boolean(first && second) && first.page === second.page && first.slide === second.slide;
  const go = (stop, options) => stop && frame.go({ page: stop.page, heading: stop.heading || null, slide: stop.slide, lit: stop.lit || null }, options);

  // The first stop of a block, on the path.
  const firstStopOf = (node) => deck.firstStop(node);

  // What the route asks for, as a stop the page can show: a diagram only of a page with blocks in the
  // deck, a slide number within the page's slides, the reference part of a page that has one; a block
  // with no page, only its diagram; `lit` only where the path shows that diagram lit on that block.
  function stopFor(route) {
    const node = deck.nodeOf(route.page);
    const page = model.page(node ? node.page : route.page);
    const slideCount = page ? page.slides.length : 0;
    let slide = route.slide;
    if (node && !node.page) slide = 'diagram';
    if (slide === 'diagram' && !(node && node.diagram)) slide = 1;
    if (slide === 'reference' && page && !page.reference && slideCount) slide = 1;
    if (typeof slide === 'number' || (slide !== 'diagram' && slide !== 'reference')) {
      slide = slideCount ? Math.max(1, Math.min(slideCount, Number(slide) || 1)) : 'reference';
    }
    const lit = slide === 'diagram' && route.lit && deck.stopIndex({ page: route.page, slide: slide, lit: route.lit }) >= 0 ? route.lit : null;
    return { page: route.page, slide: slide, heading: slide === 'reference' ? route.heading : null, lit: lit };
  }

  // ==== moving ====

  // A step along the talk's path; off it (a page reached by a link), along the page's own slides, then
  // on to the path again where the page is on it.
  present.step = function (direction) {
    if (!shown) return;
    const index = deck.stopIndex(shown);
    if (index >= 0) {
      go(deck.path[index + direction] || null);
      return;
    }
    const page = model.page(shown.page);
    const slideCount = page ? page.slides.length : 0;
    if (typeof shown.slide === 'number' && shown.slide + direction >= 1 && shown.slide + direction <= slideCount) {
      go({ page: shown.page, slide: shown.slide + direction });
      return;
    }
    if (shown.slide === 'reference' && direction < 0 && slideCount) {
      go({ page: shown.page, slide: slideCount });
      return;
    }
    const onPath = deck.path.map((stop, at) => (stop.page === shown.page && !stop.lit ? at : -1)).filter((at) => at >= 0);
    if (onPath.length) go(deck.path[direction > 0 ? onPath[onPath.length - 1] + 1 : onPath[0] - 1] || null);
  };

  // To the talk's first stop (-1), the top page's first slide or, with none, the top diagram; or to its last (+1).
  present.jump = function (direction) {
    if (present.isActive() && deck.path.length) go(deck.path[direction > 0 ? deck.path.length - 1 : 0]);
  };

  // `p`: into present mode at the slide being read (else where `p` last left this page, else the
  // talk's start); out of it to the page in reading mode, at the place presented.
  present.toggle = function () {
    if (present.isActive()) {
      const node = deck.nodeOf(shown.page);
      if (node && !node.page) {
        // A block with no page is only a diagram: back to the deck's first page, where every diagram shows.
        frame.go({ page: deck.root.page });
        return;
      }
      dropped = shown;
      pendingDrop = shown;
      frame.go({ page: shown.page, heading: shown.slide === 'reference' ? referenceHeadingAtTop() : null });
      return;
    }
    const page = model.page(frame.route.page);
    const slideRead = page ? VIEWER.page.slideAtReadingLine() : null;
    let stop = null;
    if (slideRead) stop = { page: page.id, slide: slideRead };
    else if (page && dropped && dropped.page === page.id) stop = dropped;
    else if (deck.path.length) stop = deck.path[0];
    else if (page && page.slides.length) stop = { page: page.id, slide: 1 };
    if (stop) go(stop);
    else frame.toast('Nothing to present: this page has no slides and there is no deck.toml');
  };

  // The heading at the top of the reference part's box, so `p` lands on it in reading mode.
  function referenceHeadingAtTop() {
    const box = present.scrollBox();
    if (!box) return null;
    let found = null;
    for (const heading of box.querySelectorAll('[data-slug]')) if (heading.offsetTop <= box.scrollTop + 24) found = heading.dataset.slug;
    return found;
  }

  // ==== the canvas ====

  function fitCanvas() {
    const scale = Math.min(window.innerWidth / CANVAS_WIDTH, window.innerHeight / CANVAS_HEIGHT);
    const left = (window.innerWidth - CANVAS_WIDTH * scale) / 2;
    const top = (window.innerHeight - CANVAS_HEIGHT * scale) / 2;
    canvas.style.transform = 'translate(' + left + 'px, ' + top + 'px) scale(' + scale + ')';
  }

  // The diagram of a node's blocks on a slide of its own, under its title set as a slide's heading (the
  // labels above it and its diagram's name), lit on the block forward enters: the one holding the path's
  // next stop.
  function diagramView(node, stop) {
    const index = deck.stopIndex(stop);
    const next = index >= 0 ? deck.path[index + 1] : null;
    const litBlock = next ? node.blocks.find((block) => deck.holds(block, next)) : null;
    const drawn = deck.diagram(node, { lit: litBlock ? litBlock.id : null, onPick: (block) => go(firstStopOf(block)) });
    return el('article', { class: 'page present-slide present-diagram' }, el('div', { class: 'page-body slide-body' }, [
      el('h2', { text: deck.diagramTitle(node) }),
      el('div', { class: 'present-diagram-room' }, drawn)
    ]));
  }

  // The status line under a slide or reference part: the top-level block the stop belongs to and its
  // number there ("Temperature 2"), the top page's own slides under the top's label ("Setup 2"); a stop
  // of the deck off the path (a reference part reached by a link), the block alone; a page not in the
  // deck, "Backup".
  function statusView(stop) {
    const branch = deck.branchOf(stop);
    const status = branch ? branch.block.label + (branch.number ? ' ' + branch.number : '') : 'Backup';
    return el('div', { class: 'present-status', 'aria-label': 'Where the talk is' }, el('span', { text: status }));
  }

  // One slide: its Markdown alone on the canvas; the page's title over the first slide unless that slide
  // opens with a heading of its own (`##`; a `###` over a table states its units, it is no title). A
  // figure, demo or table takes the room the text leaves (fitSlide).
  function slideView(page, number) {
    const body = el('div', { class: 'page-body slide-body', html: markdown.render(page.slides[number - 1], page) });
    const opensWithHeading = body.firstElementChild && body.firstElementChild.matches('h2');
    if (number === 1 && !opensWithHeading) body.prepend(el('h1', { class: 'slide-title', html: markdown.mathHtml(page.title) }));
    body.querySelectorAll('iframe.demo').forEach((frameElement) => {
      const holder = el('div', { class: 'demo-holder' });
      frameElement.replaceWith(holder);
      holder.appendChild(frameElement);
    });
    return el('article', { class: 'page present-slide', dataset: { page: page.id, slide: String(number) } }, body);
  }

  // A page's reference part, scrolling inside the canvas, under its title; at its heading when the
  // route names one.
  function referenceView(page) {
    const content = page
      ? [el('header', { class: 'page-head' }, el('h1', { html: markdown.mathHtml(page.title) })), el('div', { class: 'page-body', html: markdown.render(page.reference, page) })]
      : [el('header', { class: 'page-head' }, [el('h1', { text: 'No such page' }), el('p', { class: 'tagline', text: 'No page has the id “' + shown.page + '”.' })])];
    return el('div', { class: 'present-scroll', tabindex: '-1' }, el('article', { class: 'page present-reference' }, content));
  }

  // A slide fitted to the canvas, in three passes. Its tables and term-card legends step down from the
  // largest size until the slide's content fits its height and no table scrolls sideways (at the smallest, whatever is left
  // over shows, and the fit check reports it). Each demo then takes the room left to it, never larger
  // than its own size: laid out at a width it supports, then scaled down as a whole. Last, each figure's
  // and demo's room shrinks to what it shows, so a mostly empty slide centres its content (present.css)
  // instead of leaving a gap around the figure.
  function fitSlide() {
    const body = canvas.querySelector('.slide-body');
    if (!body) return;
    fitSizes(body);
    fitDemos();
    body.querySelectorAll(':scope > p:has(> img.figure)').forEach((room) => {
      const image = room.querySelector('img.figure');
      if (!image.naturalWidth || !image.naturalHeight) return;
      const shownHeight = image.classList.contains('raster') ? image.offsetHeight
        : Math.min(room.clientHeight, room.clientWidth * image.naturalHeight / image.naturalWidth);
      shrinkRoom(room, shownHeight);
    });
    body.querySelectorAll(':scope > p > .demo-holder').forEach((holder) => shrinkRoom(holder.parentElement, holder.offsetHeight));
  }

  function shrinkRoom(room, height) {
    room.style.flex = '0 0 ' + Math.ceil(height) + 'px';
    room.style.minHeight = '0';
  }

  function fitSizes(body) {
    const tables = Array.from(body.querySelectorAll('.table-wrap'));
    if (!tables.length && !body.querySelector('.term-card')) return;
    for (const size of FIT_SIZES) {
      body.style.setProperty('--fit-size', size + 'em');
      const fits = body.scrollHeight <= body.clientHeight + 1 && tables.every((wrap) => wrap.scrollWidth <= wrap.clientWidth + 1);
      if (fits) return;
    }
  }

  function fitDemos() {
    canvas.querySelectorAll('.demo-holder').forEach((holder) => {
      const frameElement = holder.querySelector('iframe.demo');
      const room = holder.parentElement;
      const naturalWidth = Math.max(DEMO_MIN_WIDTH, Math.min(DEMO_MAX_WIDTH, room.clientWidth));
      frameElement.style.width = naturalWidth + 'px';
      const naturalHeight = frameElement.offsetHeight;
      const scale = Math.min(1, room.clientHeight / naturalHeight, room.clientWidth / frameElement.offsetWidth);
      frameElement.style.transform = 'scale(' + scale + ')';
      holder.style.width = frameElement.offsetWidth * scale + 'px';
      holder.style.height = naturalHeight * scale + 'px';
    });
  }

  // After the fonts and figures have their size: demos fitted, the canvas marked settled.
  function settle(renderId) {
    const images = Array.from(canvas.querySelectorAll('img'));
    const fonts = document.fonts ? document.fonts.ready : Promise.resolve();
    Promise.all([fonts].concat(images.map((image) => (image.decode ? image.decode().catch(() => null) : null)))).then(() => {
      if (renderId !== renderCount) return;
      fitSlide();
      const box = present.scrollBox();
      const heading = box && shown.heading ? box.querySelector('[data-slug="' + CSS.escape(shown.heading) + '"]') : null;
      if (heading) box.scrollTop = heading.offsetTop - 16;
      canvas.dataset.settled = 'true';
    });
  }

  function show(detail) {
    const route = detail.route;
    if (!present.isActive()) {
      if (!overlay.hidden) {
        overlay.hidden = true;
        document.documentElement.classList.remove('presenting');
        shown = null;
        frame.clear(canvas);
      }
      return;
    }
    const routeNode = deck.nodeOf(route.page);
    if (routeNode && !routeNode.page && !routeNode.diagram) {
      // A block with neither page nor diagram: its first block; a placeholder, which has none, the nearest diagram above it.
      let above = routeNode.parent;
      while (above && !above.diagram) above = above.parent;
      go(firstStopOf(routeNode) || { page: above.id, slide: 'diagram' }, { step: true });
      return;
    }
    const stop = stopFor(route);
    if (stop.slide !== route.slide || stop.lit !== (route.lit || null)) {
      go(stop, { step: true });
      return;
    }
    const renderId = ++renderCount;
    shown = stop;
    overlay.hidden = false;
    document.documentElement.classList.add('presenting');
    delete canvas.dataset.settled;
    frame.clear(canvas);
    const node = deck.nodeOf(stop.page);
    const page = model.page(node ? node.page : stop.page);
    canvas.dataset.slide = String(stop.slide);
    // The page's kind, on a slide or reference part (not a diagram): present.css washes a qa page's canvas in its
    // kind's colour, so the presenter spots an answer to an audience question.
    if (page && stop.slide !== 'diagram') {
      canvas.dataset.kind = page.kind;
      canvas.style.setProperty('--kind-colour', model.kindColour(page.kind));
    } else {
      delete canvas.dataset.kind;
    }
    if (stop.slide === 'diagram') {
      frame.append(canvas, diagramView(deck.nodeOf(stop.page), stop));
    } else {
      frame.append(canvas, [page && typeof stop.slide === 'number' ? slideView(page, stop.slide) : referenceView(page), statusView(stop)]);
    }
    document.title = (page ? model.plainText(page.title) : node ? node.label : stop.page) + ' · ' + (model.meta.title || 'Deck');
    if (!overlay.contains(document.activeElement)) overlay.focus({ preventScroll: true });
    settle(renderId);
  }

  // Back in reading mode, the page brought to the place just presented.
  function onShown(detail) {
    if (!pendingDrop || present.isActive()) return;
    const drop = pendingDrop;
    pendingDrop = null;
    if (detail.route.page !== drop.page) return;
    if (drop.slide !== 'reference') VIEWER.page.showSlide(drop.slide);
  }

  // A page link on the canvas opens its target in present mode: the slide holding its heading, else
  // the reference part at it; a page with no heading named, its first slide, else its reference part.
  function onClick(event) {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest('a[href^="#"]');
    if (!link) return;
    event.preventDefault();
    const target = frame.parseHash(link.getAttribute('href'));
    const page = model.page(target.page);
    if (!page) return;
    const heading = model.heading(page, target.heading);
    if (heading && heading.slide) go({ page: page.id, slide: heading.slide });
    else if (heading) go({ page: page.id, heading: heading.slug, slide: 'reference' });
    else go({ page: page.id, slide: page.slides.length ? 1 : 'reference' });
  }

  present.mount = function (overlayElement) {
    overlay = overlayElement;
    canvas = overlay.querySelector('.present-canvas');
    overlay.addEventListener('click', onClick);
    overlay.querySelector('.present-back').addEventListener('click', () => present.step(-1));
    overlay.querySelector('.present-forward').addEventListener('click', () => present.step(1));
    overlay.querySelector('.present-leave').addEventListener('click', () => present.toggle());
    // The corner's controls show while the pointer moves, and fade CONTROLS_LINGER after it stops.
    overlay.addEventListener('mousemove', () => {
      overlay.classList.add('pointer-moved');
      clearTimeout(pointerTimer);
      pointerTimer = setTimeout(() => overlay.classList.remove('pointer-moved'), CONTROLS_LINGER);
    });
    window.addEventListener('resize', fitCanvas);
    fitCanvas();
    frame.on('route', show);
    frame.on('shown', onShown);
    show({ route: frame.route });
  };
})();
