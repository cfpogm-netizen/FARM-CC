/* Modales & rapports du module Analyses du sol (#/soil) : relevés, import CSV/JSON, pilotes, configuration capteurs & éléments de page. */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return;
  const { GT, html, t, fmt, icon, $, call } = FMC;

  globalThis.FarmSections = globalThis.FarmSections || {};
  const SoilNS = (globalThis.FarmSections.Soil = globalThis.FarmSections.Soil || {});

  SoilNS.createModals = function createModals(d, state) {
    const EVENT_LABELS = SoilNS.EVENT_LABELS || {};
    const SOURCE_LABELS = SoilNS.SOURCE_LABELS || {};
    const todayStamp = SoilNS.todayStamp || (() => new Date().toISOString().slice(0, 10) + 'T08:00');

    const openDownloadModal = async () => {
      let items = [];
      try {
        items = await call('soil_downloads_list');
      } catch (_) {
        items = [];
      }
      const dlg = $('#dlg');
      if (!dlg) return;
      dlg.className = 'wide';
      const renderDlBody = () => html`
        <div class="dlg-head">
          <h2>${t('Téléchargement pilote avec reprise (downloads/)')}</h2>
          <button type="button" class="btn small ghost" data-close aria-label="${t('Fermer')}">×</button>
        </div>
        <div class="dlg-body">
          <div class="form-grid">
            <label><span>${t('URL du paquet pilote (.zip, .tar.gz, .json, .py)')}</span><input type="url" data-dl-url placeholder="https://example.org/soil_lora_driver.zip"></label>
            <label><span>${t('Nom de fichier (optionnel)')}</span><input type="text" data-dl-name placeholder="soil_lora_driver.zip"></label>
            <label><span>${t('Empreinte SHA-256 (optionnelle)')}</span><input type="text" data-dl-sha placeholder=""></label>
            <label class="row"><input type="checkbox" data-dl-priv><span>${t('Autoriser réseau local / LAN privé')}</span></label>
          </div>
          <div class="form-error" data-dl-err hidden></div>
          <div class="soil-dl-list">
            <h4>${t('Paquets dans downloads/')}</h4>
            ${items.length ? items.map(it => html`
              <div class="soil-dl-row">
                <div>
                  <b>${it.filename}</b>
                  <div class="muted"><small>${it.status} · ${fmt.int(it.bytes_downloaded || 0)} B${it.progress_pct != null ? ` (${it.progress_pct}%)` : ''}</small></div>
                </div>
                <div class="row-actions">
                  ${it.resumable && it.url ? html`<button type="button" class="btn small" data-dl-resume="${it.url}" data-dl-fn="${it.filename}">${t('Télécharger / Reprendre')}</button>` : ''}
                  ${!it.resumable ? html`<button type="button" class="btn small primary" data-dl-install="${it.filename}">${t('Installer dans Addons/')}</button>` : ''}
                </div>
              </div>
            `) : html`<p class="muted">${t('Aucune donnée')}</p>`}
          </div>
        </div>
        <div class="dlg-foot">
          <button type="button" class="btn" data-close>${t('Fermer')}</button>
          <button type="button" class="btn primary" data-dl-start>${t('Télécharger / Reprendre')}</button>
        </div>
      `.s;
      dlg.innerHTML = renderDlBody();
      dlg.onclick = async (e) => {
        if (e.target.closest('[data-close]')) { dlg.close(); return; }
        const errEl = $('[data-dl-err]', dlg);
        if (e.target.closest('[data-dl-start]') || e.target.closest('[data-dl-resume]')) {
          const rBtn = e.target.closest('[data-dl-resume]');
          const urlVal = rBtn ? rBtn.dataset.dlResume : (($('[data-dl-url]', dlg) || {}).value || '').trim();
          const fnVal = rBtn ? rBtn.dataset.dlFn : (($('[data-dl-name]', dlg) || {}).value || '').trim();
          const shaVal = (($('[data-dl-sha]', dlg) || {}).value || '').trim();
          const allowPriv = Boolean(($('[data-dl-priv]', dlg) || {}).checked);
          if (!urlVal) {
            if (errEl) { errEl.textContent = 'URL requise.'; errEl.hidden = false; }
            return;
          }
          try {
            const res = await call('soil_download_driver', urlVal, fnVal, shaVal, allowPriv, false);
            GT.toast(res.ok ? `${res.filename} (${res.bytes_downloaded} B)` : (res.error || 'Interrompu — reprise disponible'), { error: !res.ok });
            items = await call('soil_downloads_list');
            dlg.innerHTML = renderDlBody();
          } catch (err) {
            if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
          }
          return;
        }
        const instBtn = e.target.closest('[data-dl-install]');
        if (instBtn) {
          try {
            const res = await call('soil_install_driver', instBtn.dataset.dlInstall, '', '', '', state.zone_code || 'PLOT-1', true);
            GT.toast(`Pilote installé : ${res.addon_id} (${res.sensors_updated || 0} capteur(s) mis à jour)`);
            dlg.close();
            GT.refresh();
          } catch (err) {
            if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
          }
        }
      };
      if (dlg.open) dlg.close();
      dlg.showModal();
    };

    const openSensorConfigModal = (sensor) => {
      if (!sensor) return;
      const cal = sensor.calibration || {};
      GT.form({
        title: `${t('Configurer le capteur')} · ${sensor.sensor_id}`,
        values: {
          sampling_interval_sec: sensor.sampling_interval_sec || 900,
          n_offset: (cal.nitrogen_ppm && cal.nitrogen_ppm.offset) || 0,
          ph_offset: (cal.ph && cal.ph.offset) || 0,
          ec_offset: (cal.ec_ds_m && cal.ec_ds_m.offset) || 0,
          vwc_offset: (cal.vwc_pct && cal.vwc_pct.offset) || 0,
        },
        fields: [
          { name: 'sampling_interval_sec', type: 'number', label: t('Intervalle d’échantillonnage (secondes)'), min: 10, max: 86400, required: true },
          { section: t('Calibration (échelle & décalage)'), name: 'n_offset', type: 'number', step: '0.1', label: 'Offset Azote N (ppm)' },
          { name: 'ph_offset', type: 'number', step: '0.01', label: 'Offset pH' },
          { name: 'ec_offset', type: 'number', step: '0.01', label: 'Offset EC (dS/m)' },
          { name: 'vwc_offset', type: 'number', step: '0.1', label: 'Offset VWC (%)' },
        ],
        onSubmit: async (v) => {
          await call('soil_control_sensor', sensor.sensor_id, 'set_interval', { sampling_interval_sec: +v.sampling_interval_sec });
          await call('soil_control_sensor', sensor.sensor_id, 'set_calibration', {
            calibration: {
              nitrogen_ppm: { scale: 1.0, offset: +v.n_offset || 0 },
              ph: { scale: 1.0, offset: +v.ph_offset || 0 },
              ec_ds_m: { scale: 1.0, offset: +v.ec_offset || 0 },
              vwc_pct: { scale: 1.0, offset: +v.vwc_offset || 0 },
            },
          });
        },
        done: t('Capteur mis à jour.'),
      });
    };

    const openAddPageElementModal = () => {
      GT.form({
        title: t('Élément de page Analyses du sol'),
        values: {
          element_type: 'trend_chart',
          title: '',
          subtitle: '',
          metric_key: 'vwc_pct',
          zone_code: state.zone_code || '',
          area_ha: 1.0,
        },
        fields: [
          {
            name: 'element_type',
            type: 'choice',
            label: t('Type d’élément'),
            choices: [
              { value: 'kpi_card', label: t('Carte KPI') },
              { value: 'trend_chart', label: t('Courbe d’évolution') },
              { value: 'compare_curve', label: t('Courbe Avant / Après') },
              { value: 'table', label: t('Tableau') },
              { value: 'calc_panel', label: t('Calculateur NPK') },
            ],
          },
          { name: 'title', label: t('Titre'), required: true, placeholder: 'Suivi VWC %' },
          { name: 'subtitle', label: t('Sous-titre'), placeholder: '' },
          {
            name: 'metric_key',
            type: 'choice',
            label: t('Paramètre'),
            choices: [
              { value: 'nitrogen_ppm', label: 'N (ppm)' },
              { value: 'phosphorus_ppm', label: 'P (ppm)' },
              { value: 'potassium_ppm', label: 'K (ppm)' },
              { value: 'ph', label: 'pH' },
              { value: 'ec_ds_m', label: 'EC (dS/m)' },
              { value: 'vwc_pct', label: 'VWC (%)' },
              { value: 'matric_potential_kpa', label: 'Tension (kPa)' },
              { value: 'soil_temp_c', label: 'Température (°C)' },
              { value: 'npk_combo', label: 'NPK combiné' },
            ],
          },
          { name: 'zone_code', label: t('Zone / Parcelle'), placeholder: 'PLOT-1' },
          { name: 'area_ha', type: 'number', step: '0.1', label: t('Surface (ha)') },
        ],
        onSubmit: v => call('soil_manage_page_element', 'add', {
          element_type: v.element_type,
          title: v.title,
          subtitle: v.subtitle,
          config: {
            metric_key: v.metric_key,
            zone_code: v.zone_code,
            area_ha: +v.area_ha || 1.0,
          },
        }),
        done: t('Élément ajouté.'),
      });
    };

    const openSoilModal = (existing) => {
      const crops = d.crops || [];
      const lang = I18N.lang === 'ar' ? 'ar' : 'fr';
      const cropChoices = [{ value: '', label: t('— Aucune culture spécifique —') }].concat(
        crops.map(c => ({
          value: c.code,
          label: lang === 'ar' ? (c.name_ar || c.name_fr || c.name || c.code) : (c.name_fr || c.name || c.code),
        }))
      );
      const cur = existing ? Object.assign({}, existing) : {
        zone_code: state.zone_code || 'PLOT-1',
        sensor_id: '',
        field_name: '',
        crop_type_code: '',
        reading_at: todayStamp(),
        event_tag: 'routine',
        intervention_ref: '',
        source: 'manual',
        notes: '',
      };
      if (cur.reading_at) cur.reading_at = String(cur.reading_at).slice(0, 16).replace(' ', 'T');

      GT.form({
        title: existing ? t('Modifier l’analyse du sol') : t('Nouvelle analyse du sol'),
        wide: true,
        values: cur,
        fields: [
          { section: 'Zone, capteur & contexte', name: 'zone_code', label: t('Zone / Parcelle'), required: true, placeholder: 'PLOT-A1' },
          { name: 'sensor_id', label: t('ID Capteur'), placeholder: 'SENS-01' },
          { name: 'field_name', label: t('Nom du champ / serre'), placeholder: t('Champ Nord') },
          { name: 'crop_type_code', type: 'choice', label: t('Culture cible'), choices: cropChoices },
          { name: 'reading_at', type: 'datetime-local', label: t('Date et heure du relevé'), required: true },
          {
            name: 'event_tag',
            type: 'choice',
            label: t('Tag / Événement'),
            choices: (d.event_tags || Object.keys(EVENT_LABELS)).map(k => ({ value: k, label: t(EVENT_LABELS[k] || k) })),
          },
          { name: 'intervention_ref', label: t('Référence intervention / lot'), placeholder: 'IRR-2026-01' },
          {
            name: 'source',
            type: 'choice',
            label: t('Source de la mesure'),
            choices: Object.keys(SOURCE_LABELS).map(k => ({ value: k, label: t(SOURCE_LABELS[k]) })),
          },
          { section: 'Éléments chimiques & nutriments (Ce dont le sol a besoin)', name: 'nitrogen_ppm', type: 'number', step: '0.1', label: t('Azote N (ppm)'), placeholder: '30 – 80' },
          { name: 'phosphorus_ppm', type: 'number', step: '0.1', label: t('Phosphore P (ppm)'), placeholder: '20 – 55' },
          { name: 'potassium_ppm', type: 'number', step: '0.1', label: t('Potassium K (ppm)'), placeholder: '120 – 260' },
          { name: 'ph', type: 'number', step: '0.01', label: t('pH (activité hydrogène)'), placeholder: '6.2 – 7.5' },
          { name: 'ec_ds_m', type: 'number', step: '0.01', label: t('Conductivité électrique EC (dS/m)'), placeholder: '0.4 – 1.8' },
          { section: 'Éléments physiques & environnementaux (État du sol)', name: 'vwc_pct', type: 'number', step: '0.1', label: t('Humidité volumique VWC (%)'), placeholder: '22 – 38' },
          { name: 'matric_potential_kpa', type: 'number', step: '0.1', label: t('Tension hydrique / Potentiel matriciel (kPa)'), placeholder: '-35 à -10' },
          { name: 'soil_temp_c', type: 'number', step: '0.1', label: t('Température du sol (°C)'), placeholder: '15 – 26' },
          { name: 'notes', type: 'textarea', label: t('Notes d’observation / amendement') },
        ],
        onSubmit: v => call('save_soil_analysis', Object.assign({}, v, { id: existing ? existing.id : undefined })),
        done: t('Analyse du sol enregistrée.'),
      });
    };

    const openImportModal = () => {
      const dlg = $('#dlg');
      if (!dlg) return;
      dlg.className = 'wide';
      dlg.innerHTML = html`
        <div class="dlg-head">
          <h2>${t('Importer des données capteur (CSV / JSON)')}</h2>
          <button type="button" class="btn small ghost" data-close aria-label="${t('Fermer')}">×</button>
        </div>
        <div class="dlg-body">
          <p class="muted">${t('Collez un tableau JSON, un flux CSV avec en-têtes (zone_code, sensor_id, reading_at, event_tag, nitrogen_ppm, phosphorus_ppm, potassium_ppm, ph, ec_ds_m, vwc_pct, matric_potential_kpa, soil_temp_c) ou chargez un fichier.')}</p>
          <div class="soil-import-toolbar">
            <label class="btn small">
              ${icon('upload')}${t('Choisir un fichier (.csv / .json)')}
              <input type="file" accept=".csv,.json,.txt" hidden data-import-file>
            </label>
            <button type="button" class="btn small ghost" data-import-sample>${t('Charger un exemple Avant / Après')}</button>
          </div>
          <textarea class="soil-import-textarea" rows="10" data-import-text placeholder="zone_code,sensor_id,reading_at,event_tag,intervention_ref,nitrogen_ppm,phosphorus_ppm,potassium_ppm,ph,ec_ds_m,vwc_pct,matric_potential_kpa,soil_temp_c"></textarea>
          <div class="form-error" data-import-err hidden></div>
        </div>
        <div class="dlg-foot">
          <button type="button" class="btn" data-close>${t('Annuler')}</button>
          <button type="button" class="btn primary" data-import-submit>${t('Importer les relevés')}</button>
        </div>
      `.s;

      const txtEl = $('[data-import-text]', dlg);
      const errEl = $('[data-import-err]', dlg);
      const fileEl = $('[data-import-file]', dlg);

      if (fileEl) {
        fileEl.onchange = () => {
          const f = fileEl.files && fileEl.files[0];
          if (!f) return;
          const reader = new FileReader();
          reader.onload = () => { if (txtEl) txtEl.value = String(reader.result || ''); };
          reader.readAsText(f);
        };
      }

      dlg.onclick = async (e) => {
        if (e.target.closest('[data-close]')) { dlg.close(); return; }
        if (e.target.closest('[data-import-sample]')) {
          const z = state.zone_code || 'PLOT-N1';
          if (txtEl) {
            txtEl.value = [
              'zone_code,sensor_id,reading_at,event_tag,intervention_ref,nitrogen_ppm,phosphorus_ppm,potassium_ppm,ph,ec_ds_m,vwc_pct,matric_potential_kpa,soil_temp_c,notes',
              `${z},SENS-NPK-01,2026-11-20T07:30,before,IRR-FERT-01,21,16,110,6.1,0.35,14.5,-62,21.0,Avant irrigation et fertilisation`,
              `${z},SENS-NPK-01,2026-11-24T07:30,after,IRR-FERT-01,48,34,195,6.7,1.05,29.5,-22,20.2,Apres fertigation equilibree`,
            ].join('\n');
          }
          return;
        }
        if (e.target.closest('[data-import-submit]')) {
          const rawTxt = txtEl ? txtEl.value.trim() : '';
          if (!rawTxt) {
            if (errEl) { errEl.textContent = t('Collez ou sélectionnez des données CSV/JSON.'); errEl.hidden = false; }
            return;
          }
          if (errEl) errEl.hidden = true;
          try {
            const res = await call('ingest_soil_readings', rawTxt);
            dlg.close();
            GT.toast(t('{n} relevé(s) importé(s).', { n: res.imported || 0 }));
            state.customCompare = null;
            GT.refresh();
          } catch (err) {
            if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
          }
        }
      };
      if (dlg.open) dlg.close();
      dlg.showModal();
    };

    const generateReport = async () => {
      try {
        const bId = state.compareMode === 'ids' && state.before_id ? +state.before_id : null;
        const aId = state.compareMode === 'ids' && state.after_id ? +state.after_id : null;
        const res = await call('generate_soil_lab_report', state.zone_code || '', bId, aId);
        const repTitle = res.title || t('Rapport laboratoire du sol');
        GT.toast(t('Rapport enregistré dans le Bureau IA : {f}', { f: repTitle }));
        const dlg = $('#dlg');
        if (!dlg) return;
        dlg.className = 'wide';
        dlg.innerHTML = html`
          <div class="dlg-head">
            <h2>${repTitle}</h2>
            <button type="button" class="btn small ghost" data-close aria-label="${t('Fermer')}">×</button>
          </div>
          <div class="dlg-body">
            <div class="soil-report-meta">
              <span>${t('Bureau IA')} · ${t('Rapport laboratoire du sol')}</span>
            </div>
            <pre class="soil-report-pre">${res.clean_content || res.markdown || ''}</pre>
          </div>
          <div class="dlg-foot">
            <button type="button" class="btn" data-close>${t('Fermer')}</button>
            <button type="button" class="btn primary" data-go-office>${icon('office')}${t('Ouvrir le Bureau IA')}</button>
          </div>
        `.s;
        dlg.onclick = (e) => {
          if (e.target.closest('[data-close]')) { dlg.close(); return; }
          if (e.target.closest('[data-go-office]')) {
            dlg.close();
            location.hash = '#/office';
          }
        };
        if (dlg.open) dlg.close();
        dlg.showModal();
      } catch (err) {
        GT.toast(err.message, { error: true });
      }
    };

    return {
      openDownloadModal,
      openSensorConfigModal,
      openAddPageElementModal,
      openSoilModal,
      openImportModal,
      generateReport,
    };
  };
})();
