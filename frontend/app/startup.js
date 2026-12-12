/* Démarrage de l'application (GT.start) — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, GT, esc, raw, render } = AC;

  /* ------------------------------------------------------------------- démarrage */
  GT.start = async function () {
    const appEl = $('#app');
    const mainEl = $('#main');
    if (appEl) appEl.hidden = false;
    if (!GT.meta) {
      GT.meta = {
        today: new Date().toISOString().slice(0, 10),
        language: 'fr',
        farm: {},
        assistant_enabled: true,
      };
    }
    GT.setTheme(GT.theme());
    GT.navStartCollapsed = true; // menu latéral : sections fermées au démarrage
    GT.buildTitlebar();
    GT.buildNav();

    try {
      await Bridge.init();
      GT.host = Bridge.hasHost();
      GT.meta = await Bridge.call('meta');
      I18N.setLang(GT.meta.language === 'ar' ? 'ar' : 'fr');
      GT.setTheme(GT.theme());
      if (GT.addons && GT.addons.init) await GT.addons.init().catch(() => {});
      GT.buildTitlebar();
      GT.buildNav();
      GT.setAssistantEnabled(GT.meta.assistant_enabled !== false);
      await render();
      GT.navStartCollapsed = false; // fin de la phase de démarrage : l'état des sections est de nouveau persisté
      GT.loadBadge();
      if (GT.host) {
        Bridge.on('stateChanged', raw => { try { GT.applyWindowState(!!(JSON.parse(raw) || {}).maximized); } catch (e) { /* ignoré */ } });
        try { const state = await Bridge.host('window_state'); GT.applyWindowState(!!(state || {}).maximized); } catch (e) { /* ignoré */ }
        await GT.reportTitlebar();                    // zones de drag avant l'affichage de la fenêtre
      }
      Bridge.call('ready').catch(() => {});          // signale à Python que l'interface est affichée
      setTimeout(() => GT.pollHeartbeat(false), 1500);
      const hbSecs = Math.max(15, Number((GT.meta && GT.meta.notif_interval) || 30));
      if (AC.hbTimer) clearInterval(AC.hbTimer);
      AC.hbTimer = setInterval(() => GT.pollHeartbeat(false), hbSecs * 1000);
      GT.watchNotifications();                       // amorce sans alerte
      if (GT._notifTimer) clearInterval(GT._notifTimer);
      GT._notifTimer = setInterval(() => GT.watchNotifications(), Math.max(10, hbSecs) * 1000);
    } catch (e) {
      const trace = Bridge.getLastTrace ? Bridge.getLastTrace() : '';
      const detail = [e && e.message ? e.message : 'Erreur inconnue', trace ? `trace: ${trace}` : ''].filter(Boolean).join(' · ');
      if (mainEl) {
        mainEl.innerHTML = `<div class="empty-state" style="margin:48px auto;max-width:480px"><b>${esc(I18N.t('Impossible de démarrer la nouvelle interface'))}</b><p>${esc(detail)}</p><button type="button" class="btn primary" id="gt-boot-retry">${esc(I18N.t('Réessayer'))}</button></div>`;
        const btn = $('#gt-boot-retry', mainEl);
        if (btn) btn.onclick = () => GT.start();
      }
      console.error('boot failed', e);
    }
  };
})();
