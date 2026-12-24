// ABOUTME: The keyboard: `ff` and `/` quick-open's pages, `fs` and Ctrl-K its headings, `fd` link hints (hints.js), `j` `k` scroll a few lines (held: smoothly on), `u` `d` half a page, `gg` `G` start and end, `gm` the mentions pane, `gh` the index, `[` `]` previous and next heading (the ones not folded away), `zm` `zl` fold and unfold all, `za` the fold being read (a folded heading at the top, else the last heading above a quarter of the way down; that heading shows its `#`), `H` `L` back and forward, `cc` the page's file path onto the clipboard, `+` `-` `0` text size, `t` light or dark, `p` present mode in or out, `?` the list of keys; presenting, → ↓ Space PageDown forward and ← ↑ PageUp Shift-Space back along the talk, `g` `G` its first and last stop.
// ABOUTME: Entry point: VIEWER.keys.mount(keysDialog) once; the top line's buttons call the same actions.
(function () {
  'use strict';
  const VIEWER = window.VIEWER;
  const frame = VIEWER.frame;
  const keys = (VIEWER.keys = {});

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
    let at = headings.findIndex((heading) => heading.dataset.slug === (VIEWER.page.landing || frame.route.heading));
    const exact = at >= 0 && (VIEWER.page.landing !== null || (offsets[at] > -10 && offsets[at] < reader.clientHeight / 2));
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

  // Where `za` reads from: this fraction of the reader's height below its top. A heading just
  // below the top is the one being read; a section's text at the top with its heading above it
  // is still that section's.
  const READING_LINE_FRACTION = 0.25;

  // The heading `za` toggles, or null (above the first, or not on a page): a folded heading at
  // the reader's top (the slack readerPlace allows), so `za` `za` folds then reopens; else the
  // section being read, the last shown heading whose top is at or above the reading line (the
  // innermost, so an h3 under an h2 is the h3). The route's heading counts no more than any other.
  // The page marks it (markZaTarget below).
  function zaTarget() {
    const headings = shownHeadings();
    if (!headings.length || !frame.route.page) return null;
    const reader = document.getElementById('reader');
    const readerTop = reader.getBoundingClientRect().top;
    const foldedAtTop = headings.find((heading) => {
      const offset = heading.getBoundingClientRect().top - readerTop;
      const slack = (parseFloat(getComputedStyle(heading).scrollMarginTop) || 0) + 8;
      return Math.abs(offset) <= slack && VIEWER.page.isFolded(heading);
    });
    if (foldedAtTop) return foldedAtTop;
    const readingLine = readerTop + reader.clientHeight * READING_LINE_FRACTION;
    let readHeading = null;
    for (const heading of headings) if (heading.getBoundingClientRect().top <= readingLine) readHeading = heading;
    return readHeading;
  }

  // The za-target mark: the heading zaTarget() picks shows its `#` (page.css .za-target), kept up
  // to date at most once a frame after a scroll, a render, or a fold changing (any `hidden` in the
  // page: the keys, a click, find-in-page).
  let zaTargetFramePending = false;

  function markZaTarget() {
    zaTargetFramePending = false;
    const target = zaTarget();
    document.querySelectorAll('.za-target').forEach((heading) => heading !== target && heading.classList.remove('za-target'));
    if (target) target.classList.add('za-target');
  }

  function requestZaTargetMark() {
    if (zaTargetFramePending) return;
    zaTargetFramePending = true;
    requestAnimationFrame(markZaTarget);
  }

  // The heading after (+1) or before (-1) the one at the top of the reader; the first or none at the ends.
  function stepHeading(direction) {
    const headings = shownHeadings();
    if (!headings.length || !frame.route.page) return;
    const { at, exact, offsets } = readerPlace(headings);
    // `[` from partway under a heading goes back to that heading first.
    const next = direction > 0 ? at + 1 : exact || at < 0 || offsets[at] > -10 ? at - 1 : at;
    if (next < 0 || next >= headings.length) return;
    frame.go({ page: frame.route.page, heading: headings[next].dataset.slug }, { step: true });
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

  // What j k d u scroll: the reader, or presenting, the reference part's box on the canvas.
  const scrollBox = () => VIEWER.present.scrollBox() || document.getElementById('reader');

  function scrollFrame(time) {
    scrollFramePending = false;
    const reader = scrollBox();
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
    const reader = scrollBox();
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
    const reader = scrollBox();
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
    const scroll = Math.round(Math.max(0, Math.min(reader.scrollHeight - reader.clientHeight, contentBottom + pageLineHeight() - reader.clientHeight)));
    frame.go(frame.route, { scroll: scroll }); // a history entry of its own, as gg's
    reader.scrollTop = scroll;
  }

  // A history entry of its own (same URL), so Back returns to where the reader was.
  function scrollToStart() {
    scrollRun = null;
    frame.go(frame.route, { scroll: 0 });
    document.getElementById('reader').scrollTop = 0;
  }

  // `cc`: the shown page's file path (its `source`, data/pages/<kind>/<id>.md), on the index the
  // pages directory; absolute where the build gave the repo root (site/data), from the repo root
  // in the bundle (which does not carry it).
  function copyFilePath() {
    const meta = VIEWER.model.meta;
    const shown = frame.route.page ? VIEWER.model.page(frame.route.page) : null;
    const repoPath = shown ? shown.source : meta.pages_dir;
    const filePath = meta.repo_root ? meta.repo_root + '/' + repoPath : repoPath;
    frame.copyToClipboard(filePath, 'Path copied', 'Clipboard refused; the path: ' + filePath);
  }

  keys.showKeys = () => (keysDialog.open ? keysDialog.close() : keysDialog.showModal());

  // A prefix (`g`, `f`, `z`, `c`) only starts a pair: the second key within PREFIX_WAIT_MS picks the action;
  // Esc or any other key cancels.
  const PREFIX_WAIT_MS = 1000;
  const PREFIX_ACTIONS = {
    g: { g: () => scrollToStart(), m: () => VIEWER.mentionsPane.toggle(), h: () => frame.go({ page: null }) },
    f: { f: () => VIEWER.quickOpen.open('pages'), s: () => VIEWER.quickOpen.open('headings'), d: () => VIEWER.hints.show() },
    z: {
      m: () => VIEWER.page.foldAll(headingAtTop()),
      l: () => VIEWER.page.unfoldAll(headingAtTop()),
      a: () => {
        const heading = zaTarget();
        if (heading) VIEWER.page.toggleFold(heading);
      }
    },
    c: { c: () => copyFilePath() }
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
    '/': () => VIEWER.quickOpen.open('pages'),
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
    t: () => VIEWER.theme.toggle(),
    p: () => VIEWER.present.toggle(),
    '?': () => keys.showKeys()
  };

  // Presenting: the talk's keys, as Slidev's (a clicker sends PageDown and PageUp), and of the
  // reading keys only those that make sense over the canvas; the rest would act on the page under it.
  const PRESENT_ACTIONS = {
    ArrowRight: () => VIEWER.present.step(1),
    ArrowDown: () => VIEWER.present.step(1),
    PageDown: () => VIEWER.present.step(1),
    ' ': (event) => VIEWER.present.step(event.shiftKey ? -1 : 1),
    ArrowLeft: () => VIEWER.present.step(-1),
    PageUp: () => VIEWER.present.step(-1),
    ArrowUp: () => VIEWER.present.step(-1),
    // A single `g` here, not reading mode's `gg`: presenting, no `g` pair (gg gm gh) is active.
    g: () => VIEWER.present.jump(-1),
    G: () => VIEWER.present.jump(1)
  };
  const PRESENT_READING_KEYS = ['/', 'H', 'L', 't', 'p', '?'];
  const PRESENT_SCROLL_KEYS = ['j', 'k', 'd', 'u']; // only while a reference part scrolls on the canvas
  const PRESENT_PREFIXES = ['f'];

  function onKey(event) {
    if (MODIFIER_KEYS.indexOf(event.key) >= 0) return; // Shift on its way to `G` keeps a `g` waiting
    const prefixed = prefixKey;
    clearPrefix();
    if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      if (!VIEWER.quickOpen.isOpen()) VIEWER.quickOpen.open('headings');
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
    if (VIEWER.present.isActive()) {
      const presentAction = PRESENT_ACTIONS[event.key];
      if (presentAction) {
        event.preventDefault();
        presentAction(event);
        return;
      }
      const allowed = PRESENT_READING_KEYS.includes(event.key) || PRESENT_PREFIXES.includes(event.key) ||
        (PRESENT_SCROLL_KEYS.includes(event.key) && VIEWER.present.scrollBox());
      if (!allowed) return;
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
    document.getElementById('reader').addEventListener('scroll', requestZaTargetMark, { passive: true });
    frame.on('shown', requestZaTargetMark);
    new MutationObserver(requestZaTargetMark).observe(document.getElementById('page'), { attributeFilter: ['hidden'], subtree: true });
  };
})();
