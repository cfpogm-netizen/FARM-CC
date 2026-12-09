/* Module Analyses du sol (#/soil) — Laboratoire capteurs, détection matériel Wi-Fi/LoRa/Câble, téléchargement pilotes & éléments IA. */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return;
  const { GT, html, esc, raw, t, fmt, icon, $, $$, P, call } = FMC;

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

  function renderDetectedHardwareHTML(scan) {
    if (!scan) return '';
    const allDevs = scan.devices || [];
    const filter = state.hwProtoFilter || 'all';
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
      // Approximate topsoil (20cm ~ 2.6 Mt/ha -> ppm * 2.6 ≈ kg/ha active nutrient deficit)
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

  function renderCustomElementsSectionHTML(d, comp) {
    const allEls = d.page_elements || [];
    const els = state.showHiddenElements ? allEls : allEls.filter(e => e.visible);
    if (!allEls.length) return '';
    const lang = I18N.lang === 'ar' ? 'ar' : 'fr';
    return GT.section(t('Éléments personnalisés & vues IA'), html`
      <div class="soil-hw-toolbar">
        <span class="muted">${fmt.int(els.length)} / ${fmt.int(allEls.length)}</span>
        <div class="soil-hw-actions">
          <button type="button" class="btn small ghost" data-toggle-hidden-els>${state.showHiddenElements ? t('Masquer') : t('Afficher')} (${fmt.int(allEls.filter(e => !e.visible).length)})</button>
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

  function renderMetricTabs(d) {
    const specs = [
      ...((d.metrics_spec && d.metrics_spec.chemical) || []),
      ...((d.metrics_spec && d.metrics_spec.physical) || []),
    ];
    const lang = I18N.lang === 'ar' ? 'ar' : 'fr';
    return html`
      <div class="soil-metric-tabs">
        ${specs.map(sp => {
          const active = state.activeMetric === sp.key;
          const lbl = lang === 'ar' ? (sp.short || sp.label_ar) : (sp.short || sp.label_fr);
          return html`<button type="button" class="btn small ${active ? 'primary' : 'ghost'}" data-soil-metric="${sp.key}">${lbl}</button>`;
        })}
        <button type="button" class="btn small ${state.activeMetric === 'npk_combo' ? 'primary' : 'ghost'}" data-soil-metric="npk_combo">${t('NPK combiné')}</button>
      </div>
    `;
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
            ${renderDetectedHardwareHTML(state.hwScan)}
          </div>
          <div class="panel">
            <div class="panel-head"><h3>${t('Capteurs enregistrés (contrôle serveur)')}</h3></div>
            <div class="panel-body">
              ${renderSensorsFleetHTML(sensors)}
            </div>
          </div>
        `)}

        ${renderCustomElementsSectionHTML(d, comp)}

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
          <div class="soil-diag-banner is-${esc(diag.grade || 'no_data')}">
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
              ${renderMetricTabs(d)}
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
                ${rows.length ? rows.map(r => html`<tr class="static">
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
                </tr>`) : html`<tr class="static"><td colspan="14">${GT.empty(t('Aucune analyse de sol enregistrée'), t('Ajoutez une mesure manuelle ou importez des relevés capteurs.'))}</td></tr>`}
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

      const runDetectMaterial = async () => {
        try {
          const res = await call('soil_detect_material', null, null);
          state.hwScan = res;
          const wrap = $('[data-soil-hw-results]', root);
          if (wrap) wrap.innerHTML = renderDetectedHardwareHTML(res).s;
          GT.toast(`${(res.counts && res.counts.total) || 0} périphérique(s) détecté(s).`);
        } catch (err) {
          GT.toast(err.message, { error: true });
        }
      };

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
              if (GT.go) GT.go('office');
              else location.hash = '#/office';
            }
          };
          if (dlg.open) dlg.close();
          dlg.showModal();
        } catch (err) {
          GT.toast(err.message, { error: true });
        }
      };

      const addBtn = $('[data-soil-add]', root);
      if (addBtn) addBtn.onclick = () => openSoilModal(null);

      const impBtn = $('[data-soil-import]', root);
      if (impBtn) impBtn.onclick = () => openImportModal();

      const repBtn = $('[data-soil-report]', root);
      if (repBtn) repBtn.onclick = () => generateReport();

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
          const rows = filteredRows(d);
          tbody.innerHTML = (rows.length ? rows.map(r => html`<tr class="static">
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
          </tr>`) : html`<tr class="static"><td colspan="14">${GT.empty(t('Aucune analyse de sol enregistrée'), '')}</td></tr>`).s;
        };
      }

      root.addEventListener('click', async (e) => {
        if (e.target.closest('[data-soil-detect]')) {
          await runDetectMaterial();
          return;
        }
        if (e.target.closest('[data-soil-dl-open]')) {
          await openDownloadModal();
          return;
        }
        if (e.target.closest('[data-soil-add-elem]')) {
          openAddPageElementModal();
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
          if (wrap) wrap.innerHTML = renderDetectedHardwareHTML(state.hwScan).s;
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
            const res = await call('soil_control_sensor', sid, act, {});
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
          if (sen) openSensorConfigModal(sen);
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
          if (row) openSoilModal(row);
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
