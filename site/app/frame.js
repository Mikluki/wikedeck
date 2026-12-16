// ABOUTME: The view state and what every layer above shares: the route (page, heading and, in present mode, slide and lit block) in the URL hash (an empty hash opens [meta] landing), the reader's preferences (text size, mentions pane) in localStorage, an event bus, and the DOM builder.
// ABOUTME: Entry point: VIEWER.frame.init() at boot; .go(route, options), .href(route), .parseHash(hashText), .route, .prefs, .setPref(name, value), .on(event, handler), .el(tag, attrs, children), .copyToClipboard(copiedText, copiedMessage, refusedMessage).
(function () {
  'use strict';
  const VIEWER = window.VIEWER;
  const frame = (VIEWER.frame = {});

  // ==== events ====

  const handlers = {};
  frame.on = (eventName, handler) => (handlers[eventName] = handlers[eventName] || []).push(handler);
  frame.emit = (eventName, detail) => (handlers[eventName] || []).forEach((handler) => handler(detail));

  // ==== DOM ====

  // `attrs`: `text`, `html`, `class`, `style` (an object; custom properties too), `dataset`,
  // `on<event>` handlers; any other key is an attribute (true: present; null, false: absent).
  function applyAttrs(element, attrs) {
    for (const name of Object.keys(attrs || {})) {
      const attributeValue = attrs[name];
      if (attributeValue === null || attributeValue === undefined || attributeValue === false) continue;
      if (name === 'text') element.textContent = attributeValue;
      else if (name === 'html') element.innerHTML = attributeValue;
      else if (name === 'dataset') Object.assign(element.dataset, attributeValue);
      else if (name === 'style' && typeof attributeValue === 'object') {
        for (const property of Object.keys(attributeValue)) element.style.setProperty(property, attributeValue[property]);
      } else if (name.startsWith('on') && typeof attributeValue === 'function') element.addEventListener(name.slice(2), attributeValue);
      else element.setAttribute(name, attributeValue === true ? '' : attributeValue);
    }
  }

  frame.append = function (element, children) {
    for (const child of [].concat(children === undefined ? [] : children)) {
      if (child === null || child === undefined || child === false) continue;
      element.appendChild(typeof child === 'string' ? document.createTextNode(child) : child);
    }
    return element;
  };
  frame.el = function (tag, attrs, children) {
    const element = document.createElement(tag);
    applyAttrs(element, attrs);
    return frame.append(element, children);
  };
  frame.svg = function (tag, attrs, children) {
    const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
    applyAttrs(element, attrs);
    return frame.append(element, children);
  };
  frame.clear = function (element) {
    while (element.firstChild) element.removeChild(element.firstChild);
    return element;
  };

  // ==== the route: what the URL names ====

  // `#p=<page id>&h=<heading slug>`; no `p` is the index. `&s=<slide>` is present mode (present.js):
  // a slide's number (1 the first), `diagram` (the diagram of the page's blocks in the deck) or
  // `reference` (the reference part in the canvas). `&lit=<block id>` tells apart the top diagram's
  // stops on the talk's path: the one lit on that block (deck.js). The browser keeps the history
  // entries (frame.go decides which movements make one); frame.js only reads the hash.
  frame.route = { page: null, heading: null, slide: null, lit: null };

  function parseHash(hashText) {
    const route = { page: null, heading: null, slide: null, lit: null };
    for (const pair of hashText.replace(/^#/, '').split('&')) {
      const cut = pair.indexOf('=');
      if (cut < 0) continue;
      const routeValue = decodeURIComponent(pair.slice(cut + 1));
      if (pair.slice(0, cut) === 'p') route.page = routeValue || null;
      if (pair.slice(0, cut) === 'h') route.heading = routeValue || null;
      if (pair.slice(0, cut) === 's') route.slide = /^\d+$/.test(routeValue) ? Number(routeValue) : routeValue || null;
      if (pair.slice(0, cut) === 'lit') route.lit = routeValue || null;
    }
    if (!route.page) route.slide = null;
    if (route.slide === null) route.lit = null;
    return route;
  }
  frame.parseHash = parseHash;

  frame.href = function (route) {
    // The index: the bare address, or `#index` when the bare address opens a landing page (init).
    if (!route || !route.page) return VIEWER.model.meta.landing ? '#index' : '#';
    return '#p=' + encodeURIComponent(route.page) + (route.heading ? '&h=' + encodeURIComponent(route.heading) : '') +
      (route.slide !== null && route.slide !== undefined ? '&s=' + encodeURIComponent(route.slide) + (route.lit ? '&lit=' + encodeURIComponent(route.lit) : '') : '');
  };
  frame.absoluteHref = (route) => location.href.replace(/#.*$/, '') + frame.href(route);

  // Which movements are history entries: a picked jump (a link clicked or followed by `fd`, a
  // citation, a quick-open pick, `gg` `G`, the index) adds one, so Back returns to where the reader
  // was; a step (`[` `]`) replaces the current one, so the entry holds the latest heading. A jump
  // to the route already shown (its heading picked again in `fs`, its `#` clicked) replaces it
  // too: it lands on the heading again, but Back would only return to the same route. Before
  // adding, the entry being left keeps the reader's place (`state.scroll`), so Back returns to it
  // exactly, mid-section too. The route follows at once (a second key press right after reads the
  // new route, not the one the browser's 'hashchange' would deliver a moment later).
  //
  // `options.step`: replace the entry instead of adding one (only within the page; another page
  // is always a new entry).
  // `options.scroll`: the place the new entry holds. Without it the entry starts with no saved
  // place, so it lands on its heading until the reader scrolls (page.js saves the place). With
  // it, and the route unchanged (a citation, `gg` `G`), it is still a new entry, and no 'route'
  // event follows: the caller moves the reader there itself.
  frame.go = function (route, options) {
    const step = Boolean(options && options.step);
    const scroll = options && typeof options.scroll === 'number' ? options.scroll : null;
    const target = frame.href(route);
    const unchanged = target === (location.hash || '#');
    const replace = step || (unchanged && scroll === null);
    const push = !replace || (route.page || null) !== frame.route.page;
    const url = target === '#' ? location.pathname + location.search : target;
    const entryState = scroll === null ? null : { scroll: scroll };
    try {
      if (push) {
        history.replaceState({ scroll: document.getElementById('reader').scrollTop }, '');
        history.pushState(entryState, '', url);
      } else history.replaceState(entryState, '', url);
    } catch (error) {
      // a browser that refuses the History API here still navigates; 'hashchange' follows
      if (unchanged) frame.emit('route', { route: frame.route, previous: frame.route });
      else if (push) location.hash = target;
      else location.replace(target);
      return;
    }
    if (!unchanged) readRoute();
    else if (scroll === null) frame.emit('route', { route: frame.route, previous: frame.route });
  };

  // A plain click on a link to a route (a page link, `[[#slug]]`, the index) goes through
  // frame.go, a history entry even when it stays on the page.
  function onLinkClick(event) {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest && event.target.closest('a[href^="#"]');
    if (!link || link.target) return;
    event.preventDefault();
    frame.go(parseHash(link.getAttribute('href')));
  }

  const sameRoute = (first, second) => first.page === second.page && first.heading === second.heading && first.slide === second.slide &&
    (first.lit || null) === (second.lit || null);

  // A typed or clicked link outside frame.go: the hash changed under us. Back and Forward come
  // through onHistoryMove first, so the 'hashchange' after them finds the route already read.
  function readRoute() {
    const previous = frame.route;
    const route = parseHash(location.hash);
    if (sameRoute(route, previous)) return;
    frame.route = route;
    frame.emit('route', { route: route, previous: previous });
  }

  // Back and Forward ('popstate'): to another route, as readRoute; between two entries of one URL
  // (a citation, `gg` `G`) the route stays and only the place moves, so page.js is told anyway
  // and restores the entry's saved place.
  function onHistoryMove() {
    const route = parseHash(location.hash);
    if (sameRoute(route, frame.route)) frame.emit('route', { route: frame.route, previous: frame.route });
    else readRoute();
  }

  // ==== preferences: the reader's screen, not the link ====

  const PREFS_KEY = 'viewer-view';
  // 0.7 to 2 in steps of 0.05, rounded to 2 decimals so each step compares exactly.
  frame.SCALES = Array.from({ length: 27 }, (unused, step) => Math.round(70 + step * 5) / 100);
  frame.MENTIONS_MIN_WIDTH = 240;
  const PREF_DEFAULTS = { scale: 1, mentionsOpen: false, mentionsWidth: 380 };
  frame.prefs = Object.assign({}, PREF_DEFAULTS);

  // A saved scale from an older list of steps snaps to the closest one on this list.
  function nearestScale(savedScale) {
    return frame.SCALES.reduce((best, scale) => (Math.abs(scale - savedScale) < Math.abs(best - savedScale) ? scale : best));
  }

  function loadPrefs() {
    try {
      const saved = JSON.parse(localStorage.getItem(PREFS_KEY) || '{}');
      if (typeof saved.scale === 'number' && isFinite(saved.scale)) frame.prefs.scale = nearestScale(saved.scale);
      if (typeof saved.mentionsOpen === 'boolean') frame.prefs.mentionsOpen = saved.mentionsOpen;
      if (typeof saved.mentionsWidth === 'number' && saved.mentionsWidth >= frame.MENTIONS_MIN_WIDTH) frame.prefs.mentionsWidth = saved.mentionsWidth;
    } catch (error) {
      // storage blocked or garbled: the defaults hold
    }
  }

  frame.setPref = function (name, prefValue) {
    frame.prefs[name] = prefValue;
    try {
      localStorage.setItem(PREFS_KEY, JSON.stringify(frame.prefs));
    } catch (error) {
      // the change still holds for this page
    }
    frame.emit('prefs', { name: name });
  };

  // One step bigger (+1) or smaller (-1) on frame.SCALES, or back to 1 (0).
  frame.stepScale = function (direction) {
    const index = frame.SCALES.indexOf(frame.prefs.scale);
    const next = direction === 0 ? 1 : frame.SCALES[Math.max(0, Math.min(frame.SCALES.length - 1, index + direction))];
    frame.setPref('scale', next);
    frame.toast('Text size ' + Math.round(next * 100) + ' %');
  };

  // ==== a short message ====

  let toastTimer = null;
  frame.toast = function (message) {
    const toast = document.getElementById('toast');
    toast.textContent = message;
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (toast.hidden = true), 1600);
  };

  // `copiedText` onto the clipboard, then a toast: `copiedMessage`, or where the browser refuses,
  // `refusedMessage` (where else the reader finds it). The link of a heading's `#`, the file path of `cc`.
  frame.copyToClipboard = function (copiedText, copiedMessage, refusedMessage) {
    const copied = () => frame.toast(copiedMessage);
    const refused = () => frame.toast(refusedMessage);
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(copiedText).then(copied, refused);
    else refused();
  };

  frame.init = function () {
    loadPrefs();
    frame.route = parseHash(location.hash);
    // Opened with nothing in the address (the bare file, the bundle): schema.toml's [meta] landing page, named in the
    // address so a reload stays there. The index is then `#index` (frame.href), one `gh` or crumb click away.
    const landing = VIEWER.model.meta.landing;
    if (!location.hash.replace(/^#/, '') && landing && VIEWER.model.page(landing)) {
      frame.route = { page: landing, heading: null, slide: null, lit: null };
      try {
        history.replaceState(null, '', frame.href(frame.route));
      } catch (error) {
        // the page still shows; the address keeps no page
      }
    }
    window.addEventListener('popstate', onHistoryMove);
    window.addEventListener('hashchange', readRoute);
    document.addEventListener('click', onLinkClick);
  };
})();
