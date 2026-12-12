/* Module Analyses du sol (#/soil) — Vue principale, état local & routage des événements.
 * Sous-modules : sections/farm/soil/charts_cards.js (graphiques/cartes) & soil/modals.js (modales/rapports). */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return;
  const { GT, html, raw, t, fmt, icon, $, $$, P, call } = FMC;
  const SoilNS = (globalThis.FarmSections && globalThis.FarmSections.Soil) || {};
  const {
    EVENT_LABELS,
    formatReadingAt,
    metricCardHTML,
    buildTrendChartHTML,
    compareResultHTML,
    renderDetectedHardwareHTML,
    renderSensorsFleetHTML,
    renderCustomElementsSectionHTML,
    renderMetricTabs,
    renderHistoryRowsHTML,
    createModals,
  } = SoilNS;

  const state = {
    zone_code: '',
    event_tag: '',
    date_from: '',
    date_to: '',
    search: '',
    activeMetric: 'nitrogen_ppm',
    compareMode: 'auto',
    before_id: '',
    after_id: '',
    before_date: '',
    after_date: '',
    intervention_ref: '',
    customCompare: null,
    hwScan: null,
    hwProtoFilter: 'all',
    showHiddenElements: false,
  };

  function filteredRows(d) {
    const rows = d.readings || [];
    const q = String(state.search || '').trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(r =>
      String(r.zone_code || '').toLowerCase().includes(q) ||
      String(r.sensor_id || '').toLowerCase().includes(q) ||
      String(r.field_name || '').toLowerCase().includes(q) ||
      String(r.intervention_ref || '').toLowerCase().includes(q) ||
      String(r.event_tag || '').toLowerCase().includes(q) ||
      String(r.notes || '').toLowerCase().includes(q)
    );
  }

  P.soil = {
    title: () => t('Analyses du sol'),
    load: () => call('soil_overview', state.zone_code, state.date_from, state.date_to, state.event_tag),
    view(d) {
      const sum = d.summary || {};
      const diag = d.diagnostics || {};
      const comp = state.customCompare || d.default_compare || {};
      const readings = d.readings || [];
      const rows = filteredRows(d);
      const latest = d.latest;
      const gradeTone = diag.grade === 'optimal' ? 'green' : diag.grade === 'attention' ? 'warn' : diag.grade === 'critical' ? 'red' : '';
      const chemList = diag.chemical || [];
      const physList = diag.physical || [];
      const sensors = d.sensors || [];

      return html`
        ${GT.head(
          t('Analyses du sol'),
          t('Laboratoire capteurs & historique agronomique : chimie NPK/pH/EC, physique VWC/tension/température et comparaison avant/après.'),
          html`
            <button type="button" class="btn primary" data-soil-add>${icon('plus')}${t('Nouvelle analyse')}</button>
            <button type="button" class="btn" data-soil-detect>${icon('search')}${t('Détecter le matériel')}</button>
            <button type="button" class="btn" data-soil-import>${icon('upload')}${t('Importer capteur')}</button>
            <button type="button" class="btn" data-soil-add-elem>${icon('dashboard')}${t('Ajouter un élément')}</button>
            <button type="button" class="btn" data-soil-report>${icon('office')}${t('Rapport de laboratoire (Bureau IA)')}</button>
            <button type="button" class="btn ghost" data-soil-ask>${icon('assistant')}${t('Analyser avec l’assistant')}</button>
          `
        )}

        <dl class="kpi-strip four">
          <div>
            <dt>${t('Score santé du sol')}</dt>
            <dd>${sum.score != null ? fmt.num(sum.score, 1) : '—'}<small>/100</small></dd>
            <dd class="kpi-sub"><span class="pill ${gradeTone}">${diag.grade_label || t('Aucune donnée')}</span></dd>
          </div>
          <div>
            <dt>${t('Analyses enregistrées')}</dt>
            <dd>${fmt.int(sum.filtered_readings || 0)}<small>/ ${fmt.int(sum.total_readings || 0)}</small></dd>
          </div>
          <div>
            <dt>${t('Zones & capteurs')}</dt>
            <dd>${fmt.int(sum.zones_count || 0)}<small>${t('zones')} · ${fmt.int(sum.sensors_count || 0)} ${t('capteurs')}</small></dd>
          </div>
          <div>
            <dt>${t('Dernier relevé')}</dt>
            <dd>${latest ? latest.zone_code : '—'}</dd>
            <dd class="kpi-sub">${latest ? formatReadingAt(latest.reading_at) : t('Aucun relevé')}</dd>
          </div>
        </dl>

        ${GT.section(t('Matériel & capteurs connectés (Wi-Fi · LoRa · Câble)'), html`
          <div class="soil-hw-toolbar">
            <div class="soil-hw-actions">
              <button type="button" class="btn small primary" data-soil-detect>${icon('search')}${t(state.hwScan ? 'Scanner à nouveau' : 'Détecter le matériel')}</button>
              <button type="button" class="btn small" data-soil-dl-open>${icon('upload')}${t('Télécharger pilote (downloads/)')}</button>
            </div>
            <span class="muted">${fmt.int(sensors.length)} ${t('capteurs')}</span>
          </div>
          <div data-soil-hw-results>
            ${renderDetectedHardwareHTML(state.hwScan, state)}
          </div>
          <div class="panel">
            <div class="panel-head"><h3>${t('Capteurs enregistrés (contrôle serveur)')}</h3></div>
            <div class="panel-body">
              ${renderSensorsFleetHTML(sensors)}
            </div>
          </div>
        `)}

        ${renderCustomElementsSectionHTML(d, comp, state)}

        <div class="soil-filter-bar panel">
          <div class="soil-filter-fields">
            <label>
              <span>${t('Zone / Parcelle')}</span>
              <select data-filter-zone>
                <option value="">${t('Toutes les zones')}</option>
                ${(d.zones || []).map(z => html`<option value="${z.zone_code}" ${state.zone_code === z.zone_code ? raw('selected') : ''}>${z.zone_code} (${fmt.int(z.count)})</option>`)}
              </select>
            </label>
            <label>
              <span>${t('Tag / Intervention')}</span>
              <select data-filter-tag>
                <option value="">${t('Tous les tags')}</option>
                ${(d.event_tags || []).map(tag => html`<option value="${tag}" ${state.event_tag === tag ? raw('selected') : ''}>${t(EVENT_LABELS[tag] || tag)}</option>`)}
              </select>
            </label>
            <label>
              <span>${t('Du')}</span>
              <input type="date" data-filter-from value="${state.date_from}">
            </label>
            <label>
              <span>${t('Au')}</span>
              <input type="date" data-filter-to value="${state.date_to}">
            </label>
          </div>
          <div class="soil-filter-actions">
            <button type="button" class="btn small primary" data-filter-apply>${t('Filtrer')}</button>
            <button type="button" class="btn small ghost" data-filter-reset>${t('Réinitialiser')}</button>
          </div>
        </div>

        <div class="soil-groups-grid">
          <section class="panel soil-group-panel">
            <div class="panel-head">
              <div>
                <h2>${t('Éléments chimiques & nutriments')}</h2>
                <div class="sub">${t('Ce dont le sol a besoin : N, P, K, pH et conductivité électrique (EC / sels dissous).')}</div>
              </div>
              <span class="pill blue">${t('Chimie')}</span>
            </div>
            <div class="panel-body">
              ${chemList.length
                ? html`<div class="soil-metrics-list">${chemList.map(ev => {
                    const tds = (ev.key === 'ec_ds_m' && latest && latest.tds_ppm_est != null) ? `≈ ${fmt.int(latest.tds_ppm_est)} ppm TDS` : '';
                    return metricCardHTML(ev, tds);
                  })}</div>`
                : GT.empty(t('Aucune mesure chimique enregistrée'), t('Ajoutez un relevé N, P, K, pH ou EC.'))}
            </div>
          </section>

          <section class="panel soil-group-panel">
            <div class="panel-head">
              <div>
                <h2>${t('Éléments physiques & environnementaux')}</h2>
                <div class="sub">${t('Comment se porte le sol : humidité volumique (VWC %), tension hydrique et température.')}</div>
              </div>
              <span class="pill green">${t('Physique')}</span>
            </div>
            <div class="panel-body">
              ${physList.length
                ? html`<div class="soil-metrics-list">${physList.map(ev => metricCardHTML(ev, ''))}</div>`
                : GT.empty(t('Aucune mesure physique enregistrée'), t('Ajoutez VWC %, tension matricielle ou température du sol.'))}
            </div>
          </section>
        </div>

        ${GT.section(t('Diagnostic agronomique & aptitude du sol'), html`
          <div class="soil-diag-banner is-${diag.grade || 'no_data'}">
            <span class="pill ${gradeTone}">${diag.grade_label || t('Aucune donnée')}</span>
            <p>${diag.summary || ''}</p>
          </div>
          ${diag.has_data ? html`
            <div class="soil-suit-grid">
              <div class="soil-suit-box is-good">
                <h4>${t('Adaptée pour')}</h4>
                <ul>${(diag.good_for || []).map(x => html`<li>${x}</li>`)}</ul>
              </div>
              <div class="soil-suit-box is-bad">
                <h4>${t('Déconseillée / Risques')}</h4>
                <ul>${(diag.bad_for || []).map(x => html`<li>${x}</li>`)}</ul>
              </div>
              <div class="soil-suit-box is-needs">
                <h4>${t('Besoins & actions recommandées')}</h4>
                ${(diag.needs && diag.needs.length)
                  ? html`<ul>${diag.needs.map(x => html`<li>${x}</li>`)}</ul>`
                  : html`<p class="muted">${t('Tous les paramètres mesurés sont dans la zone optimale.')}</p>`}
              </div>
            </div>
          ` : ''}
        `)}

        ${GT.section(t('Courbes d’évolution historique'), html`
          <div class="panel soil-chart-panel">
            <div class="panel-head soil-chart-head">
              <div>
                <h3>${t('Tendances temporelles des capteurs')}</h3>
                <div class="sub">${t('La bande verte indique la zone cible optimale agronomique.')}</div>
              </div>
              ${renderMetricTabs(d, state)}
            </div>
            <div class="panel-body" data-soil-trend-wrap>
              ${raw(buildTrendChartHTML(d, state.activeMetric))}
            </div>
          </div>
        `)}

        ${GT.section(t('Comparaison Avant / Après'), html`
          <div class="panel soil-compare-controls">
            <div class="soil-comp-modes">
              <button type="button" class="btn small ${state.compareMode === 'auto' ? 'primary' : 'ghost'}" data-comp-mode="auto">${t('Auto (Avant / Après)')}</button>
              <button type="button" class="btn small ${state.compareMode === 'ids' ? 'primary' : 'ghost'}" data-comp-mode="ids">${t('Deux relevés précis')}</button>
              <button type="button" class="btn small ${state.compareMode === 'dates' ? 'primary' : 'ghost'}" data-comp-mode="dates">${t('Deux dates')}</button>
            </div>
            <div class="soil-comp-inputs" data-comp-inputs>
              ${state.compareMode === 'ids' ? html`
                <label>
                  <span>${t('Relevé Avant')}</span>
                  <select data-comp-before-id>
                    <option value="">${t('Sélectionner…')}</option>
                    ${readings.map(r => html`<option value="${r.id}" ${String(state.before_id) === String(r.id) ? raw('selected') : ''}>#${r.id} · ${r.zone_code} · ${formatReadingAt(r.reading_at)} (${t(EVENT_LABELS[r.event_tag] || r.event_tag)})</option>`)}
                  </select>
                </label>
                <label>
                  <span>${t('Relevé Après')}</span>
                  <select data-comp-after-id>
                    <option value="">${t('Sélectionner…')}</option>
                    ${readings.map(r => html`<option value="${r.id}" ${String(state.after_id) === String(r.id) ? raw('selected') : ''}>#${r.id} · ${r.zone_code} · ${formatReadingAt(r.reading_at)} (${t(EVENT_LABELS[r.event_tag] || r.event_tag)})</option>`)}
                  </select>
                </label>
              ` : state.compareMode === 'dates' ? html`
                <label>
                  <span>${t('Date Avant')}</span>
                  <input type="date" data-comp-before-date value="${state.before_date}">
                </label>
                <label>
                  <span>${t('Date Après')}</span>
                  <input type="date" data-comp-after-date value="${state.after_date}">
                </label>
              ` : html`
                <label>
                  <span>${t('Référence intervention (optionnel)')}</span>
                  <input type="text" data-comp-iref value="${state.intervention_ref}" placeholder="${t('Ex: IRR-2026-01')}">
                </label>
              `}
              <button type="button" class="btn small primary" data-comp-run>${t('Comparer')}</button>
            </div>
          </div>
          <div data-soil-comp-wrap>
            ${compareResultHTML(comp, d)}
          </div>
        `)}

        ${GT.section(t('Historique complet des analyses'), html`
          <div class="soil-history-bar">
            <input type="search" class="soil-search" data-soil-search value="${state.search}" placeholder="${t('Rechercher par zone, capteur, intervention ou notes…')}">
            <span class="muted">${fmt.int(rows.length)} ${t('relevé(s)')}</span>
          </div>
          <div class="table-wrap">
            <table class="t">
              <thead>
                <tr>
                  <th>${t('Date / Heure')}</th>
                  <th>${t('Zone')}</th>
                  <th>${t('Capteur')}</th>
                  <th>${t('Tag')}</th>
                  <th>${t('Source')}</th>
                  <th class="n">N</th>
                  <th class="n">P</th>
                  <th class="n">K</th>
                  <th class="n">pH</th>
                  <th class="n">EC</th>
                  <th class="n">VWC%</th>
                  <th class="n">kPa</th>
                  <th class="n">°C</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                ${renderHistoryRowsHTML(rows, t('Ajoutez une mesure manuelle ou importez des relevés capteurs.'))}
              </tbody>
            </table>
          </div>
        `)}
      `;
    },

    bind(root, d) {
      if (window.Charts && Charts.bind) Charts.bind(root);
      const readings = d.readings || [];
      const sensors = d.sensors || [];
      const pageElements = d.page_elements || [];
      const modals = createModals(d, state);

      const runDetectMaterial = async () => {
        try {
          const res = await call('soil_detect_material', null, null);
          state.hwScan = res;
          const wrap = $('[data-soil-hw-results]', root);
          if (wrap) wrap.innerHTML = renderDetectedHardwareHTML(res, state).s;
          GT.toast(`${(res.counts && res.counts.total) || 0} périphérique(s) détecté(s).`);
        } catch (err) {
          GT.toast(err.message, { error: true });
        }
      };

      const runComparison = async () => {
        try {
          const bId = state.compareMode === 'ids' && state.before_id ? +state.before_id : null;
          const aId = state.compareMode === 'ids' && state.after_id ? +state.after_id : null;
          const bDate = state.compareMode === 'dates' ? (state.before_date || '') : '';
          const aDate = state.compareMode === 'dates' ? (state.after_date || '') : '';
          const iRef = state.compareMode === 'auto' ? (state.intervention_ref || '') : '';
          const comp = await call('compare_soil_readings', bId, aId, state.zone_code || '', iRef, bDate, aDate);
          state.customCompare = comp;
          const wrap = $('[data-soil-comp-wrap]', root);
          if (wrap) {
            wrap.innerHTML = compareResultHTML(comp, d).s;
            if (window.Charts && Charts.bind) Charts.bind(wrap);
          }
        } catch (err) {
          GT.toast(err.message, { error: true });
        }
      };

      const addBtn = $('[data-soil-add]', root);
      if (addBtn) addBtn.onclick = () => modals.openSoilModal(null);

      const impBtn = $('[data-soil-import]', root);
      if (impBtn) impBtn.onclick = () => modals.openImportModal();

      const repBtn = $('[data-soil-report]', root);
      if (repBtn) repBtn.onclick = () => modals.generateReport();

      const askBtn = $('[data-soil-ask]', root);
      if (askBtn) {
        askBtn.onclick = () => {
          if (!GT.askAssistant) {
            GT.toast(t('Assistant indisponible.'), { error: true });
            return;
          }
          const isAr = I18N.lang === 'ar';
          const z = state.zone_code ? ` ${state.zone_code}` : '';
          const prompt = isAr
            ? `حلّل نتائج مخبر التربة${z} مع تقييم العناصر الكيميائية والفيزيائية وملاءمة المحاصيل ومقارنة قبل وبعد.`
            : `Analyse complète du sol${z} : besoins chimiques (N, P, K, pH, EC), état physique (VWC, tension, température), aptitude des cultures et comparaison avant/après.`;
          GT.askAssistant(prompt);
        };
      }

      const applyBtn = $('[data-filter-apply]', root);
      if (applyBtn) {
        applyBtn.onclick = () => {
          state.zone_code = ($('[data-filter-zone]', root) || {}).value || '';
          state.event_tag = ($('[data-filter-tag]', root) || {}).value || '';
          state.date_from = ($('[data-filter-from]', root) || {}).value || '';
          state.date_to = ($('[data-filter-to]', root) || {}).value || '';
          state.customCompare = null;
          GT.refresh();
        };
      }

      const resetBtn = $('[data-filter-reset]', root);
      if (resetBtn) {
        resetBtn.onclick = () => {
          state.zone_code = '';
          state.event_tag = '';
          state.date_from = '';
          state.date_to = '';
          state.search = '';
          state.customCompare = null;
          GT.refresh();
        };
      }

      const searchEl = $('[data-soil-search]', root);
      if (searchEl) {
        searchEl.oninput = () => {
          state.search = searchEl.value;
          const tbody = $('table tbody', root);
          if (!tbody) return;
          tbody.innerHTML = renderHistoryRowsHTML(filteredRows(d), '').s;
        };
      }

      root.addEventListener('click', async (e) => {
        if (e.target.closest('[data-soil-detect]')) {
          await runDetectMaterial();
          return;
        }
        if (e.target.closest('[data-soil-dl-open]')) {
          await modals.openDownloadModal();
          return;
        }
        if (e.target.closest('[data-soil-add-elem]')) {
          modals.openAddPageElementModal();
          return;
        }
        if (e.target.closest('[data-toggle-hidden-els]')) {
          state.showHiddenElements = !state.showHiddenElements;
          GT.refresh();
          return;
        }

        const hwTab = e.target.closest('[data-hw-proto]');
        if (hwTab) {
          state.hwProtoFilter = hwTab.dataset.hwProto || 'all';
          const wrap = $('[data-soil-hw-results]', root);
          if (wrap) wrap.innerHTML = renderDetectedHardwareHTML(state.hwScan, state).s;
          return;
        }

        const regBtn = e.target.closest('[data-reg-detected]');
        if (regBtn && state.hwScan) {
          const dev = (state.hwScan.devices || []).find(x => x.device_uid === regBtn.dataset.regDetected);
          if (dev) {
            try {
              await call('register_soil_sensor', dev);
              GT.toast(`${dev.sensor_id} connecté.`);
              GT.refresh();
            } catch (err) {
              GT.toast(err.message, { error: true });
            }
          }
          return;
        }

        const aiDrvBtn = e.target.closest('[data-ai-driver]');
        if (aiDrvBtn && state.hwScan) {
          const dev = (state.hwScan.devices || []).find(x => x.device_uid === aiDrvBtn.dataset.aiDriver);
          if (dev && GT.askAssistant) {
            GT.askAssistant(
              `Installe ou génère un pilote pour le capteur sol ${dev.sensor_id} (${dev.protocol}, ${dev.address || dev.node_id || 'local'}), vérifie downloads/ via download_driver_package ou Addons/ via addon_scaffold, puis teste-le.`
            );
          }
          return;
        }

        const sActBtn = e.target.closest('[data-sensor-act]');
        if (sActBtn) {
          const sid = sActBtn.dataset.sensorId;
          const act = sActBtn.dataset.sensorAct;
          if (act === 'delete' && !await GT.confirm(t('Supprimer ce capteur ?'), { danger: true })) return;
          try {
            await call('soil_control_sensor', sid, act, {});
            GT.toast(act === 'trigger_read' ? `Lecture enregistrée (${sid})` : `${sid} : ${act} OK`);
            GT.refresh();
          } catch (err) {
            GT.toast(err.message, { error: true });
          }
          return;
        }

        const sCfgBtn = e.target.closest('[data-sensor-cfg]');
        if (sCfgBtn) {
          const sen = sensors.find(x => x.sensor_id === sCfgBtn.dataset.sensorCfg);
          if (sen) modals.openSensorConfigModal(sen);
          return;
        }

        const elMove = e.target.closest('[data-el-move]');
        if (elMove) {
          const dir = Number(elMove.dataset.elMove);
          const keys = (state.showHiddenElements ? pageElements : pageElements.filter(x => x.visible)).map(x => x.element_key);
          const idx = keys.indexOf(elMove.dataset.elKey);
          if (idx >= 0 && idx + dir >= 0 && idx + dir < keys.length) {
            const tmp = keys[idx];
            keys[idx] = keys[idx + dir];
            keys[idx + dir] = tmp;
            await call('soil_manage_page_element', 'reorder', { order: keys });
            GT.refresh();
          }
          return;
        }

        const elTog = e.target.closest('[data-el-toggle]');
        if (elTog) {
          await call('soil_manage_page_element', 'toggle', { element_key: elTog.dataset.elToggle });
          GT.refresh();
          return;
        }

        const elRem = e.target.closest('[data-el-remove]');
        if (elRem) {
          if (!await GT.confirm(t('Supprimer cet élément ?'), { danger: true })) return;
          await call('soil_manage_page_element', 'remove', { element_key: elRem.dataset.elRemove });
          GT.refresh();
          return;
        }

        const mBtn = e.target.closest('[data-soil-metric]');
        if (mBtn) {
          state.activeMetric = mBtn.dataset.soilMetric;
          $$('[data-soil-metric]', root).forEach(b => {
            const on = b.dataset.soilMetric === state.activeMetric;
            b.classList.toggle('primary', on);
            b.classList.toggle('ghost', !on);
          });
          const wrap = $('[data-soil-trend-wrap]', root);
          if (wrap) {
            wrap.innerHTML = buildTrendChartHTML(d, state.activeMetric).s;
            if (window.Charts && Charts.bind) Charts.bind(wrap);
          }
          return;
        }

        const cModeBtn = e.target.closest('[data-comp-mode]');
        if (cModeBtn) {
          state.compareMode = cModeBtn.dataset.compMode;
          GT.refresh();
          return;
        }

        if (e.target.closest('[data-comp-run]')) {
          if (state.compareMode === 'ids') {
            state.before_id = ($('[data-comp-before-id]', root) || {}).value || '';
            state.after_id = ($('[data-comp-after-id]', root) || {}).value || '';
            if (!state.before_id || !state.after_id) {
              GT.toast(t('Sélectionnez les deux relevés Avant et Après.'), { warning: true });
              return;
            }
          } else if (state.compareMode === 'dates') {
            state.before_date = ($('[data-comp-before-date]', root) || {}).value || '';
            state.after_date = ($('[data-comp-after-date]', root) || {}).value || '';
            if (!state.before_date || !state.after_date) {
              GT.toast(t('Sélectionnez les deux dates Avant et Après.'), { warning: true });
              return;
            }
          } else {
            state.intervention_ref = ($('[data-comp-iref]', root) || {}).value || '';
          }
          await runComparison();
          return;
        }

        const pb = e.target.closest('[data-pick-before]');
        if (pb) {
          state.compareMode = 'ids';
          state.before_id = pb.dataset.pickBefore;
          if (!state.after_id && readings.length) {
            const alt = readings.find(x => String(x.id) !== String(state.before_id));
            if (alt) state.after_id = String(alt.id);
          }
          if (state.before_id && state.after_id) {
            state.customCompare = await call('compare_soil_readings', +state.before_id, +state.after_id, state.zone_code || '', '', '', '');
          }
          GT.refresh();
          return;
        }

        const pa = e.target.closest('[data-pick-after]');
        if (pa) {
          state.compareMode = 'ids';
          state.after_id = pa.dataset.pickAfter;
          if (!state.before_id && readings.length > 1) {
            const alt = readings.find(x => String(x.id) !== String(state.after_id));
            if (alt) state.before_id = String(alt.id);
          }
          if (state.before_id && state.after_id) {
            state.customCompare = await call('compare_soil_readings', +state.before_id, +state.after_id, state.zone_code || '', '', '', '');
          }
          GT.refresh();
          return;
        }

        const ed = e.target.closest('[data-edit-soil]');
        if (ed) {
          const row = readings.find(x => String(x.id) === ed.dataset.editSoil);
          if (row) modals.openSoilModal(row);
          return;
        }

        const dl = e.target.closest('[data-del-soil]');
        if (dl) {
          if (!await GT.confirm(t('Supprimer ce relevé d’analyse de sol ?'), { danger: true })) return;
          try {
            await call('delete_soil_analysis', +dl.dataset.delSoil);
            state.customCompare = null;
            GT.toast(t('Relevé supprimé.'));
            GT.refresh();
          } catch (err) {
            GT.toast(err.message, { error: true });
          }
        }
      });
    },
  };
})();
