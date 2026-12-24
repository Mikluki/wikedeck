// ABOUTME: Link hints, as Vimium's: `fd` puts a short label from the home-row letters on the links and citations the reader can see (in the reader, and in the mentions pane when it is open), one per destination, the first in reading order, and on the summary line of each details fold in view (a note, Mentioned by); typing a label clicks the link or citation, or opens or closes the fold.
// ABOUTME: Entry point: VIEWER.hints.show() (keys.js on `fd`), .hide(), .isActive(); while shown it takes every key first, and Esc, a letter matching no label, a scroll or a route change removes it.
(function () {
  'use strict';
  const VIEWER = window.VIEWER;
  const frame = VIEWER.frame;
  const el = frame.el;
  const hints = (VIEWER.hints = {});

  const HINT_LETTERS = 'sadfjklewcmpgh';
  // Where labels go: the reader and the mentions pane; never the top line. The heading's `#` mark
  // is not a link to follow here. A details fold (a note, Mentioned by) is labelled on its summary;
  // a heading fold (section.fold) is not a details, so gets none.
  const HINT_SCOPES = '#reader, #mentions-pane';
  const HINTED_SELECTOR = 'a[href]:not(.anchor), button.cite, details > summary';
  const FOLD_SUMMARY_SELECTOR = 'details > summary';
  const MODIFIER_KEYS = ['Shift', 'Control', 'Alt', 'Meta', 'CapsLock'];

  let hintOverlay = null; // the overlay while shown, else null
  let hintTargets = []; // { hinted, label, badge }: a link, a citation or a fold's summary
  let typedLabel = '';

  // `count` labels all of one length, the shortest that gives each its own: "s", "a", ... or "ss", "sa", ...
  function hintLabels(count) {
    let labelLength = 1;
    while (Math.pow(HINT_LETTERS.length, labelLength) < count) labelLength += 1;
    return Array.from({ length: count }, (unused, index) => {
      let label = '';
      for (let place = 0, rest = index; place < labelLength; place += 1, rest = Math.floor(rest / HINT_LETTERS.length)) {
        label = HINT_LETTERS[rest % HINT_LETTERS.length] + label;
      }
      return label;
    });
  }

  // Where a link, citation or summary starts on screen (its first line box), or null when the
  // reader cannot see it: in a fold or a closed details, or outside the window or any box that
  // clips it (a scrolled reader, a table box scrolled sideways).
  function visibleStart(hinted) {
    if (hinted.closest('[hidden]')) return null;
    if (hinted.checkVisibility && !hinted.checkVisibility({ visibilityProperty: true })) return null;
    const lineBox = hinted.getClientRects()[0];
    if (!lineBox || lineBox.width === 0 || lineBox.height === 0) return null;
    let visibleArea = { left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight };
    for (let ancestor = hinted.parentElement; ancestor && ancestor !== document.body; ancestor = ancestor.parentElement) {
      const clipStyle = getComputedStyle(ancestor);
      if (clipStyle.overflowX === 'visible' && clipStyle.overflowY === 'visible') continue;
      const clip = ancestor.getBoundingClientRect();
      visibleArea = {
        left: Math.max(visibleArea.left, clip.left), top: Math.max(visibleArea.top, clip.top),
        right: Math.min(visibleArea.right, clip.right), bottom: Math.min(visibleArea.bottom, clip.bottom)
      };
    }
    const middleX = lineBox.left + Math.min(lineBox.width, 8) / 2;
    const middleY = lineBox.top + lineBox.height / 2;
    if (middleX < visibleArea.left || middleX > visibleArea.right || middleY < visibleArea.top || middleY > visibleArea.bottom) return null;
    return { left: lineBox.left, top: lineBox.top };
  }

  // Where following it leads: a citation its References entry, a link its resolved URL (one page
  // and heading the same destination, another heading another); a fold's summary, its own fold.
  const destinationKey = (hinted) => (hinted.matches(FOLD_SUMMARY_SELECTOR) ? hinted.parentElement
    : hinted.matches('button.cite') ? 'ref:' + hinted.dataset.ref : 'url:' + hinted.href);

  hints.isActive = () => hintOverlay !== null;

  hints.hide = function () {
    if (!hintOverlay) return;
    hintOverlay.remove();
    hintOverlay = null;
    hintTargets = [];
    typedLabel = '';
    window.removeEventListener('keydown', onHintKey, true);
    document.removeEventListener('scroll', hints.hide, true);
    window.removeEventListener('resize', hints.hide);
  };

  hints.show = function () {
    hints.hide();
    const found = [];
    // Presenting, only the canvas: the page under it is out of sight.
    document.querySelectorAll(VIEWER.present.isActive() ? '#present' : HINT_SCOPES).forEach((scope) => {
      scope.querySelectorAll(HINTED_SELECTOR).forEach((hinted) => {
        const start = visibleStart(hinted);
        if (start) found.push({ hinted: hinted, start: start });
      });
    });
    if (!found.length) {
      frame.toast('No links, citations or folds in view');
      return;
    }
    // Top to bottom, then left to right; ones on one line (a pixel or two apart) count as one row.
    found.sort((first, second) => (Math.abs(first.start.top - second.start.top) > 3 ? first.start.top - second.start.top : first.start.left - second.start.left));
    // One label per destination, on the first in that order, across the page and the pane; one per fold.
    const seenDestinations = new Set();
    const labelled = found.filter((target) => {
      const destination = destinationKey(target.hinted);
      if (seenDestinations.has(destination)) return false;
      seenDestinations.add(destination);
      return true;
    });
    const labels = hintLabels(labelled.length);
    hintTargets = labelled.map((target, index) => ({
      hinted: target.hinted,
      label: labels[index],
      badge: el('span', { class: 'hint', style: { left: target.start.left + 'px', top: target.start.top + 'px' } })
    }));
    hintOverlay = el('div', { class: 'hints', 'aria-hidden': 'true' }, hintTargets.map((target) => target.badge));
    document.body.appendChild(hintOverlay);
    typedLabel = '';
    drawLabels();
    window.addEventListener('keydown', onHintKey, true);
    document.addEventListener('scroll', hints.hide, true);
    window.addEventListener('resize', hints.hide);
  };

  // Each badge shows its label, the typed part marked; a badge whose label does not start with
  // what is typed hides.
  function drawLabels() {
    for (const target of hintTargets) {
      const matches = target.label.startsWith(typedLabel);
      target.badge.hidden = !matches;
      if (matches) {
        frame.append(frame.clear(target.badge), [
          typedLabel ? el('span', { class: 'hint-typed', text: typedLabel }) : null,
          target.label.slice(typedLabel.length)
        ]);
      }
    }
  }

  // While shown, every key comes here first and none reaches keys.js: a letter narrows, Backspace
  // takes one back, anything else cancels. A key with Ctrl, Alt or Meta cancels and goes on.
  function onHintKey(event) {
    if (MODIFIER_KEYS.indexOf(event.key) >= 0) return;
    if (event.ctrlKey || event.metaKey || event.altKey) {
      hints.hide();
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    if (event.repeat) return; // the `d` of `fd` held down
    if (event.key === 'Backspace' && typedLabel) {
      typedLabel = typedLabel.slice(0, -1);
      drawLabels();
      return;
    }
    const typed = typedLabel + event.key.toLowerCase();
    const matching = event.key.length === 1 ? hintTargets.filter((target) => target.label.startsWith(typed)) : [];
    if (!matching.length) {
      hints.hide();
      return;
    }
    if (matching.length === 1 && matching[0].label === typed) {
      const hinted = matching[0].hinted;
      hints.hide();
      if (hinted.matches(FOLD_SUMMARY_SELECTOR)) hinted.parentElement.open = !hinted.parentElement.open; // no route, no history entry
      else hinted.click(); // a plain click: a route goes through frame.js, an outside link opens its new tab, a citation goes to its References entry
      return;
    }
    typedLabel = typed;
    drawLabels();
  }

  frame.on('route', () => hints.hide());
})();
