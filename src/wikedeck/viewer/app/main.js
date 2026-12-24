// ABOUTME: Boots the viewer: reads window.GRAPH, builds the model and the deck, reads the route and preferences, mounts the page, present mode, quick-open, the mentions pane and the keys, and wires the top line.
// ABOUTME: Entry point: runs on load (the last script); no graph shows one message instead of the page, and a failed rebuild (`wikedeck serve`) shows its errors over the last good one.
(function () {
  'use strict';
  const VIEWER = window.VIEWER;
  const frame = VIEWER.frame;

  function fatal(message) {
    const box = document.getElementById('fatal');
    box.hidden = false;
    box.textContent = message;
  }

  function showBuildErrors(errors) {
    if (!errors || !errors.length) return;
    const banner = document.getElementById('errors');
    frame.append(frame.clear(banner), [
      frame.el('div', { class: 'error-head' }, [
        frame.el('strong', { text: 'Build failed: ' + errors.length + ' error' + (errors.length === 1 ? '' : 's') + '.' }),
        frame.el('span', { text: window.GRAPH ? ' Showing the last good build.' : '' }),
        frame.el('button', { type: 'button', class: 'icon-button', 'aria-label': 'Dismiss', text: '×', onclick: () => (banner.hidden = true) })
      ]),
      frame.el('ul', null, errors.slice(0, 30).map((error) => frame.el('li', { text: error })))
    ]);
    banner.hidden = false;
  }

  function applyScale() {
    document.documentElement.style.setProperty('--scale', String(frame.prefs.scale));
  }

  function boot() {
    if (!window.GRAPH || !Array.isArray(window.GRAPH.pages)) {
      fatal('No deck data. Run wikedeck build (or wikedeck serve) in the content repository first.' + ((window.GRAPH_ERRORS || []).length ? '\n\n' + window.GRAPH_ERRORS.join('\n') : ''));
      return;
    }
    VIEWER.model.build(window.GRAPH);
    VIEWER.deck.build();
    frame.init();
    applyScale();
    frame.on('prefs', (detail) => detail.name === 'scale' && applyScale());

    document.getElementById('open-search').addEventListener('click', () => VIEWER.quickOpen.open('pages'));
    document.getElementById('open-present').addEventListener('click', () => VIEWER.present.toggle());
    document.getElementById('toggle-theme').addEventListener('click', () => VIEWER.theme.toggle());
    document.getElementById('open-keys').addEventListener('click', () => VIEWER.keys.showKeys());

    VIEWER.quickOpen.mount(document.getElementById('quick-open'));
    VIEWER.keys.mount(document.getElementById('keys'));
    VIEWER.mentionsPane.mount(document.getElementById('mentions-pane'), document.getElementById('mentions-divider'), document.getElementById('layout'));
    VIEWER.page.mount(document.getElementById('reader'), document.getElementById('page'), document.getElementById('crumb'));
    VIEWER.present.mount(document.getElementById('present')); // after the page: its canvas takes the focus the page's render gives the reader
    showBuildErrors(window.GRAPH_ERRORS);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
