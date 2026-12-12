/* Visionneuse plein écran (graphiques / tableaux), impression et actions rapides de l'assistant.
 * Chargé après app/assistant/conversations.js et avant app/assistant.js.
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return;
  const { GT, esc, fmt, html, t, assistantState } = AC;

  function buildAssistantChartHTML(spec, opts) {
    if (!spec || !window.Charts) return '';
    const o = opts || {};
    const unit = spec.unit || 'L';
    if (spec.kind === 'line' && Array.isArray(spec.points) && spec.points.length) {
      const pts = spec.points.map((p, idx) => ({
        x: idx,
        y: Number(p.value || 0),
        tip: `<b>${esc(p.day || p.label || '')}</b><br>${fmt.num(p.value, 1)} ${esc(unit)}`,
      }));
      const xLabels = [];
      const n = spec.points.length;
      if (n === 1) {
        xLabels.push({ x: 0, label: String(spec.points[0].label || '') });
      } else {
        const step = Math.max(1, Math.floor((n - 1) / 3));
        for (let i = 0; i < n; i += step) {
          xLabels.push({ x: i, label: String(spec.points[i].label || '') });
        }
        if (xLabels[xLabels.length - 1].x !== n - 1) {
          xLabels.push({ x: n - 1, label: String(spec.points[n - 1].label || '') });
        }
      }
      return Charts.line({
        w: o.w || 540,
        height: o.height || 170,
        color: spec.color || '#2c74a7',
        area: true,
        markers: n <= 20,
        points: pts,
        xLabels,
        label: spec.title || '',
      });
    }
    if (spec.kind === 'bars' && Array.isArray(spec.items) && spec.items.length) {
      return Charts.bars({
        w: o.w || 460,
        height: o.height || 175,
        mode: spec.mode || 'stacked',
        seriesLabels: spec.seriesLabels || null,
        colors: spec.colors || ['#4c9a3a'],
        items: spec.items,
        label: spec.title || '',
      });
    }
    return '';
  }

  function closeFsViewer() {
    const ov = document.getElementById('gt-fs-overlay');
    if (ov) {
      document.removeEventListener('keydown', ov._fsKey);
      ov.remove();
    }
  }

  function openFsViewer(kind, payload) {
    closeFsViewer();
    const isChart = kind === 'chart';
    const title = isChart
      ? String((payload && payload.title) || t('Graphique'))
      : String((payload && payload.title) || t('Tableau'));
    const ov = document.createElement('div');
    ov.id = 'gt-fs-overlay';
    ov.className = 'gt-fs-overlay';
    ov.setAttribute('dir', I18N.lang === 'ar' ? 'rtl' : 'ltr');
    ov.innerHTML = html`
      <div class="gt-fs-head">
        <span class="gt-fs-title">${title}</span>
        <button type="button" class="gt-fs-btn" data-fs-rotate aria-label="${t('Pivoter')}" title="${t('Pivoter')}">
          <svg viewBox="0 0 24 24"><path d="M20 11a8 8 0 1 0-2.3 6.3"/><path d="M20 4v7h-7"/></svg>
        </button>
        <button type="button" class="gt-fs-btn" data-fs-close aria-label="${t('Fermer')}" title="${t('Fermer')}">
          <svg viewBox="0 0 24 24"><path d="M18 6 6 18M6 6l12 12"/></svg>
        </button>
      </div>
      <div class="gt-fs-stage"><div class="gt-fs-content"></div></div>`;
    document.body.appendChild(ov);
    const body = ov.querySelector('.gt-fs-content');
    if (isChart) {
      body.innerHTML = buildAssistantChartHTML(payload, { w: 800, height: 440 }) || html`<div class="empty-state muted">${t('Aucun graphique')}</div>`;
      if (window.Charts && Charts.bind) Charts.bind(body);
    } else if (payload && payload.rows) {
      const tbl = payload;
      body.innerHTML = html`
        <div class="gt-asst-table">
          ${tbl.title ? html`<div class="gt-asst-table-title">${tbl.title}</div>` : ''}
          <div class="table-wrap"><table class="t">
            <thead><tr>${(tbl.columns || []).map(col => html`<th>${col}</th>`)}</tr></thead>
            <tbody>${(tbl.rows && tbl.rows.length)
              ? tbl.rows.map(row => html`<tr class="static">${(row || []).map(cell => html`<td>${cell == null ? '—' : cell}</td>`)}</tr>`)
              : html`<tr class="static"><td colspan="${Math.max(1, (tbl.columns || []).length)}">—</td></tr>`}</tbody>
          </table></div>
        </div>`;
    } else {
      body.innerHTML = html`<div class="empty-state muted">${t('Aucun contenu')}</div>`;
    }
    ov.addEventListener('click', ev => {
      if (ev.target === ov || (ev.target.closest && ev.target.closest('[data-fs-close]'))) closeFsViewer();
      else if (ev.target.closest && ev.target.closest('[data-fs-rotate]')) body.classList.toggle('is-rotated');
    });
    ov._fsKey = ev => { if (ev.key === 'Escape') closeFsViewer(); };
    document.addEventListener('keydown', ov._fsKey);
  }

  function openAssistantPrintDoc(printDoc) {
    if (!printDoc || !GT.printDoc) return;
    let bodyHTML = String(printDoc.body_html || '');
    if (bodyHTML.indexOf('{CHART_SVG}') !== -1) {
      const chartHTML = printDoc.chart ? buildAssistantChartHTML(printDoc.chart, { w: 720, height: 220 }) : '';
      bodyHTML = bodyHTML.replace(/\{CHART_SVG\}/g, chartHTML ? `<div class="section">${chartHTML}</div>` : '');
    }
    return GT.printDoc(printDoc.title || '', printDoc.subtitle || '', bodyHTML, !!printDoc.landscape);
  }

  function executeAssistantQuickAction(kind, target, msgIndex, qaObj) {
    if (kind === 'save_health_note') {
      const msg = assistantState.messages[msgIndex];
      if (!msg || msg.noteSaved || msg.noteSaving) return;
      const payload = (qaObj && qaObj.params) || (msg.data && msg.data.health_note_payload) || {};
      msg.noteSaving = true;
      if (AC.renderAssistantDrawer) AC.renderAssistantDrawer();
      Bridge.call('save_assistant_health_note', payload)
        .then(() => {
          msg.noteSaving = false;
          msg.noteSaved = true;
          if (AC.saveAssistantConversations) AC.saveAssistantConversations();
          if (AC.renderAssistantDrawer) AC.renderAssistantDrawer();
          GT.toast(t('Note d’observation sanitaire enregistrée.'));
        })
        .catch(er => {
          msg.noteSaving = false;
          if (AC.renderAssistantDrawer) AC.renderAssistantDrawer();
          GT.error((er && er.message) || t('Erreur lors de l’opération'));
        });
      return;
    }
    if (kind === 'print') {
      const msg = assistantState.messages[msgIndex];
      const pd = msg && msg.data && msg.data.print_doc;
      if (pd) openAssistantPrintDoc(pd);
      return;
    }
    if (kind === 'nav' && target) {
      location.hash = target;
      if (assistantState.fullPage) {
        assistantState.fullPage = false;
        if (AC.renderAssistantDrawer) AC.renderAssistantDrawer();
      } else if (window.innerWidth < 840) {
        GT.toggleAssistant(false);
      }
      return;
    }
    if (kind === 'qr') {
      if (window.EarTagQR && EarTagQR.openScanner) EarTagQR.openScanner();
      return;
    }
    if (kind === 'ask' && target) {
      if (AC.sendAssistantMessage) AC.sendAssistantMessage(target);
      return;
    }
    if (kind === 'backup') {
      GT.saveBackup({ toastOnly: true })
        .catch(er => GT.error((er && er.message) || t('Erreur lors de l’opération')));
    }
  }

  function applyAssistantEffects(res) {
    const data = (res && res.data) || {};
    if (data.navigate && data.navigate.kind === 'hash' && data.navigate.target) {
      location.hash = data.navigate.target;
      if (assistantState.fullPage) {
        assistantState.fullPage = false;
        if (AC.renderAssistantDrawer) AC.renderAssistantDrawer();
      } else if (window.innerWidth < 840) {
        GT.toggleAssistant(false);
      }
    } else if (data.navigate && data.navigate.kind === 'qr') {
      if (window.EarTagQR && EarTagQR.openScanner) EarTagQR.openScanner();
    }
    if (data.auto_print && data.print_doc) {
      setTimeout(() => openAssistantPrintDoc(data.print_doc), 80);
    }
  }

  Object.assign(AC, {
    buildAssistantChartHTML,
    closeFsViewer,
    openFsViewer,
    openAssistantPrintDoc,
    executeAssistantQuickAction,
    applyAssistantEffects,
  });
})();
