// ABOUTME: The keyboard: `ff` and `/` quick-open's pages, `fs` and Ctrl-K its headings, `j` `k` scroll a few lines (held: smoothly on), `u` `d` half a page, `gg` `G` start and end, `gm` the mentions pane, `gh` the index, `[` `]` previous and next heading (the ones not folded away), `zm` `zl` fold and unfold all, `za` the fold at the reader's top, `H` `L` back and forward, `+` `-` `0` text size, `t` light or dark, `?` the list of keys.
// ABOUTME: Entry point: WIKI.keys.mount(keysDialog) once; the top line's buttons call the same actions.
(function () {
  'use strict';
  const WIKI = window.WIKI;
  const frame = WIKI.frame;
  const keys = (WIKI.keys = {});

  let keysDialog = null;

  // The body's headings a reader can see: none inside a fold.
  const shownHeadings = () => Array.from(document.querySelectorAll('#page .page-body [data-slug]')).filter((heading) => !heading.closest('[hidden]'));

  // Where the reader is among `headings`: `at`, the index of the heading at the reader's top (-1
  // above the first); `exact`, true when the reader is at that heading rather than partway under it.
  function readerPlace(headings) {
    const reader = document.getElementById('reader');
    const top = reader.getBoundingClientRect().top;
    const offsets = headings.map((heading) => heading.getBoundingClientRect().top - top);
    // A heading jumped to rests its scroll-margin below the top (none for an h2, a few px for the
    // smaller ones); a little more is still "at" it.
    const rest = headings.map((heading) => (parseFloat(getComputedStyle(heading).scrollMarginTop) || 0) + 8);
    // Where the reader is: the route's heading while it is in the upper half (near the page's end
    // it cannot reach the top), else the last heading at or above the top (slack for scroll-margin).
    // A jump still landing counts as there.
    let at = headings.findIndex((heading) => heading.dataset.slug === (WIKI.page.landing || frame.route.heading));
    const exact = at >= 0 && (WIKI.page.landing !== null || (offsets[at] > -10 && offsets[at] < reader.clientHeight / 2));
    if (!exact) {
      at = -1;
      offsets.forEach((offset, index) => {
        if (offset <= rest[index]) at = index;
      });
    }
    return { at: at, exact: exact, offsets: offsets };
  }

  // The heading at the top of the reader, or null (above the first, or not on a page).
  function headingAtTop() {
    const headings = shownHeadings();
    if (!headings.length || !frame.route.page) return null;
    const where = readerPlace(headings);
    return where.at >= 0 ? headings[where.at] : null;
  }

  // The heading after (+1) or before (-1) the one at the top of the reader; the first or none at the ends.
  function stepHeading(direction) {
    const headings = shownHeadings();
    if (!headings.length || !frame.route.page) return;
    const { at, exact, offsets } = readerPlace(headings);
    // `[` from partway under a heading goes back to that heading first.
    const next = direction > 0 ? at + 1 : exact || at < 0 || offsets[at] > -10 ? at - 1 : at;
    if (next < 0 || next >= headings.length) return;
    frame.go({ page: frame.route.page, heading: headings[next].dataset.slug });
  }

  // ==== scrolling: j and k, u and d, gg and G ====

  // One scroll run at a time: a press scrolls its distance smoothly at its speed; a held j or k
  // runs on at the same speed until the key comes up.
  // j and k: SCROLL_LINES lines of page text a press, SCROLL_LINES_PER_SECOND held.
  // u and d: half the reader's height a press, as nvim's Ctrl-u Ctrl-d, in HALF_PAGE_SECONDS;
  // held, the key's repeat adds the next half page as the last one ends.
  const SCROLL_LINES = 4;
  const SCROLL_LINES_PER_SECOND = 34;
  const HALF_PAGE_SECONDS = 0.15;
  let scrollRun = null; // { direction, held, distance, speed, travelled, position, lastTime }; distance px, speed px/s
  let scrollFramePending = false;

  const pageLineHeight = () => parseFloat(getComputedStyle(document.getElementById('page')).lineHeight) || 24;

  function requestScrollFrame() {
    if (scrollFramePending) return;
    scrollFramePending = true;
    requestAnimationFrame(scrollFrame);
  }

  function scrollFrame(time) {
    scrollFramePending = false;
    const reader = document.getElementById('reader');
    const run = scrollRun;
    if (!run) return;
    const elapsed = run.lastTime === null ? 16 : Math.min(50, time - run.lastTime);
    run.lastTime = time;
    let step = run.speed * elapsed / 1000;
    // Released: finish the press's distance, never back; a run held past it stops where it is.
    if (!run.held) step = Math.max(0, Math.min(step, run.distance - run.travelled));
    const bottom = reader.scrollHeight - reader.clientHeight;
    run.position = Math.max(0, Math.min(bottom, run.position + run.direction * step));
    run.travelled += step;
    reader.scrollTop = run.position;
    const atEnd = run.direction > 0 ? run.position >= bottom : run.position <= 0;
    if (atEnd || (!run.held && run.travelled >= run.distance)) scrollRun = null;
    else requestScrollFrame();
  }

  // j and k: held until the key comes up.
  function startScroll(direction) {
    const reader = document.getElementById('reader');
    const lineHeight = pageLineHeight();
    const distance = SCROLL_LINES * lineHeight;
    const speed = SCROLL_LINES_PER_SECOND * lineHeight;
    if (scrollRun && scrollRun.direction === direction) {
      // pressed again before the last press finished: SCROLL_LINES more from here
      Object.assign(scrollRun, { held: true, distance: distance, speed: speed, travelled: 0 });
    } else {
      scrollRun = { direction: direction, held: true, distance: distance, speed: speed, travelled: 0, position: reader.scrollTop, lastTime: null };
    }
    requestScrollFrame();
  }

  // u and d: half a page more than what is left of a run the same way; a repeat waits until less
  // than half a page is left, so a held key steps by half pages at the scroll's own speed.
  function scrollHalfPage(direction, repeat) {
    const reader = document.getElementById('reader');
    const halfPage = reader.clientHeight / 2;
    const speed = halfPage / HALF_PAGE_SECONDS;
    if (scrollRun && scrollRun.direction === direction) {
      const left = Math.max(0, scrollRun.distance - scrollRun.travelled);
      if (repeat && left >= halfPage) return;
      Object.assign(scrollRun, { held: false, distance: left + halfPage, speed: speed, travelled: 0 });
    } else {
      if (repeat && scrollRun) return; // the other way's run still has the screen
      scrollRun = { direction: direction, held: false, distance: halfPage, speed: speed, travelled: 0, position: reader.scrollTop, lastTime: null };
    }
    requestScrollFrame();
  }

  function stopScroll() {
    if (scrollRun) scrollRun.held = false;
  }

  // The end of the content: the last line of the page above the bottom of the reader, not the
  // blank run-out below it (page.css .page::after, there so a jump can bring the last heading up).
  function scrollToEnd() {
    const reader = document.getElementById('reader');
    const last = document.getElementById('page').lastElementChild;
    if (!last) return;
    scrollRun = null;
    const contentBottom = last.getBoundingClientRect().bottom - reader.getBoundingClientRect().top + reader.scrollTop;
    reader.scrollTop = Math.max(0, contentBottom + pageLineHeight() - reader.clientHeight);
  }

  function scrollToStart() {
    scrollRun = null;
    document.getElementById('reader').scrollTop = 0;
  }

  keys.showKeys = () => (keysDialog.open ? keysDialog.close() : keysDialog.showModal());

  // A prefix (`g`, `f`, `z`) only starts a pair: the second key within PREFIX_WAIT_MS picks the action;
  // Esc or any other key cancels.
  const PREFIX_WAIT_MS = 1000;
  const PREFIX_ACTIONS = {
    g: { g: () => scrollToStart(), m: () => WIKI.mentionsPane.toggle(), h: () => frame.go({ page: null }) },
    f: { f: () => WIKI.quickOpen.open('pages'), s: () => WIKI.quickOpen.open('headings') },
    z: {
      m: () => WIKI.page.foldAll(headingAtTop()),
      l: () => WIKI.page.unfoldAll(headingAtTop()),
      a: () => {
        const heading = headingAtTop();
        if (heading) WIKI.page.toggleFold(heading);
      }
    }
  };
  const MODIFIER_KEYS = ['Shift', 'Control', 'Alt', 'Meta', 'CapsLock'];
  let prefixKey = null; // the prefix waiting for its second key
  let prefixTimer = null;

  function clearPrefix() {
    clearTimeout(prefixTimer);
    prefixTimer = null;
    prefixKey = null;
  }

  function startPrefix(key) {
    prefixKey = key;
    prefixTimer = setTimeout(clearPrefix, PREFIX_WAIT_MS);
  }

  const ACTIONS = {
    '/': () => WIKI.quickOpen.open('pages'),
    j: () => startScroll(1),
    k: () => startScroll(-1),
    d: (event) => scrollHalfPage(1, event.repeat),
    u: (event) => scrollHalfPage(-1, event.repeat),
    G: () => scrollToEnd(),
    H: () => history.back(),
    L: () => history.forward(),
    '+': () => frame.stepScale(1),
    '=': () => frame.stepScale(1),
    '-': () => frame.stepScale(-1),
    0: () => frame.stepScale(0),
    ']': () => stepHeading(1),
    '[': () => stepHeading(-1),
    t: () => WIKI.theme.toggle(),
    '?': () => keys.showKeys()
  };

  function onKey(event) {
    if (MODIFIER_KEYS.indexOf(event.key) >= 0) return; // Shift on its way to `G` keeps a `g` waiting
    const prefixed = prefixKey;
    clearPrefix();
    if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      if (!WIKI.quickOpen.isOpen()) WIKI.quickOpen.open('headings');
      return;
    }
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.target.closest && event.target.closest('input, textarea, select, [contenteditable]')) return;
    if (document.querySelector('dialog[open]') && event.key !== '?') return;
    if (prefixed) {
      event.preventDefault();
      const prefixAction = PREFIX_ACTIONS[prefixed][event.key];
      if (prefixAction) prefixAction();
      return;
    }
    if (PREFIX_ACTIONS[event.key]) {
      event.preventDefault();
      startPrefix(event.key);
      return;
    }
    const action = ACTIONS[event.key];
    if (!action) return;
    event.preventDefault();
    if (event.repeat && (event.key === 'j' || event.key === 'k')) return; // held, the scroll runs on by itself
    action(event);
  }

  function onKeyUp(event) {
    if (event.key === 'j' || event.key === 'k' || event.key === 'J' || event.key === 'K') stopScroll();
  }

  keys.mount = function (dialogElement) {
    keysDialog = dialogElement;
    keysDialog.addEventListener('click', (event) => {
      if (event.target === keysDialog || event.target.closest('.dialog-close')) keysDialog.close();
    });
    document.addEventListener('keydown', onKey);
    document.addEventListener('keyup', onKeyUp);
    window.addEventListener('blur', stopScroll);
  };
})();
