/* Impression / aperçu / sauvegarde & dossiers (GT.printDoc, GT.saveFile, ...) — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, GT, esc, fmt, hasSwal, html, loc, raw, swalBase, t } = AC;

  /* -------------------------------------------------------- impressions / fichiers */
  const PAPER_SIZES = {
    A4: { label: 'A4 (210 × 297 mm)', w: 210, h: 297 },
    Letter: { label: 'Letter (216 × 279 mm)', w: 215.9, h: 279.4 },
    Legal: { label: 'Legal (216 × 356 mm)', w: 215.9, h: 355.6 },
    A5: { label: 'A5 (148 × 210 mm)', w: 148, h: 210 },
  };
  const PRINT_PREF_KEY = 'gt_print_prefs';
  const loadPrintPrefs = () => {
    try {
      const p = JSON.parse(localStorage.getItem(PRINT_PREF_KEY) || '{}');
      const db = (GT.meta && GT.meta.print) || {};
      const paper = PAPER_SIZES[db.paper] ? db.paper : (PAPER_SIZES[p.paper] ? p.paper : 'A4');
      const margin = [4, 6, 10, 14].includes(Number(db.margin_mm)) ? Number(db.margin_mm)
        : ([4, 6, 10, 14].includes(Number(p.marginMm)) ? Number(p.marginMm) : 6);
      return {
        paper,
        marginMm: margin,
        zoom: p.zoom || 'fit',
        landscape: db.landscape != null ? !!db.landscape : (p.landscape != null ? !!p.landscape : false),
        print: db,
      };
    } catch (e) { return { paper: 'A4', marginMm: 6, zoom: 'fit', landscape: false, print: {} }; }
  };
  const savePrintPrefs = prefs => {
    try { localStorage.setItem(PRINT_PREF_KEY, JSON.stringify({ paper: prefs.paper, marginMm: prefs.marginMm, zoom: prefs.zoom, landscape: !!prefs.landscape })); } catch (e) { /* ignoré */ }
  };

  let printResizeBound = false;
  let printKeyBound = false;

  GT.openPrintPreview = function (opts) {
    const o = opts || {};
    const prefs = loadPrintPrefs();
    const state = {
      title: String(o.title || t('Aperçu avant impression')),
      subtitle: String(o.subtitle || ''),
      bodyHTML: String(o.bodyHTML || ''),
      paper: PAPER_SIZES[o.paper] ? o.paper : prefs.paper,
      landscape: o.landscape != null ? !!o.landscape : !!prefs.landscape,
      marginMm: o.marginMm != null ? Number(o.marginMm) : prefs.marginMm,
      zoom: prefs.zoom || 'fit',
      print: prefs.print || {},
      extraCSS: String(o.extraCSS || ''),
      dir: o.dir || (I18N.lang === 'ar' ? 'rtl' : 'ltr'),
      lang: o.lang || I18N.lang,
    };

    let overlay = document.getElementById('gt-print-overlay');
    if (!overlay) {
      overlay = document.createElement('div');
      overlay.id = 'gt-print-overlay';
      overlay.className = 'gt-print-overlay';
      overlay.setAttribute('role', 'dialog');
      overlay.setAttribute('aria-modal', 'true');
      document.body.appendChild(overlay);
    }

    const dlg = $('#dlg');
    if (dlg && dlg.open && dlg.style.display !== 'none') {
      dlg.dataset.wasHiddenByPrint = '1';
      dlg.style.display = 'none';
    }

    const dirAttr = I18N.lang === 'ar' ? 'rtl' : 'ltr';
    overlay.setAttribute('dir', dirAttr);
    const farm = o.farm || (GT.meta && GT.meta.farm) || {};
    const pr = o.print || state.print || {};
    const show = (key, dflt) => pr[key] == null ? dflt : !!pr[key];
    const identityName = show('show_name', true) ? String(farm.name || t('Animals farm')) : '';
    const identityPhone = show('show_phone', true) ? [farm.phone, farm.phone2].filter(Boolean).join(' · ') : '';
    const identityEmail = show('show_email', false) ? String(farm.email || '') : '';
    const identityAddress = show('show_address', true) ? String(farm.address || '') : '';
    const identityLogo = show('show_logo', true) ? String(farm.logo || '') : '';
    const identityContact = [identityPhone, identityEmail, identityAddress].filter(Boolean).join(' · ');
    const identityPosition = pr.position === 'footer' ? 'footer' : 'header';
    overlay.innerHTML = html`
      <div class="gt-pp-bar">
        <div class="gt-pp-info">
          <span class="gt-pp-icon">${GT.icon('print')}</span>
          <div style="min-width:0">
            <div class="gt-pp-title">${state.title}</div>
            <div class="gt-pp-spec" id="gt-pp-spec"></div>
          </div>
        </div>
        <div class="gt-pp-controls">
          <div class="gt-pp-field">
            <label for="gt-pp-paper">${t('Format')}</label>
            <select id="gt-pp-paper" class="gt-pp-sel">
              ${Object.keys(PAPER_SIZES).map(k => html`<option value="${k}" ${state.paper === k ? raw('selected') : ''}>${k}</option>`)}
            </select>
          </div>
          <div class="gt-pp-seg" role="group" aria-label="${t('Orientation')}">
            <button type="button" data-pp-orient="portrait" aria-pressed="${!state.landscape ? 'true' : 'false'}">${t('Portrait')}</button>
            <button type="button" data-pp-orient="landscape" aria-pressed="${state.landscape ? 'true' : 'false'}">${t('Paysage')}</button>
          </div>
          <div class="gt-pp-field">
            <label for="gt-pp-margin">${t('Marges')}</label>
            <select id="gt-pp-margin" class="gt-pp-sel">
              <option value="4" ${state.marginMm === 4 ? raw('selected') : ''}>${t('Minimales (4 mm)')}</option>
              <option value="6" ${state.marginMm === 6 ? raw('selected') : ''}>${t('Pleine largeur (6 mm)')}</option>
              <option value="10" ${state.marginMm === 10 ? raw('selected') : ''}>${t('Standard (10 mm)')}</option>
              <option value="14" ${state.marginMm === 14 ? raw('selected') : ''}>${t('Confort (14 mm)')}</option>
            </select>
          </div>
          <div class="gt-pp-field">
            <label for="gt-pp-zoom">${t('Zoom')}</label>
            <select id="gt-pp-zoom" class="gt-pp-sel">
              <option value="fit" ${state.zoom === 'fit' ? raw('selected') : ''}>${t('Ajuster')}</option>
              <option value="0.75" ${state.zoom === '0.75' ? raw('selected') : ''}>75%</option>
              <option value="1" ${state.zoom === '1' ? raw('selected') : ''}>100%</option>
              <option value="1.25" ${state.zoom === '1.25' ? raw('selected') : ''}>125%</option>
            </select>
          </div>
          <div class="gt-pp-actions">
            <button type="button" class="btn primary" data-pp-print>${GT.icon('print')}<span>${t('Imprimer')}</span></button>
            <button type="button" class="btn" data-pp-pdf>${GT.icon('pdf')}<span>${t('Exporter PDF')}</span></button>
            <button type="button" class="btn ghost" data-pp-close>${t('Fermer')}</button>
          </div>
        </div>
      </div>
      <div class="gt-pp-stage" id="gt-pp-stage">
        <div class="gt-pp-zoom" id="gt-pp-zoom-box">
          <div class="gt-pp-sheet" id="gt-pp-sheet" lang="${state.lang}" dir="${state.dir}">
            <div class="gt-print-doc">
              <div class="gt-pd-head">
                <div class="gt-pd-identity">
                  ${identityPosition === 'header' && identityLogo ? html`<img class="gt-pd-logo" src="${identityLogo}" alt="${t('Logo de la ferme')}">` : ''}
                  <div>
                    ${identityPosition === 'header' && identityName ? html`<div class="gt-pd-brand">${identityName}</div>` : ''}
                    <h1>${state.title}</h1>
                    ${state.subtitle ? html`<p class="gt-pd-sub">${state.subtitle}</p>` : ''}
                    ${identityPosition === 'header' && identityContact ? html`<div class="gt-pd-contact">${identityContact}</div>` : ''}
                  </div>
                </div>
                <div class="gt-pd-meta">
                  <strong>${t('imprimé le {d}', { d: fmt.date(GT.today()) })}</strong>
                  <span id="gt-pd-pageinfo"></span>
                </div>
              </div>
              <div class="gt-pd-body">${raw(state.bodyHTML)}</div>
              <div class="gt-pd-foot">
                ${identityPosition === 'footer' && (identityLogo || identityName || identityContact)
                  ? html`<span class="gt-pd-foot-id">${identityLogo ? html`<img class="gt-pd-logo" src="${identityLogo}" alt="${t('Logo de la ferme')}">` : ''}<span>${[identityName, identityContact].filter(Boolean).join(' · ')}</span></span>`
                  : html`<span>${t('Animals farm')}</span>`}
                <span>${state.title}</span>
              </div>
            </div>
          </div>
        </div>
      </div>`.s;

    let extraStyle = document.getElementById('gt-pp-extra-style');
    if (!extraStyle) {
      extraStyle = document.createElement('style');
      extraStyle.id = 'gt-pp-extra-style';
      document.head.appendChild(extraStyle);
    }
    extraStyle.textContent = state.extraCSS;

    let pageStyle = document.getElementById('gt-page-style');
    if (!pageStyle) {
      pageStyle = document.createElement('style');
      pageStyle.id = 'gt-page-style';
      document.head.appendChild(pageStyle);
    }

    const stage = $('#gt-pp-stage', overlay);
    const zoomBox = $('#gt-pp-zoom-box', overlay);
    const sheet = $('#gt-pp-sheet', overlay);
    const specEl = $('#gt-pp-spec', overlay);
    const pageInfoEl = $('#gt-pd-pageinfo', overlay);

    const applyPaperLayout = () => {
      const dim = PAPER_SIZES[state.paper] || PAPER_SIZES.A4;
      const wMm = state.landscape ? dim.h : dim.w;
      const hMm = state.landscape ? dim.w : dim.h;
      const orientWord = state.landscape ? 'landscape' : 'portrait';
      const orientLabel = state.landscape ? t('Paysage') : t('Portrait');

      pageStyle.textContent = `@page { size: ${state.paper} ${orientWord}; margin: ${state.marginMm}mm; }`;
      sheet.style.width = wMm + 'mm';
      sheet.style.minHeight = hMm + 'mm';
      sheet.style.padding = state.marginMm + 'mm';

      const wPx = wMm * 96 / 25.4;
      let scale = 1;
      if (state.zoom === 'fit') {
        const avail = Math.max(320, (stage.clientWidth || window.innerWidth) - 48);
        scale = Math.min(1.08, avail / wPx);
      } else {
        scale = parseFloat(state.zoom) || 1;
      }
      zoomBox.style.zoom = String(Math.round(scale * 1000) / 1000);
      const specText = `${state.paper} (${wMm} × ${hMm} mm) · ${orientLabel} · ${Math.round(scale * 100)}%`;
      if (specEl) specEl.textContent = specText;
      const printTime = new Date().toLocaleTimeString(loc(), { hour: '2-digit', minute: '2-digit', hour12: false });
      if (pageInfoEl) pageInfoEl.textContent = t('à {h}', { h: printTime });
      overlay.querySelectorAll('[data-pp-orient]').forEach(b => {
        b.setAttribute('aria-pressed', (b.dataset.ppOrient === orientWord) ? 'true' : 'false');
      });
      savePrintPrefs(state);
    };

    const close = () => {
      overlay.hidden = true;
      overlay.innerHTML = '';
      document.body.classList.remove('gt-printing');
      extraStyle.textContent = '';
      if (dlg && dlg.dataset.wasHiddenByPrint) {
        dlg.style.display = '';
        delete dlg.dataset.wasHiddenByPrint;
      }
    };

    const slug = (state.title || 'document').toLowerCase().replace(/[^a-z0-9\u0600-\u06ff]+/gi, '_').replace(/^_|_$/g, '') || 'document';
    const triggerPrint = async () => {
      applyPaperLayout();
      if (Bridge.hasHost()) {
        try {
          await Bridge.host('print_page', JSON.stringify({ paper: state.paper, landscape: state.landscape, marginMm: state.marginMm }));
          return;
        } catch (e) { /* fallback */ }
      }
      const prevTitle = document.title;
      document.title = state.title || prevTitle;
      window.print();
      document.title = prevTitle;
    };

    const triggerPdf = async btn => {
      applyPaperLayout();
      if (Bridge.hasHost()) {
        await GT.withSaving(btn, async () => {
          const res = await Bridge.host('print_page_pdf', JSON.stringify({
            paper: state.paper, landscape: state.landscape, marginMm: state.marginMm,
            filename: `${slug}_${GT.today()}.pdf`,
          }));
          if (res && !res.cancelled && res.path) GT.toast(t('Fichier enregistré : {p}', { p: res.path }));
        }, { label: t('Exportation…'), savedLabel: t('Exporté') });
        return;
      }
      const prevTitle = document.title;
      document.title = `${slug}_${GT.today()}`;
      window.print();
      document.title = prevTitle;
    };

    $('#gt-pp-paper', overlay).onchange = e => { state.paper = e.target.value; applyPaperLayout(); };
    $('#gt-pp-margin', overlay).onchange = e => { state.marginMm = Number(e.target.value || 6); applyPaperLayout(); };
    $('#gt-pp-zoom', overlay).onchange = e => { state.zoom = e.target.value; applyPaperLayout(); };
    overlay.querySelectorAll('[data-pp-orient]').forEach(b => {
      b.onclick = () => { state.landscape = b.dataset.ppOrient === 'landscape'; applyPaperLayout(); };
    });
    $('[data-pp-print]', overlay).onclick = triggerPrint;
    $('[data-pp-pdf]', overlay).onclick = e => triggerPdf(e.currentTarget);
    $('[data-pp-close]', overlay).onclick = close;

    if (!printResizeBound) {
      printResizeBound = true;
      window.addEventListener('resize', () => {
        const ov = document.getElementById('gt-print-overlay');
        if (ov && !ov.hidden && ov._applyPaperLayout) ov._applyPaperLayout();
      });
    }
    if (!printKeyBound) {
      printKeyBound = true;
      document.addEventListener('keydown', e => {
        const ov = document.getElementById('gt-print-overlay');
        if (!ov || ov.hidden) return;
        if (e.key === 'Escape') { e.preventDefault(); ov._closePrintPreview && ov._closePrintPreview(); }
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'p') { e.preventDefault(); ov._triggerPrint && ov._triggerPrint(); }
      });
    }
    overlay._applyPaperLayout = applyPaperLayout;
    overlay._closePrintPreview = close;
    overlay._triggerPrint = triggerPrint;

    document.body.classList.add('gt-printing');
    overlay.hidden = false;
    requestAnimationFrame(applyPaperLayout);
    return Promise.resolve();
  };

  GT.printHTML = async function (htmlText, landscape) {
    const rawHtml = String(htmlText || '');
    let title = t('Aperçu avant impression');
    let bodyHTML = rawHtml;
    let extraCSS = '';
    let docDir = I18N.lang === 'ar' ? 'rtl' : 'ltr';
    let docLang = I18N.lang;
    try {
      const parsed = new DOMParser().parseFromString(rawHtml, 'text/html');
      if (parsed && parsed.body && parsed.body.innerHTML.trim()) {
        const tEl = parsed.querySelector('title');
        if (tEl && tEl.textContent.trim()) title = tEl.textContent.trim();
        else {
          const h1El = parsed.body.querySelector('h1, h2');
          if (h1El && h1El.textContent.trim()) {
            title = h1El.textContent.trim();
          }
        }
        docDir = parsed.documentElement.getAttribute('dir') || docDir;
        docLang = parsed.documentElement.getAttribute('lang') || docLang;
        const cssParts = [];
        parsed.querySelectorAll('style').forEach(st => { cssParts.push(st.textContent || ''); });
        extraCSS = cssParts.join('\n')
          .replace(/body\s*\{[^}]*\}/gi, '')
          .replace(/margin\s*:\s*18px/gi, 'margin: 0');
        bodyHTML = parsed.body.innerHTML;
      }
    } catch (e) { /* repli fragment brut */ }
    return GT.openPrintPreview({ title, bodyHTML, landscape: landscape ? true : undefined, extraCSS, dir: docDir, lang: docLang });
  };

  GT.printDoc = function (title, subtitle, bodyHTML, landscape) {
    return GT.openPrintPreview({
      title: String(title || ''),
      subtitle: String(subtitle || ''),
      bodyHTML: String(bodyHTML || ''),
      landscape: landscape ? true : undefined,
    });
  };

  GT.printTable = function (title, subtitle, headers, rows, landscape) {
    const numCols = headers.map((_, idx) => rows.length > 0 && rows.every(r => {
      const v = r[idx];
      return v == null || v === '' || v === '—' || /^[\s+\-0-9.,/%]+$/.test(String(v));
    }));
    const head = headers.map((h, idx) => `<th${numCols[idx] ? ' class="n"' : ''}>${esc(h)}</th>`).join('');
    const body = rows.length
      ? rows.map(r => `<tr>${r.map((c, idx) => `<td${numCols[idx] ? ' class="n"' : ''}>${esc(c == null ? '' : c)}</td>`).join('')}</tr>`).join('')
      : `<tr><td colspan="${headers.length}">${esc(t('Aucune donnée.'))}</td></tr>`;
    return GT.printDoc(title, subtitle, `<div class="table-wrap"><table class="t"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`, landscape);
  };

  function base64Bytes(data) {
    const bin = atob(String(data || ''));
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return bytes;
  }

  GT.saveFile = async function (name, mime, dataB64) {
    if (GT.meta && GT.meta.can_save_file) {
      const path = await Bridge.call('save_file', name, dataB64);
      GT.toast(t('Fichier enregistré : {p}', { p: path }));
      return path;
    }
    const blob = new Blob([base64Bytes(dataB64)], { type: mime || 'application/octet-stream' });
    const url = URL.createObjectURL(blob), a = document.createElement('a');
    a.href = url; a.download = name; document.body.appendChild(a); a.click();
    setTimeout(() => { a.remove(); URL.revokeObjectURL(url); }, 400);
    GT.toast(t('Fichier téléchargé : {p}', { p: name }));
    return name;
  };

  function backupTimestampName() {
    const dt = new Date(), p = n => String(n).padStart(2, '0');
    return `animals_farm_sauvegarde_${dt.getFullYear()}${p(dt.getMonth() + 1)}${p(dt.getDate())}_${p(dt.getHours())}${p(dt.getMinutes())}${p(dt.getSeconds())}.db`;
  }

  GT.saveBackup = async function (opts) {
    const o = opts || {};
    let savedPath = null;
    if (Bridge.hasHost()) {
      savedPath = await Bridge.call('backup_now');
      if (!savedPath) return null;
    } else {
      const suggestedName = backupTimestampName();
      let handle = null;
      if (typeof window.showSaveFilePicker === 'function') {
        try {
          handle = await window.showSaveFilePicker({
            suggestedName,
            types: [{ description: 'SQLite Database', accept: { 'application/x-sqlite3': ['.db', '.sqlite'] } }],
          });
        } catch (err) {
          if (err && err.name === 'AbortError') return null;
          handle = null;
        }
      }
      GT.showSaving(t('Sauvegarde…'), t('Création de la copie de sauvegarde en cours…'));
      try {
        const file = await Bridge.call('backup_export');
        const bytes = base64Bytes(file.data);
        if (handle) {
          const writable = await handle.createWritable();
          await writable.write(bytes);
          await writable.close();
          savedPath = handle.name || file.name;
        } else {
          const blob = new Blob([bytes], { type: file.mime || 'application/x-sqlite3' });
          const url = URL.createObjectURL(blob), a = document.createElement('a');
          a.href = url; a.download = file.name || suggestedName;
          document.body.appendChild(a); a.click();
          setTimeout(() => { a.remove(); URL.revokeObjectURL(url); }, 400);
          savedPath = file.name || suggestedName;
        }
      } finally {
        GT.hideSaving();
      }
    }
    if (savedPath) {
      if (o.toastOnly) GT.toast(t('Sauvegarde créée : {p}', { p: savedPath }));
      else await GT.alert(t('Sauvegarde réussie'), t('Sauvegarde créée : {p}', { p: savedPath }), 'success');
    }
    return savedPath;
  };

  GT.pickFolder = async function (start) {
    if (GT.meta && GT.meta.can_pick_folder) {
      try { return await Bridge.call('pick_folder', start || ''); }
      catch (e) { GT.toast(e.message, { error: true }); return null; }
    }
    if (hasSwal()) {
      const res = await Swal.fire(Object.assign(swalBase(), {
        title: t('Dossier de copie supplémentaire'),
        input: 'text',
        inputLabel: t('Chemin du dossier'),
        inputValue: start || '',
        showCancelButton: true,
        confirmButtonText: t('Confirmer'),
        cancelButtonText: t('Annuler'),
        reverseButtons: true,
        customClass: {
          popup: 'gt-swal',
          title: 'gt-swal-title',
          confirmButton: 'btn-primary-swal',
          cancelButton: 'btn-cancel-swal',
        },
      }));
      return res && res.isConfirmed && res.value ? String(res.value).trim() : null;
    }
    return new Promise(resolve => {
      let settled = false;
      const finish = v => {
        if (settled) return;
        settled = true;
        resolve(v && String(v).trim() ? String(v).trim() : null);
      };
      GT.form({
        title: t('Dossier de copie supplémentaire'),
        submit: t('Confirmer'),
        values: { path: start || '' },
        fields: [{ name: 'path', label: t('Chemin du dossier'), required: true }],
        refresh: false,
        done: false,
        onSubmit: v => { finish(v.path); },
      });
      const dlg = $('#dlg');
      if (dlg) dlg.onclose = () => finish(null);
    });
  };

  GT.pickFile = function (accept) {    return new Promise(resolve => {
      const input = document.createElement('input');
      input.type = 'file'; input.accept = accept || ''; input.style.display = 'none';
      input.onchange = () => {
        const file = input.files && input.files[0];
        if (!file) { input.remove(); resolve(null); return; }
        const reader = new FileReader();
        reader.onload = () => {
          const text = String(reader.result || ''), comma = text.indexOf(',');
          input.remove();
          resolve({ name: file.name, mime: file.type, data: comma >= 0 ? text.slice(comma + 1) : text });
        };
        reader.onerror = () => { input.remove(); resolve(null); };
        reader.readAsDataURL(file);
      };
      document.body.appendChild(input); input.click();
    });
  };

  GT.infoDialog = function (title, bodyHTML, options) {
    const o = options || {}, dlg = $('#dlg');
    if (hasSwal()) {
      return Swal.fire(Object.assign(swalBase(), {
        title: String(title || ''),
        html: `<div class="gt-swal-info info-body">${raw(bodyHTML || '')}</div>`,
        width: o.wide ? 'min(960px, 94vw)' : 'min(620px, 92vw)',
        showCloseButton: true,
        closeButtonAriaLabel: t('Fermer'),
        confirmButtonText: t('Fermer'),
        customClass: {
          popup: 'gt-swal gt-swal-info-popup',
          title: 'gt-swal-title',
          htmlContainer: 'gt-swal-info-body',
          confirmButton: 'btn-primary-swal',
          closeButton: 'btn-close-swal',
        },
      }));
    }
    dlg.classList.toggle('wide', !!o.wide);
    dlg.onclose = null;
    dlg.innerHTML = html`<div class="dlg-head"><h2>${title}</h2></div>
      <div class="dlg-body"><div class="info-body">${raw(bodyHTML || '')}</div></div>
      <div class="dlg-foot"><button type="button" class="btn primary" data-x>${t('Fermer')}</button></div>`.s;
    const close = () => dlg.close();
    $('[data-x]', dlg).onclick = close;
    if (dlg.open) dlg.close();
    dlg.showModal();
  };

  GT.openListModal = (title, bodyHTML, wide) => GT.infoDialog(title, bodyHTML, { wide: wide !== false });

  Object.assign(AC, { PAPER_SIZES, PRINT_PREF_KEY, loadPrintPrefs, savePrintPrefs, base64Bytes, backupTimestampName });
})();
