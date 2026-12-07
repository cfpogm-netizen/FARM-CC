/* SweetAlert2 : toast / alert / error + indicateur de sauvegarde animé — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, GT, esc, html, t } = AC;

  /* ------------------------------------------------------------------ SweetAlert2 & sauvegarde animée */
  const SPIN_SVG = '<svg class="gt-btn-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9" opacity=".25"/><path d="M21 12a9 9 0 0 0-9-9"/></svg>';
  const CHECK_SVG = '<svg class="gt-btn-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
  const swalTarget = () => {
    const dlg = $('#dlg');
    return dlg && dlg.open ? dlg : document.body;
  };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const nextFrame = () => new Promise(r => requestAnimationFrame(() => r()));
  /* Frame bornée : au démarrage la fenêtre n'est pas encore affichée et Chromium
   * ne déclenche jamais requestAnimationFrame. Sans ce garde-fou, l'écran de
   * chargement restait figé jusqu'au délai d'attente du lanceur (« l'application
   * ne peut pas démarrer »). */
  const nextPaint = (ms) => Promise.race([nextFrame(), sleep(ms == null ? 90 : ms)]);
  const hasSwal = () => !!(window.Swal && typeof window.Swal.fire === 'function');
  const swalBase = () => ({
    target: swalTarget(),
    heightAuto: false,
    scrollbarPadding: false,
    buttonsStyling: false,
  });

  const SWAL_ICONS = { success: 'success', ok: 'success', error: 'error', err: 'error', danger: 'error', bad: 'error', warning: 'warning', warn: 'warning', info: 'info', question: 'question' };
  const normalizeSwalIcon = (icon, fallback) => SWAL_ICONS[String(icon || '').toLowerCase()] || fallback;

  GT.toast = (msg, o) => {
    o = o || {};
    const rawType = o.type || (o.error ? 'error' : o.warning ? 'warning' : o.info ? 'info' : 'success');
    const type = normalizeSwalIcon(rawType, 'success');
    if (hasSwal()) {
      const rtl = I18N.lang === 'ar';
      const toneCls = type === 'error' ? ' is-err' : type === 'warning' ? ' is-warn' : type === 'info' ? ' is-info' : '';
      const iconColor = ({ error: '#f0a798', warning: '#f2c316', info: '#7cc3f2', success: '#a7df93' })[type] || '#a7df93';
      const content = o.undo
        ? `<div class="gt-toast-line"><span class="gt-toast-msg">${esc(msg)}</span><button type="button" class="gt-undo-btn" data-swal-undo>${esc(t('Annuler'))}</button></div>`
        : undefined;
      return Swal.fire(Object.assign(swalBase(), {
        toast: true,
        position: rtl ? 'bottom-start' : 'bottom-end',
        icon: type,
        iconColor,
        title: o.undo ? '' : String(msg || ''),
        html: content,
        showConfirmButton: false,
        showCloseButton: type === 'error' || !!o.close,
        closeButtonAriaLabel: t('Fermer'),
        timer: o.timer || (o.undo ? 6000 : type === 'error' ? 5200 : 2400),
        timerProgressBar: true,
        customClass: { popup: 'gt-swal-toast' + toneCls },
        didOpen: popup => {
          popup.addEventListener('mouseenter', Swal.stopTimer);
          popup.addEventListener('mouseleave', Swal.resumeTimer);
          const b = popup.querySelector('[data-swal-undo]');
          if (b) {
            b.onclick = async () => {
              try {
                await Bridge.call('undo_last_change');
                Swal.close();
                GT.toast(t('Modification annulée.'));
                GT.refresh();
                GT.loadBadge();
              } catch (e) { GT.toast(e.message, { error: true }); }
            };
          }
        },
      }));
    }
    const el = document.createElement('div');
    el.className = 'toast' + (type === 'error' ? ' error' : '');
    el.innerHTML = `<span>${esc(msg)}</span>`;
    if (o.undo) {
      const b = document.createElement('button');
      b.textContent = t('Annuler');
      b.onclick = async () => { try { await Bridge.call('undo_last_change'); el.remove(); GT.toast(t('Modification annulée.')); GT.refresh(); } catch (e) { GT.toast(e.message, { error: true }); } };
      el.appendChild(b);
    }
    $('#toasts').appendChild(el);
    setTimeout(() => el.remove(), type === 'error' ? 7000 : 5000);
  };

  GT.alert = (title, message, iconType) => {
    if (hasSwal()) {
      return Swal.fire(Object.assign(swalBase(), {
        title: String(title || t('Informations')),
        text: String(message || ''),
        icon: normalizeSwalIcon(iconType, 'info'),
        confirmButtonText: t('Compris'),
        customClass: {
          popup: 'gt-swal',
          title: 'gt-swal-title',
          htmlContainer: 'gt-swal-text',
          confirmButton: 'btn-primary-swal',
        },
      }));
    }
    GT.infoDialog(title || t('Informations'), `<p>${esc(message || '')}</p>`, {});
    return Promise.resolve();
  };

  GT.error = (message, title) => GT.alert(title || t('Erreur'), message, 'error');

  let savingPopupOpen = false;
  let savingPopupToken = 0;
  GT.showSaving = (title, text) => {
    if (!hasSwal()) return;
    const token = ++savingPopupToken;
    savingPopupOpen = true;
    return Swal.fire(Object.assign(swalBase(), {
      title: String(title || t('Enregistrement…')),
      html: `<div class="gt-swal-loading-body"><span class="gt-swal-spinner" aria-hidden="true"></span><span>${esc(text || t('Enregistrement en cours…'))}</span></div>`,
      allowOutsideClick: false,
      allowEscapeKey: false,
      showConfirmButton: false,
      customClass: { popup: 'gt-swal gt-swal-loading' },
      didOpen: popup => {
        popup.setAttribute('aria-busy', 'true');
        popup.setAttribute('role', 'alertdialog');
      },
    })).then(
      () => { if (token === savingPopupToken) savingPopupOpen = false; },
      () => { if (token === savingPopupToken) savingPopupOpen = false; }
    );
  };
  GT.hideSaving = () => {
    if (!savingPopupOpen || !hasSwal()) return;
    savingPopupOpen = false;
    savingPopupToken++;
    if (Swal.isVisible()) Swal.close();
  };

  let saveIndTimer = null;
  GT.saveIndicator = (state, label) => {
    let el = document.getElementById('gt-save-indicator');
    if (!el) {
      el = document.createElement('div');
      el.id = 'gt-save-indicator';
      el.className = 'gt-save-indicator';
      el.setAttribute('role', 'status');
      el.setAttribute('aria-live', 'polite');
      document.body.appendChild(el);
    }
    if (saveIndTimer) { clearTimeout(saveIndTimer); saveIndTimer = null; }
    if (state === 'saving') {
      el.classList.remove('is-saved', 'is-error');
      el.classList.add('is-visible');
      el.innerHTML = `${SPIN_SVG}<span>${esc(label || t('Enregistrement…'))}</span>`;
    } else if (state === 'saved') {
      el.classList.remove('is-error');
      el.classList.add('is-visible', 'is-saved');
      el.innerHTML = `${CHECK_SVG}<span>${esc(label || t('Enregistré'))}</span>`;
      saveIndTimer = setTimeout(() => el.classList.remove('is-visible', 'is-saved'), 1200);
    } else if (state === 'error') {
      el.classList.remove('is-saved');
      el.classList.add('is-visible', 'is-error');
      el.innerHTML = `${GT.icon('warn').s}<span>${esc(label || t('Échec de l’enregistrement'))}</span>`;
      saveIndTimer = setTimeout(() => el.classList.remove('is-visible', 'is-error'), 3200);
    } else {
      el.classList.remove('is-visible', 'is-saved', 'is-error');
    }
  };

  /* Animation d'enregistrement : superposée au bouton, sans modifier son contenu ni sa taille. */
  function beginBtnSaving(btn, label) {
    if (!btn) return null;
    const veil = document.createElement('span');
    veil.className = 'gt-saving-veil';
    veil.setAttribute('aria-hidden', 'true');
    veil.innerHTML = SPIN_SVG;
    try { veil.style.color = getComputedStyle(btn).color; } catch (e) { /* ignoré */ }
    btn.appendChild(veil);
    btn.classList.remove('is-saved');
    btn.classList.add('is-saving');
    btn.setAttribute('aria-busy', 'true');
    if (label) btn.setAttribute('aria-label', label);
    return veil;
  }
  function markBtnSaved(btn, veil, label) {
    if (!btn || !btn.isConnected) return;
    btn.classList.remove('is-saving');
    btn.classList.add('is-saved');
    btn.removeAttribute('aria-busy');
    if (label) btn.setAttribute('aria-label', label);
    if (veil) { veil.style.color = '#fff'; veil.innerHTML = CHECK_SVG; }
  }
  function endBtnSaving(btn, veil, origAria) {
    if (!btn) return;
    if (veil && veil.parentNode) veil.parentNode.removeChild(veil);
    btn.classList.remove('is-saving', 'is-saved');
    btn.removeAttribute('aria-busy');
    if (origAria == null) btn.removeAttribute('aria-label'); else btn.setAttribute('aria-label', origAria);
  }

  GT.withSaving = async (btn, taskFn, opts) => {
    opts = opts || {};
    if (!btn) return taskFn();
    if (btn.classList.contains('is-saving')) return;
    const origDisabled = btn.disabled;
    const origAria = btn.getAttribute('aria-label');
    btn.disabled = true;
    const veil = beginBtnSaving(btn, opts.label || t('Enregistrement…'));
    try {
      await nextPaint();
      const res = await taskFn();
      markBtnSaved(btn, veil, opts.savedLabel || t('Enregistré'));
      const hold = opts.holdMs != null ? opts.holdMs : 140;
      if (hold > 0) await sleep(hold);
      return res;
    } catch (err) {
      endBtnSaving(btn, veil, origAria);
      if (opts.onError) opts.onError(err);
      else if (!opts.silentError) GT.error((err && err.message) || t('Erreur lors de l’opération'));
      if (opts.rethrow) throw err;
    } finally {
      if (btn.isConnected) {
        endBtnSaving(btn, veil, origAria);
        btn.disabled = origDisabled;
      }
    }
  };

  Object.assign(AC, { SPIN_SVG, CHECK_SVG, swalTarget, sleep, nextFrame, nextPaint, hasSwal, swalBase, beginBtnSaving, markBtnSaved, endBtnSaving });
})();
