/* Thème clair / sombre — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $$, GT, t } = AC;

  /* ---------------------------------------------------------------- apparence */
  const THEME_KEY = 'gt_theme';
  GT.theme = function () {
    try { return localStorage.getItem(THEME_KEY) === 'dark' ? 'dark' : 'light'; } catch (e) { return 'light'; }
  };
  GT.setTheme = function (theme) {
    const value = theme === 'dark' ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', value);
    try { localStorage.setItem(THEME_KEY, value); } catch (e) { /* stockage indisponible */ }
    GT.updateThemeButtons();
  };
  GT.toggleTheme = function () { GT.setTheme(GT.theme() === 'dark' ? 'light' : 'dark'); };
  GT.updateThemeButtons = function () {
    const current = GT.theme();
    $$('[data-theme-choice]').forEach(b => {
      const on = b.dataset.themeChoice === current;
      b.setAttribute('aria-selected', on ? 'true' : 'false');
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    $$('[data-theme-toggle]').forEach(b => {
      const dark = current === 'dark';
      b.setAttribute('aria-pressed', dark ? 'true' : 'false');
      const label = t(dark ? 'Thème clair' : 'Thème sombre');
      b.title = label;
      b.setAttribute('aria-label', label);
      b.innerHTML = GT.icon(dark ? 'sun' : 'moon');
    });
  };


  Object.assign(AC, { THEME_KEY });
})();
