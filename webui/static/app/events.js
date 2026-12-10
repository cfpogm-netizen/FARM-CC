/* Événements délégués globaux (clic / infobulles) — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, GT, esc, hasSwal, html, render, scheduleReport, swalBase, t } = AC;

  /* ----------------------------------------------------- événements délégués globaux */
  document.addEventListener('click', async e => {
    const win = e.target.closest('[data-win]');
    if (win) {
      const action = win.dataset.win;
      try {
        if (action === 'min') await Bridge.host('window_minimize');
        else if (action === 'close') await Bridge.host('window_close');
        else await Bridge.host('window_toggle_max');
      } catch (er) { /* hors application Qt */ }
      return;
    }
    const go = e.target.closest('[data-go]');
    if (go) {
      const innerCtrl = e.target.closest('button, a, input, select, textarea, label, .row-actions');
      if (!innerCtrl || innerCtrl === go || !go.contains(innerCtrl)) {
        e.preventDefault();
        if (AC.assistantState.open && AC.assistantState.fullPage) { AC.assistantState.fullPage = false; AC.renderAssistantDrawer(); }
        const to = go.dataset.go;
        $('#gsearch') && ($('#gsearch').value = '');
        const rb = $('.results');
        if (rb && !rb.hidden) { rb.hidden = true; scheduleReport(); }
        if (location.hash === to) render(); else location.hash = to;
        return;
      }
    }
    const navToggle = e.target.closest('[data-nav-toggle]');
    if (navToggle) { GT.toggleSidebar(); return; }
    const navSec = e.target.closest('[data-nav-section]');
    if (navSec) { GT.toggleNavSection(navSec.dataset.navSection); return; }
    const navSub = e.target.closest('[data-nav-subgroup]');
    if (navSub) { GT.toggleNavSubgroup(navSub.dataset.navSubgroup); return; }
    const nav = e.target.closest('[data-nav]');
    if (nav) { if (AC.assistantState.open && AC.assistantState.fullPage) { AC.assistantState.fullPage = false; AC.renderAssistantDrawer(); } location.hash = '#/' + nav.dataset.nav; return; }
    const lang = e.target.closest('[data-lang]');
    if (lang) { await GT.setLanguage(lang.dataset.lang); return; }
    const langToggle = e.target.closest('[data-lang-toggle]');
    if (langToggle) { await GT.setLanguage(I18N.lang === 'ar' ? 'fr' : 'ar'); return; }
    const themeChoice = e.target.closest('[data-theme-choice]');
    if (themeChoice) { GT.setTheme(themeChoice.dataset.themeChoice); return; }
    const themeToggle = e.target.closest('[data-theme-toggle]');
    if (themeToggle) { GT.toggleTheme(); return; }
    const scanQr = e.target.closest('[data-scan-qr]');
    if (scanQr && window.EarTagQR) { window.EarTagQR.openScanner(); return; }
    const asstBtn = e.target.closest('[data-assistant-toggle]');
    if (asstBtn && GT.toggleAssistant) { GT.toggleAssistant(); return; }
    const act = e.target.closest('[data-act]');
    if (act && act.dataset.act === 'undo') {
      const iconOnly = act.classList.contains('tb-act');
      let info = null;
      try {
        info = await Bridge.call('preview_undo');
      } catch (er) {
        GT.error((er && er.message) || t('Erreur lors de l’opération'));
        return;
      }
      if (!info) {
        GT.toast(t('Rien à annuler.'), { type: 'info' });
        return;
      }
      if (info.undoable === false) {
        await GT.alert(t('Annulation impossible'), info.summary || t('Cette modification ne peut pas être annulée.'), 'warning');
        return;
      }
      let confirmed = false;
      if (hasSwal()) {
        const detailsList = Array.isArray(info.details) && info.details.length
          ? `<ul class="gt-undo-list">${info.details.map(d => `<li>${esc(d)}</li>`).join('')}</ul>`
          : '';
        const previewHTML = `
          <div class="gt-undo-preview">
            <div class="gt-undo-head">
              <span class="gt-undo-badge">${esc(info.action_label)}</span>
              <span class="gt-undo-meta">${esc(info.table_label)} · ${esc(info.item_label)}</span>
              ${info.created ? `<span class="gt-undo-date">${esc(info.created)}</span>` : ''}
            </div>
            <div class="gt-undo-summary">${esc(info.summary)}</div>
            ${detailsList}
          </div>`;
        const res = await Swal.fire(Object.assign(swalBase(), {
          title: t('Annuler la dernière modification'),
          html: previewHTML,
          icon: 'warning',
          showCancelButton: true,
          confirmButtonText: t('Oui'),
          cancelButtonText: t('Non'),
          reverseButtons: true,
          customClass: {
            popup: 'gt-swal',
            title: 'gt-swal-title',
            htmlContainer: 'gt-swal-text',
            confirmButton: 'btn-danger-swal',
            cancelButton: 'btn-cancel-swal',
          },
        }));
        confirmed = !!(res && res.isConfirmed);
      } else {
        confirmed = await GT.confirm(info.summary || t('Annuler la dernière modification'), {
          title: t('Annuler la dernière modification'),
          ok: t('Oui'),
          cancel: t('Non'),
          danger: true,
        });
      }
      if (!confirmed) return;
      GT.withSaving(act, async () => {
        const ok = await Bridge.call('undo_last_change');
        GT.toast(ok ? t('Dernière modification annulée.') : t('Rien à annuler.'), ok ? {} : { type: 'info' });
        GT.refresh();
        GT.loadBadge();
      }, { iconOnly, label: t('Annulation…'), savedLabel: t('Annulé') });
    }
    if (act && act.dataset.act === 'backup') {
      const iconOnly = act.classList.contains('tb-act');
      await GT.withSaving(act, async () => {
        await GT.saveBackup();
      }, {
        iconOnly,
        label: t('Sauvegarde…'),
        savedLabel: t('Enregistré'),
        onError: er => {
          GT.hideSaving();
          GT.error((er && er.message) || t('Erreur lors de l’opération'));
        },
      });
    }
  });
  // infobulle des étiquettes
  let pop = null;
  document.addEventListener('mouseover', e => {
    const tg = e.target.closest('.tag[data-tip]');
    if (!tg) { if (pop) { pop.remove(); pop = null; } return; }
    if (pop) pop.remove();
    const [num, ...rest] = tg.dataset.tip.split('|'), r = tg.getBoundingClientRect();
    pop = document.createElement('div'); pop.className = 'pop';
    pop.innerHTML = `<b>${esc(num)}</b>${rest.map(x => `<div>${esc(x)}</div>`).join('')}`;
    document.body.appendChild(pop);
    const w = pop.offsetWidth; pop.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + 'px'; pop.style.top = (r.bottom + 8) + 'px';
  });
})();
