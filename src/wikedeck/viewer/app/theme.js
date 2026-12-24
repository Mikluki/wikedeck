// ABOUTME: The theme, light or dark, as data-theme on the root element (tokens.css holds both palettes): it follows the system setting until the reader toggles, and that choice is kept.
// ABOUTME: Entry point: loaded in the page's head so the first paint has the theme; VIEWER.theme.toggle(), .current(); a change calls every VIEWER.theme.onChange listener.
(function () {
  'use strict';
  const VIEWER = (window.VIEWER = window.VIEWER || {});
  const theme = (VIEWER.theme = { listeners: [] });
  const THEME_KEY = 'viewer-theme';
  const SYSTEM_DARK = window.matchMedia('(prefers-color-scheme: dark)');

  function savedTheme() {
    try {
      const saved = localStorage.getItem(THEME_KEY);
      return saved === 'light' || saved === 'dark' ? saved : null;
    } catch (error) {
      return null; // storage blocked: follow the system
    }
  }

  const systemTheme = () => (SYSTEM_DARK.matches ? 'dark' : 'light');
  let readerChose = savedTheme() !== null;

  theme.current = () => (document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light');
  theme.onChange = (listener) => theme.listeners.push(listener);

  function apply(themeName) {
    if (document.documentElement.dataset.theme === themeName) return;
    document.documentElement.dataset.theme = themeName;
    for (const listener of theme.listeners) listener(themeName);
  }

  theme.toggle = function () {
    const next = theme.current() === 'dark' ? 'light' : 'dark';
    readerChose = true;
    apply(next);
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch (error) {
      // the toggle still holds for this page
    }
  };

  document.documentElement.dataset.theme = savedTheme() || systemTheme();
  SYSTEM_DARK.addEventListener('change', () => {
    if (!readerChose) apply(systemTheme());
  });
})();
