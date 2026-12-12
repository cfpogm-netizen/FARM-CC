/* Modules graphiques, cartes métriques, matériel détecté & éléments dynamiques pour Analyses du sol (#/soil). */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return;
  const { GT, html, esc, raw, t, fmt, icon } = FMC;

  globalThis.FarmSections = globalThis.FarmSections || {};
  const SoilNS = (globalThis.FarmSections.Soil = globalThis.FarmSections.Soil || {});

  const EVENT_LABELS = {
    routine: 'Routine',
    baseline: 'Référence (Baseline)',
    before: 'Avant intervention',
    after: 'Après intervention',
    irrigation: 'Irrigation',
    fertilization: 'Fertilisation',
    amendment: 'Amendement',
    compost: 'Compost',
  };

  const SOURCE_LABELS = {
    manual: 'Manuel',
    lab: 'Laboratoire',
    sensor_api: 'Capteur API',
    import: 'Import fichier',
  };

  const STATUS_TONE = {
    optimal: 'green',
    low: 'warn',
    high: 'warn',
    critical_low: 'red',
    critical_high: 'red',
    missing: '',
  };

  const TREND_LABEL = {
    improved: 'Amélioré',
    worsened: 'Dégradé',
    stable: 'Stable',
    changed: 'Modifié',
    missing: '—',
  };

  const TREND_TONE = {
    improved: 'green',
    worsened: 'red',
    stable: '',
    changed: 'blue',
    missing: '',
  };

  const SENSOR_STATUS_LABEL = {
    online: 'En ligne',
    offline: 'Hors ligne',
    disabled: 'Désactivé',
    error: 'Erreur',
  };

  const SENSOR_STATUS_TONE = {
    online: 'green',
    offline: 'warn',
    disabled: '',
    error: 'red',
  };

  function todayStamp() {
    const d = (GT.meta && GT.meta.today) ? String(GT.meta.today).slice(0, 10) : new Date().toISOString().slice(0, 10);
    return d + 'T08:00';
  }

  function formatReadingAt(iso) {
    if (!iso) return '—';
    const s = String(iso);
    const dPart = s.slice(0, 10);
    const tPart = s.length >= 16 ? s.slice(11, 16) : '';
    const dTxt = fmt.date ? fmt.date(dPart) : dPart;
    return tPart ? `${dTxt} ${tPart}` : dTxt;
  }

  function gaugePosition(ev) {
    if (!ev || ev.value == null || !isFinite(ev.value)) return null;
    const eff = ev.effective_value != null ? Number(ev.effective_value) : Number(ev.value);
    const optMin = Number(ev.opt_min);
    const optMax = Number(ev.opt_max);
    const span = Math.max(0.001, optMax - optMin);
    const lo = optMin - span * 0.75;
    const hi = optMax + span * 0.75;
    const clamp = v => Math.max(2, Math.min(98, v));
    return {
      optStart: clamp(((optMin - lo) / (hi - lo)) * 100),
      optWidth: Math.max(8, Math.min(96, ((optMax - optMin) / (hi - lo)) * 100)),
      marker: clamp(((eff - lo) / (hi - lo)) * 100),
    };
  }

  function metricCardHTML(ev, extraSub) {
    const tone = STATUS_TONE[ev.status] || '';
    const gp = gaugePosition(ev);
    const valStr = ev.value != null ? fmt.num(ev.value, ev.key === 'ph' || ev.key === 'ec_ds_m' ? 2 : 1) : '—';
    const optRange = `${fmt.num(ev.opt_min, ev.key === 'ph' || ev.key === 'ec_ds_m' ? 1 : 0)} – ${fmt.num(ev.opt_max, ev.key === 'ph' || ev.key === 'ec_ds_m' ? 1 : 0)} ${ev.unit}`;
    return html`<div class="soil-metric-card is-${esc(ev.status || 'missing')}">
      <div class="soil-metric-top">
        <div class="soil-metric-id">
          <span class="soil-short-badge">${ev.short}</span>
          <span class="soil-metric-name">${ev.label}</span>
        </div>
        <span class="pill ${tone}">${ev.status_label || t('Non mesuré')}</span>
      </div>
      <div class="soil-metric-val">
        <strong class="num">${valStr}</strong>
        <small>${ev.unit}</small>
        ${extraSub ? html`<span class="soil-metric-sub">${extraSub}</span>` : ''}
      </div>
      <div class="soil-gauge" aria-hidden="true">
        ${gp ? html`
          <span class="soil-gauge-opt" style="left:${gp.optStart.toFixed(1)}%;width:${gp.optWidth.toFixed(1)}%"></span>
          <span class="soil-gauge-pin is-${esc(ev.status)}" style="left:${gp.marker.toFixed(1)}%"></span>
        ` : html`<span class="soil-gauge-empty"></span>`}
      </div>
      <div class="soil-metric-target">${t('Cible optimale')} : <b>${optRange}</b></div>
      ${ev.advice ? html`<div class="soil-metric-advice">${ev.advice}</div>` : ''}
    </div>`;
  }

  function buildTrendChartHTML(d, metricKey, zoneOverride) {
    const specs = [
      ...((d.metrics_spec && d.metrics_spec.chemical) || []),
      ...((d.metrics_spec && d.metrics_spec.physical) || []),
    ];
    const specByKey = Object.fromEntries(specs.map(s => [s.key, s]));
    const seriesMap = d.trend_series || {};
    const lang = I18N.lang === 'ar' ? 'ar' : 'fr';
    const filterZone = zoneOverride ? String(zoneOverride).toLowerCase() : '';
    const pickPts = (arr) => filterZone
      ? (arr || []).filter(pt => String(pt.zone_code || '').toLowerCase() === filterZone)
      : (arr || []);

    if (metricKey === 'npk_combo') {
      const nRaw = pickPts(seriesMap.nitrogen_ppm);
      const pRaw = pickPts(seriesMap.phosphorus_ppm);
      const kRaw = pickPts(seriesMap.potassium_ppm);
      const nPts = nRaw.map((pt, i) => ({ x: i, y: pt.value, tip: `${esc(pt.zone_code)} · ${formatReadingAt(pt.reading_at)} : <b>${fmt.num(pt.value, 1)} ppm</b>` }));
      const pPts = pRaw.map((pt, i) => ({ x: i, y: pt.value, tip: `${esc(pt.zone_code)} · ${formatReadingAt(pt.reading_at)} : <b>${fmt.num(pt.value, 1)} ppm</b>` }));
      const kPts = kRaw.map((pt, i) => ({ x: i, y: pt.value, tip: `${esc(pt.zone_code)} · ${formatReadingAt(pt.reading_at)} : <b>${fmt.num(pt.value, 1)} ppm</b>` }));
      const refArr = nRaw.length >= kRaw.length ? nRaw : kRaw;
      const xLabels = refArr.length > 1
        ? [
            { x: 0, label: String(refArr[0].reading_at || '').slice(5, 10) },
            { x: refArr.length - 1, label: String(refArr[refArr.length - 1].reading_at || '').slice(5, 10) },
          ]
        : refArr.map((pt, i) => ({ x: i, label: String(pt.reading_at || '').slice(5, 10) }));
      return Charts.line({
        series: [
          { label: t('Azote (N)'), color: '#16a34a', points: nPts },
          { label: t('Phosphore (P)'), color: '#ea580c', points: pPts },
          { label: t('Potassium (K)'), color: '#9333ea', points: kPts },
        ],
        height: 230,
        smooth: true,
        markers: true,
        xLabels,
        yFmt: v => fmt.num(v, 0),
        empty: t('Aucune mesure NPK disponible pour tracer la courbe.'),
      });
    }

    const spec = specByKey[metricKey] || specs[0];
    if (!spec) return GT.empty(t('Aucune donnée'), '');
    const ptsRaw = pickPts(seriesMap[spec.key]);
    const pts = ptsRaw.map((pt, i) => ({
      x: i,
      y: pt.value,
      tip: `<b>${esc(pt.zone_code)}</b> · ${esc(formatReadingAt(pt.reading_at))}<br>${esc(t(EVENT_LABELS[pt.event_tag] || pt.event_tag))} : <b>${fmt.num(pt.value, spec.key === 'ph' || spec.key === 'ec_ds_m' ? 2 : 1)} ${esc(spec.unit)}</b>`,
    }));
    const xLabels = ptsRaw.length > 2
      ? [
          { x: 0, label: String(ptsRaw[0].reading_at || '').slice(5, 10) },
          { x: Math.floor((ptsRaw.length - 1) / 2), label: String(ptsRaw[Math.floor((ptsRaw.length - 1) / 2)].reading_at || '').slice(5, 10) },
          { x: ptsRaw.length - 1, label: String(ptsRaw[ptsRaw.length - 1].reading_at || '').slice(5, 10) },
        ]
      : ptsRaw.map((pt, i) => ({ x: i, label: String(pt.reading_at || '').slice(5, 10) }));
    const label = lang === 'ar' ? (spec.label_ar || spec.label_fr) : spec.label_fr;
    return Charts.line({
      label,
      points: pts,
      color: spec.color || '#2c74a7',
      area: true,
      smooth: true,
      markers: true,
      height: 230,
      xLabels,
      band: { from: spec.opt_min, to: spec.opt_max, color: '#16a34a' },
      yFmt: v => fmt.num(v, spec.key === 'ph' || spec.key === 'ec_ds_m' ? 1 : 0),
      empty: t('Aucune mesure enregistrée pour ce paramètre.'),
    });
  }

  function buildComparisonChartHTML(comp, d) {
    if (!comp || !comp.ok) {
      return GT.empty(t('Comparaison avant / après indisponible'), comp && comp.summary ? comp.summary : t('Ajoutez au moins deux relevés pour comparer.'));
    }
    const specs = [
      ...((d.metrics_spec && d.metrics_spec.chemical) || []),
      ...((d.metrics_spec && d.metrics_spec.physical) || []),
    ];
    const specMap = Object.fromEntries(specs.map(s => [s.key, s]));
    const items = (comp.deltas || [])
      .filter(row => row.before != null && row.after != null)
      .map(row => {
        const sp = specMap[row.key] || {};
        const mid = ((Number(sp.opt_min || 0) + Number(sp.opt_max || 0)) / 2);
        const norm = (val) => {
          const v = row.key === 'matric_potential_kpa' && Number(val) > 0 ? -Number(val) : Number(val);
          if (!mid || Math.abs(mid) < 1e-6) return Math.abs(v);
          return Math.max(5, Math.min(220, Math.round((v / mid) * 100)));
        };
        const bTip = `${fmt.num(row.before, 2)} ${row.unit}`;
        const aTip = `${fmt.num(row.after, 2)} ${row.unit}`;
        return {
          label: row.short,
          values: [norm(row.before), norm(row.after)],
          tip: `<b>${esc(row.label)}</b><br>${esc(t('Avant'))} : ${esc(bTip)}<br>${esc(t('Après'))} : ${esc(aTip)}`,
        };
      });
    if (!items.length) {
      return GT.empty(t('Paramètres comparables insuffisants'), '');
    }
    return Charts.bars({
      mode: 'grouped',
      items,
      colors: ['#94a3b8', '#2f7a44'],
      seriesLabels: [t('Avant'), t('Après')],
      height: 220,
      w: 560,
      left: 40,
      yFmt: v => `${fmt.int(v)}%`,
      showValues: false,
    });
  }

  function compareResultHTML(comp, d) {
    if (!comp || !comp.ok) {
      return html`<div class="soil-comp-empty">${GT.empty(t('Comparaison avant / après'), (comp && comp.summary) || t('Enregistrez au moins deux analyses pour comparer.'))}</div>`;
    }
    const b = comp.before || {};
    const a = comp.after || {};
    const verdictCls = comp.verdict === 'improved' ? 'green' : comp.verdict === 'worsened' ? 'red' : 'blue';
    const verdictTxt = comp.verdict === 'improved' ? t('Amélioration globale') : comp.verdict === 'worsened' ? t('Dégradation détectée') : t('Évolution stable');
    const scoreDeltaTxt = comp.score_delta != null ? `${comp.score_delta >= 0 ? '+' : ''}${fmt.num(comp.score_delta, 1)}` : '—';

    return html`
      <div class="soil-comp-summary">
        <div class="soil-comp-pair">
          <div class="soil-comp-endpoint">
            <span class="pill">${t('Avant')} · #${b.id}</span>
            <b>${b.zone_code}</b>
            <small>${formatReadingAt(b.reading_at)} · ${t(EVENT_LABELS[b.event_tag] || b.event_tag)}</small>
            <div class="soil-comp-score">${t('Score')} : <b>${comp.score_before != null ? fmt.num(comp.score_before, 1) : '—'}</b>/100</div>
          </div>
          <div class="soil-comp-arrow" aria-hidden="true">→</div>
          <div class="soil-comp-endpoint is-after">
            <span class="pill green">${t('Après')} · #${a.id}</span>
            <b>${a.zone_code}</b>
            <small>${formatReadingAt(a.reading_at)} · ${t(EVENT_LABELS[a.event_tag] || a.event_tag)}</small>
            <div class="soil-comp-score">${t('Score')} : <b>${comp.score_after != null ? fmt.num(comp.score_after, 1) : '—'}</b>/100</div>
          </div>
          <div class="soil-comp-verdict">
            <span class="pill ${verdictCls}">${verdictTxt}</span>
            <div class="soil-delta-big">${scoreDeltaTxt} <small>${t('pts')}</small></div>
            <div class="soil-comp-counts">${fmt.int(comp.improved_count || 0)} ↑ · ${fmt.int(comp.worsened_count || 0)} ↓ · ${fmt.int(comp.stable_count || 0)} =</div>
          </div>
        </div>
        <p class="soil-comp-text">${comp.summary}</p>
      </div>
      <div class="soil-comp-grid">
        <div class="panel soil-subpanel">
          <div class="panel-head">
            <div>
              <h3>${t('Courbe comparative Avant / Après')}</h3>
              <div class="sub">${t('Indice normalisé (% de la cible optimale) — survolez chaque barre pour les valeurs réelles.')}</div>
            </div>
          </div>
          <div class="panel-body">
            ${raw(buildComparisonChartHTML(comp, d))}
          </div>
        </div>
        <div class="panel soil-subpanel">
          <div class="panel-head"><h3>${t('Tableau des écarts par paramètre')}</h3></div>
          <div class="panel-body table-wrap">
            <table class="t">
              <thead><tr><th>${t('Paramètre')}</th><th class="n">${t('Avant')}</th><th class="n">${t('Après')}</th><th class="n">${t('Variation')}</th><th>${t('Tendance')}</th></tr></thead>
              <tbody>
                ${(comp.deltas || []).map(row => {
                  const dec = row.key === 'ph' || row.key === 'ec_ds_m' ? 2 : 1;
                  const bStr = row.before != null ? `${fmt.num(row.before, dec)} ${row.unit}` : '—';
                  const aStr = row.after != null ? `${fmt.num(row.after, dec)} ${row.unit}` : '—';
                  const dStr = row.delta != null ? `${row.delta >= 0 ? '+' : ''}${fmt.num(row.delta, dec)} ${row.unit}${row.pct_change != null ? ` (${row.pct_change >= 0 ? '+' : ''}${fmt.num(row.pct_change, 1)}%)` : ''}` : '—';
                  return html`<tr class="static">
                    <td><b>${row.short}</b> <small class="muted">${row.label}</small></td>
                    <td class="n">${bStr}</td>
                    <td class="n">${aStr}</td>
                    <td class="n">${dStr}</td>
                    <td><span class="pill ${TREND_TONE[row.trend] || ''}">${t(TREND_LABEL[row.trend] || row.trend)}</span></td>
                  </tr>`;
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
  }

  function renderDetectedHardwareHTML(scan, state) {
    if (!scan) return '';
    const allDevs = scan.devices || [];
    const filter = (state && state.hwProtoFilter) || 'all';
    const devs = filter === 'all' ? allDevs : allDevs.filter(x => x.protocol === filter);
    const cnts = scan.counts || {};
    return html`
      <div class="panel soil-hw-scan-panel">
        <div class="panel-head">
          <div>
            <h3>${t('Matériel détecté')} (Wi-Fi · LoRa · ${t('Câble')})</h3>
            <div class="sub">${fmt.int(cnts.total || 0)} total · ${fmt.int(cnts.installed || 0)} ${t('Installé')} · ${fmt.int(cnts.missing || 0)} ${t('Pilote manquant')}</div>
          </div>
          <div class="soil-hw-tabs">
            <button type="button" class="btn small ${filter === 'all' ? 'primary' : 'ghost'}" data-hw-proto="all">${t('Tous')} (${fmt.int(cnts.total || 0)})</button>
            <button type="button" class="btn small ${filter === 'wifi' ? 'primary' : 'ghost'}" data-hw-proto="wifi">Wi-Fi (${fmt.int(cnts.wifi || 0)})</button>
            <button type="button" class="btn small ${filter === 'lora' ? 'primary' : 'ghost'}" data-hw-proto="lora">LoRa (${fmt.int(cnts.lora || 0)})</button>
            <button type="button" class="btn small ${filter === 'cable' ? 'primary' : 'ghost'}" data-hw-proto="cable">${t('Câble')} (${fmt.int(cnts.cable || 0)})</button>
          </div>
        </div>
        <div class="panel-body">
          ${devs.length ? html`<div class="soil-hw-grid">
            ${devs.map((dev, idx) => {
              const drvOk = dev.driver_status === 'installed';
              const addrTxt = [dev.address, dev.port ? `:${dev.port}` : '', dev.node_id ? `[${dev.node_id}]` : ''].filter(Boolean).join(' ');
              const mShort = (dev.supported_metrics || []).slice(0, 8).map(k => k.replace('_ppm', '').replace('_pct', '%').replace('_ds_m', '').replace('_kpa', '').replace('_c', '°C').toUpperCase()).join(' · ');
              return html`<div class="soil-hw-card" data-dev-idx="${idx}">
                <div class="soil-hw-card-head">
                  <div>
                    <strong>${dev.name}</strong>
                    <div class="muted"><small>${dev.sensor_id}</small></div>
                  </div>
                  <span class="soil-hw-proto">${String(dev.protocol || '').toUpperCase()}</span>
                </div>
                <div class="soil-hw-addr">${addrTxt || '—'}</div>
                <div class="soil-hw-metrics">${mShort}</div>
                <div class="soil-hw-status-line">
                  <span class="pill ${drvOk ? 'green' : 'warn'}">${drvOk ? `${t('Installé')}${dev.driver_addon_id ? ` · ${dev.driver_addon_id}` : ''}` : t('Pilote manquant')}</span>
                  <small class="muted">${dev.reachable ? t('En ligne') : t('Hors ligne')}</small>
                </div>
                <div class="soil-hw-card-foot">
                  <button type="button" class="btn small ${dev.registered ? 'ghost' : 'primary'}" data-reg-detected="${dev.device_uid}">${dev.registered ? t('Enregistré') : t('Connecter')}</button>
                  ${!drvOk ? html`<button type="button" class="btn small" data-ai-driver="${dev.device_uid}">${icon('assistant')}${t('Demander pilote IA')}</button>` : ''}
                </div>
              </div>`;
            })}
          </div>` : GT.empty(t('Aucun périphérique détecté sur ce filtre.'), t('Branchez un capteur USB/LoRa ou vérifiez vos capteurs Wi-Fi puis relancez le scan.'))}
        </div>
      </div>
    `;
  }

  function renderSensorsFleetHTML(sensors) {
    if (!sensors || !sensors.length) {
      return html`<p class="muted">${t('Aucun capteur enregistré pour le moment.')}</p>`;
    }
    return html`<div class="table-wrap">
      <table class="t">
        <thead>
          <tr>
            <th>${t('Capteur')}</th>
            <th>${t('Protocole')}</th>
            <th>${t('Adresse / Node')}</th>
            <th>${t('Zone')}</th>
            <th>${t('Pilote')}</th>
            <th>${t('Intervalle (s)')}</th>
            <th>${t('Statut')}</th>
            <th>${t('Dernière lecture')}</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          ${sensors.map(s => {
            const stKey = s.enabled ? (s.status || 'online') : 'disabled';
            const addr = [s.address, s.port ? `:${s.port}` : '', s.node_id ? `(${s.node_id})` : ''].filter(Boolean).join('');
            return html`<tr class="static">
              <td><b>${s.name}</b><div class="muted"><small>${s.sensor_id}</small></div></td>
              <td><span class="soil-hw-proto">${String(s.protocol || '').toUpperCase()}</span></td>
              <td class="n"><code>${addr || '—'}</code></td>
              <td><b>${s.zone_code}</b></td>
              <td><span class="pill ${s.driver_status === 'installed' ? 'green' : 'warn'}">${s.driver_addon_id || t(s.driver_status === 'installed' ? 'Installé' : 'Pilote manquant')}</span></td>
              <td class="n">${fmt.int(s.sampling_interval_sec || 900)} s</td>
              <td>
                <span class="pill ${SENSOR_STATUS_TONE[stKey] || ''}">${t(SENSOR_STATUS_LABEL[stKey] || stKey)}</span>
                ${s.last_error ? html`<div class="muted"><small>${s.last_error}</small></div>` : ''}
              </td>
              <td>${s.last_reading_at ? formatReadingAt(s.last_reading_at) : '—'}</td>
              <td class="n"><div class="row-actions">
                <button type="button" class="btn small primary" data-sensor-act="trigger_read" data-sensor-id="${s.sensor_id}">${t('Lire')}</button>
                <button type="button" class="btn small ghost" data-sensor-act="test_connection" data-sensor-id="${s.sensor_id}">${t('Tester')}</button>
                <button type="button" class="btn small" data-sensor-cfg="${s.sensor_id}">${t('Configurer')}</button>
                <button type="button" class="btn small ghost" data-sensor-act="${s.enabled ? 'disable' : 'enable'}" data-sensor-id="${s.sensor_id}">${s.enabled ? t('Désactiver') : t('Activer')}</button>
                <button type="button" class="btn small ghost" data-sensor-act="delete" data-sensor-id="${s.sensor_id}">${t('Supprimer')}</button>
              </div></td>
            </tr>`;
          })}
        </tbody>
      </table>
    </div>`;
  }

  function renderDynamicElementBodyHTML(el, d, comp) {
    const cfg = el.config || {};
    const diag = d.diagnostics || {};
    const byKey = diag.by_key || {};
    const latest = d.latest || {};

    if (el.element_type === 'kpi_card') {
      const mKey = cfg.metric_key || 'nitrogen_ppm';
      const ev = byKey[mKey];
      if (!ev) return GT.empty(t('Aucune donnée'), '');
      return metricCardHTML(ev, cfg.zone_code ? `Zone : ${cfg.zone_code}` : '');
    }

    if (el.element_type === 'trend_chart') {
      return buildTrendChartHTML(d, cfg.metric_key || 'nitrogen_ppm', cfg.zone_code || '');
    }

    if (el.element_type === 'compare_curve') {
      return buildComparisonChartHTML(comp, d);
    }

    if (el.element_type === 'table') {
      if (Array.isArray(cfg.columns) && cfg.columns.length && Array.isArray(cfg.rows)) {
        return html`<div class="table-wrap"><table class="t">
          <thead><tr>${cfg.columns.map(c => html`<th>${c}</th>`)}</tr></thead>
          <tbody>${cfg.rows.map(r => html`<tr class="static">${r.map(cell => html`<td>${cell}</td>`)}</tr>`)}</tbody>
        </table></div>`;
      }
      const zones = d.zones || [];
      return html`<div class="table-wrap"><table class="t">
        <thead><tr><th>${t('Zone')}</th><th class="n">${t('Analyses enregistrées')}</th><th>${t('Dernier relevé')}</th></tr></thead>
        <tbody>
          ${zones.length ? zones.slice(0, cfg.limit || 10).map(z => html`<tr class="static">
            <td><b>${z.zone_code}</b></td>
            <td class="n">${fmt.int(z.count || 0)}</td>
            <td>${formatReadingAt(z.last_at)}</td>
          </tr>`) : html`<tr class="static"><td colspan="3">${t('Aucune donnée')}</td></tr>`}
        </tbody>
      </table></div>`;
    }

    if (el.element_type === 'calc_panel') {
      const areaHa = Math.max(0.01, Number(cfg.area_ha || 1.0));
      const targetN = Number(cfg.target_n || 55);
      const targetP = Number(cfg.target_p || 35);
      const targetK = Number(cfg.target_k || 190);
      const curN = Number(latest.nitrogen_ppm != null ? latest.nitrogen_ppm : 0);
      const curP = Number(latest.phosphorus_ppm != null ? latest.phosphorus_ppm : 0);
      const curK = Number(latest.potassium_ppm != null ? latest.potassium_ppm : 0);
      const defN = Math.max(0, Math.round((targetN - curN) * 2.6 * areaHa));
      const defP = Math.max(0, Math.round((targetP - curP) * 2.6 * areaHa));
      const defK = Math.max(0, Math.round((targetK - curK) * 2.6 * areaHa));
      return html`
        <div class="muted"><small>${t('Surface (ha)')} : <b>${fmt.num(areaHa, 2)} ha</b> · ${t('Déficit estimé')}</small></div>
        <div class="soil-calc-grid">
          <div class="soil-calc-box"><div class="muted">N (→ ${targetN} ppm)</div><strong>${fmt.int(defN)} kg</strong></div>
          <div class="soil-calc-box"><div class="muted">P (→ ${targetP} ppm)</div><strong>${fmt.int(defP)} kg</strong></div>
          <div class="soil-calc-box"><div class="muted">K (→ ${targetK} ppm)</div><strong>${fmt.int(defK)} kg</strong></div>
        </div>
      `;
    }

    return GT.empty(t('Aucune donnée'), '');
  }

  function renderCustomElementsSectionHTML(d, comp, state) {
    const allEls = d.page_elements || [];
    const showHidden = !!(state && state.showHiddenElements);
    const els = showHidden ? allEls : allEls.filter(e => e.visible);
    if (!allEls.length) return '';
    const lang = I18N.lang === 'ar' ? 'ar' : 'fr';
    return GT.section(t('Éléments personnalisés & vues IA'), html`
      <div class="soil-hw-toolbar">
        <span class="muted">${fmt.int(els.length)} / ${fmt.int(allEls.length)}</span>
        <div class="soil-hw-actions">
          <button type="button" class="btn small ghost" data-toggle-hidden-els>${showHidden ? t('Masquer') : t('Afficher')} (${fmt.int(allEls.filter(e => !e.visible).length)})</button>
          <button type="button" class="btn small" data-soil-add-elem>${icon('plus')}${t('Ajouter un élément')}</button>
        </div>
      </div>
      <div class="soil-elements-grid">
        ${els.map((el, i) => html`
          <div class="panel soil-dyn-card ${el.visible ? '' : 'is-hidden-el'}">
            <div class="panel-head soil-dyn-head">
              <div>
                <h3>${lang === 'ar' && el.title_ar ? el.title_ar : el.title} ${!el.visible ? html`<span class="pill">${t('Masqué')}</span>` : ''}</h3>
                ${el.subtitle ? html`<div class="sub">${el.subtitle}</div>` : ''}
              </div>
              <div class="soil-dyn-controls">
                ${i > 0 ? html`<button type="button" class="btn small ghost" data-el-move="-1" data-el-key="${el.element_key}" aria-label="Up">↑</button>` : ''}
                ${i < els.length - 1 ? html`<button type="button" class="btn small ghost" data-el-move="1" data-el-key="${el.element_key}" aria-label="Down">↓</button>` : ''}
                <button type="button" class="btn small ghost" data-el-toggle="${el.element_key}">${el.visible ? t('Masquer') : t('Afficher')}</button>
                <button type="button" class="btn small ghost" data-el-remove="${el.element_key}">${t('Supprimer')}</button>
              </div>
            </div>
            <div class="panel-body">
              ${raw(renderDynamicElementBodyHTML(el, d, comp))}
            </div>
          </div>
        `)}
      </div>
    `);
  }

  function renderMetricTabs(d, state) {
    const specs = [
      ...((d.metrics_spec && d.metrics_spec.chemical) || []),
      ...((d.metrics_spec && d.metrics_spec.physical) || []),
    ];
    const lang = I18N.lang === 'ar' ? 'ar' : 'fr';
    const activeMetric = (state && state.activeMetric) || 'nitrogen_ppm';
    return html`
      <div class="soil-metric-tabs">
        ${specs.map(sp => {
          const active = activeMetric === sp.key;
          const lbl = lang === 'ar' ? (sp.short || sp.label_ar) : (sp.short || sp.label_fr);
          return html`<button type="button" class="btn small ${active ? 'primary' : 'ghost'}" data-soil-metric="${sp.key}">${lbl}</button>`;
        })}
        <button type="button" class="btn small ${activeMetric === 'npk_combo' ? 'primary' : 'ghost'}" data-soil-metric="npk_combo">${t('NPK combiné')}</button>
      </div>
    `;
  }

  function renderHistoryRowsHTML(rows, emptySubtitle) {
    if (!rows.length) {
      return html`<tr class="static"><td colspan="14">${GT.empty(t('Aucune analyse de sol enregistrée'), emptySubtitle || '')}</td></tr>`;
    }
    return rows.map(r => html`<tr class="static">
      <td><b>${formatReadingAt(r.reading_at)}</b>${r.intervention_ref ? html`<div class="muted"><small>${r.intervention_ref}</small></div>` : ''}</td>
      <td><b>${r.zone_code}</b>${r.field_name ? html`<div class="muted"><small>${r.field_name}</small></div>` : ''}</td>
      <td>${r.sensor_id || '—'}</td>
      <td><span class="pill ${r.event_tag === 'after' ? 'green' : r.event_tag === 'before' || r.event_tag === 'baseline' ? 'blue' : ''}">${t(EVENT_LABELS[r.event_tag] || r.event_tag)}</span></td>
      <td><small class="muted">${t(SOURCE_LABELS[r.source] || r.source)}</small></td>
      <td class="n">${r.nitrogen_ppm != null ? fmt.num(r.nitrogen_ppm, 1) : '—'}</td>
      <td class="n">${r.phosphorus_ppm != null ? fmt.num(r.phosphorus_ppm, 1) : '—'}</td>
      <td class="n">${r.potassium_ppm != null ? fmt.num(r.potassium_ppm, 1) : '—'}</td>
      <td class="n">${r.ph != null ? fmt.num(r.ph, 2) : '—'}</td>
      <td class="n">${r.ec_ds_m != null ? fmt.num(r.ec_ds_m, 2) : '—'}</td>
      <td class="n">${r.vwc_pct != null ? fmt.num(r.vwc_pct, 1) : '—'}</td>
      <td class="n">${r.matric_potential_kpa != null ? fmt.num(r.matric_potential_kpa, 1) : '—'}</td>
      <td class="n">${r.soil_temp_c != null ? fmt.num(r.soil_temp_c, 1) : '—'}</td>
      <td class="n"><div class="row-actions">
        <button type="button" class="btn small ghost" title="${t('Définir comme relevé Avant')}" data-pick-before="${r.id}">${t('Avant')}</button>
        <button type="button" class="btn small ghost" title="${t('Définir comme relevé Après')}" data-pick-after="${r.id}">${t('Après')}</button>
        <button type="button" class="btn small" data-edit-soil="${r.id}">${t('Modifier')}</button>
        <button type="button" class="btn small ghost" data-del-soil="${r.id}">${t('Supprimer')}</button>
      </div></td>
    </tr>`);
  }

  Object.assign(SoilNS, {
    EVENT_LABELS,
    SOURCE_LABELS,
    STATUS_TONE,
    TREND_LABEL,
    TREND_TONE,
    SENSOR_STATUS_LABEL,
    SENSOR_STATUS_TONE,
    todayStamp,
    formatReadingAt,
    gaugePosition,
    metricCardHTML,
    buildTrendChartHTML,
    buildComparisonChartHTML,
    compareResultHTML,
    renderDetectedHardwareHTML,
    renderSensorsFleetHTML,
    renderDynamicElementBodyHTML,
    renderCustomElementsSectionHTML,
    renderMetricTabs,
    renderHistoryRowsHTML,
  });
})();
