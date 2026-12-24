// ABOUTME: Quick-open, one box in two modes: `pages` matches page titles, ids and kinds (every word a substring, else the letters in order; a title match first), `headings` matches headings' own text (every word a substring); arrows or Shift-J Shift-K move, Enter goes, Tab (or Shift-Tab) switches mode keeping the query, Esc closes.
// ABOUTME: Entry point: VIEWER.quickOpen.mount(dialog) once; .open('pages') (`ff`, `/`, the top line's "Jump to"), .open('headings') (`fs`, Ctrl-K), .isOpen().
(function () {
  'use strict';
  const VIEWER = window.VIEWER;
  const model = VIEWER.model;
  const frame = VIEWER.frame;
  const el = frame.el;
  const quickOpen = (VIEWER.quickOpen = {});

  const MAX_RESULTS = 60;
  // What each mode searches and says. `hereFirst`: this page's entries first among equals (and
  // first in the list when nothing is typed); `fuzzy`: the letters in order when no word matches.
  const MODES = {
    pages: { placeholder: 'Jump to a page', hint: 'page titles and kinds · Tab: headings', fuzzy: true, hereFirst: false },
    headings: { placeholder: 'Jump to a heading', hint: "headings only, this page's first · Tab: pages", fuzzy: false, hereFirst: true }
  };
  let dialog = null;
  let input = null;
  let list = null;
  let modeHint = null;
  let mode = 'pages';
  let results = [];
  let active = 0;

  // Lower is better; null is no match. Every word of the query must occur in the entry; a word at
  // the start of a word of the entry beats one inside it, and the label holding the whole query
  // beats the rest of the entry (a page's id or kind) holding it, so a title match ranks above a
  // kind-only one.
  function substringScore(entry, query, words) {
    let total = 0;
    for (const word of words) {
      const at = entry.haystack.indexOf(word);
      if (at < 0) return null;
      total += at === 0 ? 0 : /[\s\-(]/.test(entry.haystack[at - 1]) ? 1 : 3;
    }
    if (!query) return total;
    const label = model.plainText(entry.label).toLowerCase();
    if (label.startsWith(query)) total -= 20;
    else if (label.indexOf(query) >= 0) total -= 10;
    return total;
  }

  // The query's letters in order anywhere in the entry, scored by how spread out they are.
  function fuzzyScore(entry, letters) {
    let at = -1;
    let gaps = 0;
    for (const letter of letters) {
      const next = entry.haystack.indexOf(letter, at + 1);
      if (next < 0) return null;
      if (at >= 0) gaps += next - at - 1;
      at = next;
    }
    return 100 + gaps;
  }

  // Nothing typed, every entry scores the same: `pages` lists every page in index order,
  // `headings` this page's headings in order, then every other page's.
  function search(text) {
    const query = text.trim().toLowerCase();
    const settings = MODES[mode];
    const entries = model.entries[mode];
    const words = query ? query.split(/\s+/) : [];
    let scored = [];
    entries.forEach((entry, order) => {
      const score = substringScore(entry, query, words);
      if (score !== null) scored.push({ entry, score, order });
    });
    if (!scored.length && query && settings.fuzzy) {
      const letters = query.replace(/\s+/g, '');
      entries.forEach((entry, order) => {
        const score = fuzzyScore(entry, letters);
        if (score !== null) scored.push({ entry, score, order });
      });
    }
    const here = settings.hereFirst ? frame.route.page : undefined;
    scored.sort((first, second) => first.score - second.score ||
      (second.entry.pageId === here) - (first.entry.pageId === here) || first.order - second.order);
    return scored.slice(0, MAX_RESULTS).map((scoredEntry) => scoredEntry.entry);
  }

  function itemFor(entry, index) {
    const page = model.page(entry.pageId);
    return el('li', {
      role: 'option', id: 'quick-item-' + index, class: 'quick-item' + (entry.heading ? ' level-' + entry.level : ''),
      'aria-selected': index === active ? 'true' : 'false', 'data-index': String(index),
      onmousemove: () => setActive(index), onclick: () => choose(index)
    }, [
      el('span', { class: 'kind-dot', style: { '--kind': model.kindColour(page.kind) }, 'aria-hidden': 'true' }),
      entry.heading ? el('span', { class: 'quick-mark', text: '#', 'aria-hidden': 'true' }) : null,
      el('span', { class: 'quick-label', html: VIEWER.markdown.mathHtml(entry.label) }),
      el('span', { class: 'quick-context', html: VIEWER.markdown.mathHtml(model.unlinked(entry.context)) })
    ]);
  }

  function renderResults() {
    results = search(input.value);
    active = Math.min(active, Math.max(0, results.length - 1));
    frame.clear(list);
    if (!results.length) frame.append(list, el('li', { class: 'quick-none', text: 'Nothing matches.' }));
    frame.append(list, results.map(itemFor));
    input.setAttribute('aria-activedescendant', results.length ? 'quick-item-' + active : '');
  }

  function setActive(index) {
    if (index === active || !results.length) return;
    const previous = list.querySelector('[data-index="' + active + '"]');
    if (previous) previous.setAttribute('aria-selected', 'false');
    active = (index + results.length) % results.length;
    const current = list.querySelector('[data-index="' + active + '"]');
    current.setAttribute('aria-selected', 'true');
    current.scrollIntoView({ block: 'nearest' });
    input.setAttribute('aria-activedescendant', 'quick-item-' + active);
  }

  function choose(index) {
    const entry = results[index];
    if (!entry) return;
    dialog.close();
    frame.go({ page: entry.pageId, heading: entry.heading });
  }

  function onKey(event) {
    // Shift-J Shift-K move as the arrows do: search ignores case, so a capital J or K is never typed.
    const shiftLetter = event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey ? event.key.toLowerCase() : '';
    if (event.key === 'ArrowDown' || shiftLetter === 'j') setActive(active + 1);
    else if (event.key === 'ArrowUp' || shiftLetter === 'k') setActive(active - 1);
    else if (event.key === 'PageDown') setActive(Math.min(results.length - 1, active + 8));
    else if (event.key === 'PageUp') setActive(Math.max(0, active - 8));
    else if (event.key === 'Enter') choose(active);
    else if (event.key === 'Tab') showMode(mode === 'pages' ? 'headings' : 'pages'); // Shift-Tab too: two modes, one toggle
    else return;
    event.preventDefault();
  }

  quickOpen.isOpen = () => !!(dialog && dialog.open);

  // Sets the mode and everything that names it, then searches the query as typed in it.
  function showMode(shownMode) {
    mode = shownMode;
    const settings = MODES[mode];
    dialog.dataset.mode = mode;
    dialog.setAttribute('aria-label', settings.placeholder);
    input.placeholder = settings.placeholder;
    input.setAttribute('aria-label', settings.placeholder);
    modeHint.textContent = settings.hint;
    active = 0;
    renderResults();
  }

  // `openMode`: 'pages' or 'headings'.
  quickOpen.open = function (openMode) {
    if (dialog.open) return;
    input.value = '';
    showMode(openMode);
    dialog.showModal();
    input.focus();
  };

  quickOpen.mount = function (dialogElement) {
    dialog = dialogElement;
    input = dialog.querySelector('input');
    list = dialog.querySelector('ul');
    modeHint = dialog.querySelector('.quick-mode-hint');
    input.addEventListener('input', () => {
      active = 0;
      renderResults();
    });
    input.addEventListener('keydown', onKey);
    // A click on the backdrop (outside the box) closes it, as Esc does.
    dialog.addEventListener('click', (event) => {
      if (event.target === dialog) dialog.close();
    });
  };
})();
