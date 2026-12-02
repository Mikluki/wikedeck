// ABOUTME: The view state and what every layer above shares: the route (page and heading) in the URL hash, the reader's preferences (text size, mentions pane) in localStorage, an event bus, and the DOM builder.
// ABOUTME: Entry point: WIKI.frame.init() at boot; .go(route), .href(route), .route, .prefs, .setPref(name, value), .on(event, handler), .el(tag, attrs, children).
(function () {
  'use strict';
  const WIKI = window.WIKI;
  const frame = (WIKI.frame = {});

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

  // `#p=<page id>&h=<heading slug>`; no `p` is the index. A change of page is a history entry, so
  // Back and Forward walk pages; a jump within the page replaces the entry, so the entry holds the
  // latest heading. The browser keeps them, frame.js only reads the hash.
  frame.route = { page: null, heading: null };

  function parseHash(hashText) {
    const route = { page: null, heading: null };
    for (const pair of hashText.replace(/^#/, '').split('&')) {
      const cut = pair.indexOf('=');
      if (cut < 0) continue;
      const routeValue = decodeURIComponent(pair.slice(cut + 1));
      if (pair.slice(0, cut) === 'p') route.page = routeValue || null;
      if (pair.slice(0, cut) === 'h') route.heading = routeValue || null;
    }
    return route;
  }

  frame.href = function (route) {
    if (!route || !route.page) return '#';
    return '#p=' + encodeURIComponent(route.page) + (route.heading ? '&h=' + encodeURIComponent(route.heading) : '');
  };
  frame.absoluteHref = (route) => location.href.replace(/#.*$/, '') + frame.href(route);

  // A new history entry for another page, the same entry for this page's headings; the route
  // follows at once (a second key press right after reads the new route, not the one the
  // browser's 'hashchange' would deliver a moment later). Either way the entry starts with no
  // saved place, so it lands on its heading until the reader scrolls (page.js saves the place).
  frame.go = function (route) {
    const target = frame.href(route);
    if (target === (location.hash || '#')) {
      frame.emit('route', { route: frame.route, previous: frame.route, again: true });
      return;
    }
    const samePage = (route.page || null) === frame.route.page;
    const url = target === '#' ? location.pathname + location.search : target;
    try {
      if (samePage) history.replaceState(null, '', url);
      else history.pushState(null, '', url);
    } catch (error) {
      // a browser that refuses the History API here still navigates; 'hashchange' follows
      if (samePage) location.replace(target);
      else location.hash = target;
      return;
    }
    readRoute();
  };

  // A plain click on a link to a route (a page link, `[[#slug]]`, the index) goes through
  // frame.go, so a jump within the page replaces the entry instead of adding one.
  function onLinkClick(event) {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest && event.target.closest('a[href^="#"]');
    if (!link || link.target) return;
    event.preventDefault();
    frame.go(parseHash(link.getAttribute('href')));
  }

  const sameRoute = (first, second) => first.page === second.page && first.heading === second.heading;

  // Back, Forward, a typed or clicked link: the hash changed under us.
  function readRoute() {
    const previous = frame.route;
    const route = parseHash(location.hash);
    if (sameRoute(route, previous)) return;
    frame.route = route;
    frame.emit('route', { route: route, previous: previous });
  }

  // ==== preferences: the reader's screen, not the link ====

  const PREFS_KEY = 'wiki-view';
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

  // The link to `route` onto the clipboard; where the browser refuses, it is in the address bar.
  frame.copyLink = function (route) {
    const link = frame.absoluteHref(route);
    const done = () => frame.toast('Link copied');
    const refused = () => frame.toast('Link is in the address bar');
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(link).then(done, refused);
    else refused();
  };

  frame.init = function () {
    loadPrefs();
    frame.route = parseHash(location.hash);
    window.addEventListener('hashchange', readRoute);
    document.addEventListener('click', onLinkClick);
  };
})();
