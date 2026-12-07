/* Page Tableau de bord — KPIs, courbes et répartition visuelle sans listes ni tableaux. */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, $$, icon, P, call, chartLine, chartBars, chartDonut, COLORS, dateLabels, monthYearLabel, seriesPts, head, btn, section, panel } = PageCommon;

  function compactNum(v) {
    const n = Number(v || 0);
    const abs = Math.abs(n);
    if (abs >= 1000000) return (Math.round(n / 100000) / 10) + 'M';
    if (abs >= 10000) return Math.round(n / 1000) + 'k';
    if (abs >= 1000) return (Math.round(n / 100) / 10) + 'k';
    return fmt.int(n);
  }

  function sumNums(arr, getter) {
    return arr.reduce((acc, item) => acc + (Number(getter(item)) || 0), 0);
  }

  function buildMilkStats(series) {
    const valid = (series || []).filter(s => s && s.liters != null && isFinite(s.liters));
    if (!valid.length) return { total: 0, avgDay: 0, peak: 0, deltaPct: null };
    const total = sumNums(valid, s => s.liters);
    const avgDay = total / valid.length;
    const peak = valid.reduce((m, s) => Math.max(m, Number(s.liters) || 0), 0);
    let deltaPct = null;
    if (valid.length >= 8) {
      const half = Math.floor(valid.length / 2);
      const prev = sumNums(valid.slice(0, half), s => s.liters) / half;
      const cur = sumNums(valid.slice(valid.length - half), s => s.liters) / half;
      if (prev > 0) deltaPct = Math.round(((cur - prev) / prev) * 100);
    }
    return { total, avgDay, peak, deltaPct };
  }

  function renderBenchRow(label, actual, target) {
    const val = actual == null || !isFinite(actual) ? null : Number(actual);
    const maxScale = Math.max(target * 1.5, val || 0, 1);
    const pct = val != null ? Math.min(100, Math.round((val / maxScale) * 100)) : 0;
    const targetPct = Math.min(96, Math.round((target / maxScale) * 100));
    const ok = val != null && val <= target;
    const warn = val != null && val > target && val <= target * 1.25;
    const cls = val == null ? 'is-empty' : ok ? 'is-ok' : warn ? 'is-warn' : 'is-bad';
    return html`<div class="dash-bench-item ${cls}">
      <div class="dash-bench-top">
        <span class="dash-bench-lbl">${label}</span>
        <span class="dash-bench-val num">${val != null ? fmt.int(val) : '—'} <small>${t('j')} / ${t('cible')} ${fmt.int(target)}${t('j')}</small></span>
      </div>
      <div class="dash-bench-track">
        <div class="dash-bench-fill" style="width:${pct}%"></div>
        <span class="dash-bench-target" style="--target:${targetPct}%" title="${t('Cible')}: ${target} ${t('j')}"></span>
      </div>
    </div>`;
  }

  P.dashboard = {
    title: () => t('Tableau de bord'),
    _dateFrom: '',
    _dateTo: '',
    _scope: 'all',
    _donutMode: 'phases',
    async load() {
      const df = P.dashboard._dateFrom || null;
      const dt = P.dashboard._dateTo || null;
      const sc = P.dashboard._scope || 'all';
      const [cowDash, farmDash, cat] = await Promise.all([
        call('dashboard'),
        call('farm_dashboard', df, dt, sc).catch(() => null),
        call('catalog_state').catch(() => null),
      ]);
      return Object.assign({}, cowDash, { farm: farmDash, catalog: cat });
    },
    view(d) {
      const c = d.counts || { cows: 0, heifers: 0, calves: 0 };
      const items = d.agenda || [];
      const tasks = d.tasks || [];
      const board = d.board || [];
      const withdrawals = d.withdrawals || [];
      const k = d.kpis || {};
      const pts = seriesPts(d.milk_series || [], 'liters', 'L');
      const milkStats = buildMilkStats(d.milk_series || []);

      const farm = d.farm || null;
      const fk = (farm && farm.kpis) || {};
      const spCards = (farm && farm.species_cards) || [];
      const crops = (farm && farm.enabled_crops) || [];
      const plots = (farm && farm.cultivations) || [];
      const farmAlerts = (farm && farm.alerts) || [];
      const fin = (farm && farm.finance) || {};
      const finMonths = fin.months || [];
      const catSp = (d.catalog && d.catalog.animal_types) || [];
      const catCr = (d.catalog && d.catalog.crop_types) || [];
      const spLabel = s => I18N.lang === 'ar' ? (s.name_ar || s.name_fr || s.code) : (s.name_fr || s.name_ar || s.code);
      const scopeCur = P.dashboard._scope || 'all';

      const totalAnimals = fk.total_animals != null ? fk.total_animals : (c.cows + c.heifers + c.calves);
      const activeSpecies = fk.active_species || Math.max(1, spCards.length);
      const totalCalvingsUpcoming = sumNums(d.upcoming_calvings || [], m => (m.cows || 0) + (m.heifers || 0));

      const overdueTasks = tasks.filter(x => x.overdue || (x.due_date && fmt.days(x.due_date) < 0)).length;
      const critCount = farmAlerts.filter(a => a.severity === 'critical').length + withdrawals.length;
      const warnCount = farmAlerts.filter(a => a.severity === 'warning').length + items.length;
      const infoCount = farmAlerts.filter(a => a.severity === 'info').length;
      const attentionTotal = critCount + (fk.low_stock_count || 0) + overdueTasks + items.length;
      const attentionRoute = withdrawals.length ? '#/health' : (fk.low_stock_count ? '#/warehouse' : (overdueTasks || tasks.length ? '#/tasks' : '#/alerts'));
      const primarySpeciesRoute = spCards.length && spCards[0].code !== 'cows' ? `#/species/${spCards[0].code}` : '#/herd';
      const primaryCropRoute = crops.length ? `#/crop/${crops[0].code}` : '#/warehouse';

      const phaseDefs = [
        { key: 'pregnant', label: t(GT.PHASE.pregnant), color: COLORS.cow },
        { key: 'inseminated', label: t(GT.PHASE.inseminated), color: COLORS.blue },
        { key: 'heat', label: t(GT.PHASE.heat), color: '#de8729' },
        { key: 'open', label: t(GT.PHASE.open), color: '#f2c316' },
        { key: 'dry', label: t(GT.PHASE.dry), color: COLORS.hay },
      ];
      const phaseSegs = phaseDefs.map(p => ({
        label: p.label,
        value: board.filter(b => b.phase === p.key).length,
        color: p.color,
        route: '#/repro',
      }));

      const spPalette = [COLORS.cow, COLORS.blue, '#de8729', '#7a6aa8', '#c6a05a', COLORS.red];
      const speciesSegs = spCards.map((s, idx) => ({
        label: spLabel(s),
        value: Number(s.headcount || 0),
        color: spPalette[idx % spPalette.length],
        route: s.code === 'cows' ? '#/herd' : `#/species/${s.code}`,
      }));

      const hasMultiSpecies = spCards.length > 1;
      const donutMode = hasMultiSpecies && P.dashboard._donutMode === 'species' ? 'species' : 'phases';

      const profitVal = Number(fk.profit || 0);
      const revVal = Number(fk.revenue || 0);
      const expVal = Number(fk.expenses || 0);
      const revShare = (revVal + expVal) > 0 ? Math.round((revVal / (revVal + expVal)) * 100) : 50;

      const sevTotal = critCount + warnCount + infoCount;
      const critW = sevTotal > 0 ? Math.round((critCount / sevTotal) * 100) : 0;
      const warnW = sevTotal > 0 ? Math.round((warnCount / sevTotal) * 100) : 0;
      const infoW = sevTotal > 0 ? Math.max(0, 100 - critW - warnW) : 0;

      return html`
        ${head(fmt.long(GT.meta.today).replace(/^./, s => s.toUpperCase()),
          t('{a} espèce(s) · {n} sujets · {h} ha cultivés.', { a: activeSpecies, n: totalAnimals, h: fmt.num(fk.total_crop_ha || 0, 1) }),
          html`${btn('event', t('Événement'), 'primary', 'plus')}${btn('herdmilk', t('Lait du jour'), '', 'plus')}<button type="button" class="btn" data-scan-qr>${icon('qrcode')}${t('Scanner QR')}</button>`)}

        <div id="gt-intervention-slot"></div>
        <div id="gt-addons-dashboard-slot"></div>

        ${farm ? html`
          <div class="dash-filter-bar">
            <div class="fld-inline">
              <label for="df-scope">${t('Périmètre')}</label>
              <select id="df-scope" class="field-in">
                <option value="all" ${scopeCur === 'all' ? raw('selected') : ''}>${t('Toute la ferme')}</option>
                <option value="species" ${scopeCur === 'species' ? raw('selected') : ''}>${t('Tous les animaux')}</option>
                <option value="crop" ${scopeCur === 'crop' ? raw('selected') : ''}>${t('Toutes les cultures')}</option>
                <option value="overhead" ${scopeCur === 'overhead' ? raw('selected') : ''}>${t('Frais généraux')}</option>
                ${catSp.filter(s => s.enabled).map(s => html`<option value="species:${s.code}" ${scopeCur === ('species:' + s.code) ? raw('selected') : ''}>${spLabel(s)}</option>`)}
                ${catCr.filter(cr => cr.enabled).map(cr => html`<option value="crop:${cr.code}" ${scopeCur === ('crop:' + cr.code) ? raw('selected') : ''}>${spLabel(cr)}</option>`)}
              </select>
            </div>
            <div class="fld-inline">
              <label for="df-from">${t('Du')}</label>
              <input id="df-from" type="date" class="field-in" value="${P.dashboard._dateFrom || ''}">
            </div>
            <div class="fld-inline">
              <label for="df-to">${t('Au')}</label>
              <input id="df-to" type="date" class="field-in" value="${P.dashboard._dateTo || ''}">
            </div>
            <button type="button" class="btn small" data-df-apply>${t('Appliquer')}</button>
            ${(P.dashboard._dateFrom || P.dashboard._dateTo || scopeCur !== 'all') ? html`<button type="button" class="btn small ghost" data-df-reset>${t('Réinitialiser')}</button>` : ''}
          </div>
        ` : ''}

        <div class="kpi-strip dash-kpi-hero" role="region" aria-label="${t('Indicateurs clés')}">
          <button type="button" class="dash-kpi-card" data-go="${primarySpeciesRoute}">
            <div class="dash-kpi-top">
              <span class="dash-kpi-lbl">${t('Cheptel actif')}</span>
              <span class="dash-kpi-ic">${icon('cow')}</span>
            </div>
            <div class="dash-kpi-val num">${fmt.int(totalAnimals)}</div>
            <div class="dash-kpi-sub">
              <span>${t('{n} esp.', { n: activeSpecies })} · ${fmt.num(fk.occupancy_pct || 0, 0)}% ${t('occ.')}</span>
            </div>
            <div class="dash-kpi-bar"><i style="width:${Math.min(100, Math.round(fk.occupancy_pct || 0))}%;background:var(--green)"></i></div>
          </button>

          <button type="button" class="dash-kpi-card" data-go="#/milk">
            <div class="dash-kpi-top">
              <span class="dash-kpi-lbl">${t('Lait moyen / vache')}</span>
              <span class="dash-kpi-ic is-blue">${icon('milk')}</span>
            </div>
            <div class="dash-kpi-val num">${d.recent_avg != null ? fmt.num(d.recent_avg, 1) : '—'}<small>${d.recent_avg != null ? t('L/j') : ''}</small></div>
            <div class="dash-kpi-sub">
              <span>${t('30 j')}: <b>${compactNum(milkStats.total)} ${t('L')}</b></span>
              ${milkStats.deltaPct != null ? html`<span class="dash-delta ${milkStats.deltaPct >= 0 ? 'is-up' : 'is-down'}">${milkStats.deltaPct >= 0 ? '+' : ''}${milkStats.deltaPct}%</span>` : ''}
            </div>
            <div class="dash-kpi-bar"><i style="width:${milkStats.peak > 0 ? Math.min(100, Math.round((milkStats.avgDay / milkStats.peak) * 100)) : 0}%;background:var(--blue)"></i></div>
          </button>

          <button type="button" class="dash-kpi-card" data-go="#/costs">
            <div class="dash-kpi-top">
              <span class="dash-kpi-lbl">${t('Résultat net')}</span>
              <span class="dash-kpi-ic ${profitVal < 0 ? 'is-red' : 'is-green'}">${icon('calendar')}</span>
            </div>
            <div class="dash-kpi-val num" style="color:${profitVal < 0 ? 'var(--red)' : 'var(--green)'}">${profitVal > 0 ? '+' : ''}${compactNum(profitVal)}<small>${t('DA')}</small></div>
            <div class="dash-kpi-sub">
              <span>${t('Marge')}: <b>${fmt.num(fk.margin_pct || 0, 1)}%</b></span>
              <span>${compactNum(revVal)} / ${compactNum(expVal)}</span>
            </div>
            <div class="dash-kpi-bar"><i style="width:${revShare}%;background:${profitVal < 0 ? 'var(--red)' : 'var(--green)'}"></i></div>
          </button>

          <button type="button" class="dash-kpi-card" data-go="${attentionRoute}">
            <div class="dash-kpi-top">
              <span class="dash-kpi-lbl">${t('Vigilance ferme')}</span>
              <span class="dash-kpi-ic ${attentionTotal ? 'is-warn' : 'is-green'}">${icon('warn')}</span>
            </div>
            <div class="dash-kpi-val num" style="color:${critCount ? 'var(--red)' : attentionTotal ? 'var(--orange)' : 'var(--green)'}">${fmt.int(attentionTotal)}</div>
            <div class="dash-kpi-sub">
              <span>${attentionTotal ? t('Points à suivre') : t('Tout est à jour')}</span>
            </div>
            <div class="dash-kpi-bar"><i style="width:${attentionTotal ? Math.min(100, attentionTotal * 14) : 100}%;background:${critCount ? 'var(--red)' : attentionTotal ? 'var(--orange)' : 'var(--green)'}"></i></div>
          </button>

          <button type="button" class="dash-kpi-card" data-go="${crops.length ? primaryCropRoute : '#/warehouse'}">
            <div class="dash-kpi-top">
              <span class="dash-kpi-lbl">${crops.length ? t('Cultures & Stocks') : t('Entrepôt')}</span>
              <span class="dash-kpi-ic">${icon(crops.length ? 'sprout' : 'warehouse')}</span>
            </div>
            <div class="dash-kpi-val num">${crops.length ? fmt.num(fk.total_crop_ha || 0, 1) : compactNum(fk.warehouse_value || 0)}<small>${crops.length ? t('ha') : t('DA')}</small></div>
            <div class="dash-kpi-sub">
              <span>${crops.length ? t('{n} parcelle(s)', { n: fk.active_plots_count || 0 }) : t('Valeur stock')} · ${t('{n} faible(s)', { n: fk.low_stock_count || 0 })}</span>
            </div>
            <div class="dash-kpi-bar"><i style="width:${fk.low_stock_count ? 35 : 88}%;background:${fk.low_stock_count ? 'var(--orange)' : 'var(--conifer-3)'}"></i></div>
          </button>
        </div>

        ${withdrawals.length ? html`<div class="dash-wd-strip" role="alert">
          <div class="dash-wd-info">
            ${icon('warn')}
            <div>
              <strong>${t('Lait à écarter')} : ${fmt.int(withdrawals.length)}</strong>
              <span>${t("Délai d'attente sanitaire actif sur le troupeau laitier")}</span>
            </div>
          </div>
          <div class="dash-wd-acts">
            <button type="button" class="btn small" data-more="dash-wd">${t('Voir les numéros')}</button>
            <button type="button" class="btn small ghost" data-go="#/health">${t('Santé')} →</button>
          </div>
        </div>` : ''}

        <div class="dash-grid-main">
          ${panel(t('Courbe de production laitière (30 j)'), html`
            <div class="dash-chart-stats">
              <div class="dash-mini-stat">
                <span>${t('Volume 30 j')}</span>
                <strong class="num">${fmt.int(milkStats.total)} <small>${t('L')}</small></strong>
              </div>
              <div class="dash-mini-stat">
                <span>${t('Moyenne / jour')}</span>
                <strong class="num">${fmt.int(milkStats.avgDay)} <small>${t('L')}</small></strong>
              </div>
              <div class="dash-mini-stat">
                <span>${t('Pic journalier')}</span>
                <strong class="num">${fmt.int(milkStats.peak)} <small>${t('L')}</small></strong>
              </div>
            </div>
            ${chartLine({
              points: pts,
              smooth: true,
              area: true,
              color: COLORS.blue,
              height: 225,
              xLabels: dateLabels(pts, 5),
              yFmt: v => fmt.int(v),
              avg: milkStats.avgDay > 0 ? { value: milkStats.avgDay, label: `${t('Moy.')} ${fmt.int(milkStats.avgDay)} L` } : null,
              label: t('Lait livré'),
              emptyHtml: `<p class="muted" style="margin:0 0 10px">${esc(t('Pas encore de lait saisi.'))}</p><button type="button" class="btn small primary" data-do="herdmilk">${esc(t('Lait du jour'))}</button>`,
            })}
          `, {
            cls: 'dash-panel',
            aside: html`<a href="#/milk" class="dash-aside-link">${t('Analyse lait')} →</a>`,
            foot: html`<span class="muted">${d.recent_avg != null ? t('Moyenne récente : {v} L par vache et par jour.', { v: fmt.num(d.recent_avg) }) : t('Saisissez le lait du jour pour suivre la moyenne par vache.')}</span>`,
          })}

          <div class="panel dash-panel">
            <div class="panel-head">
              <h2>${donutMode === 'species' ? t('Répartition par espèce') : t('Cycle du troupeau bovin')}</h2>
              ${hasMultiSpecies ? html`
                <div class="tabs dash-mini-tabs" role="tablist">
                  <button type="button" role="tab" data-dash-donut="phases" aria-selected="${donutMode === 'phases'}">${t('Cycle')}</button>
                  <button type="button" role="tab" data-dash-donut="species" aria-selected="${donutMode === 'species'}">${t('Espèces')}</button>
                </div>
              ` : html`<a href="#/herd" class="dash-aside-link">${t('Troupeau')} →</a>`}
            </div>
            <div class="panel-body dash-donut-body">
              ${donutMode === 'species'
                ? chartDonut({
                    segments: speciesSegs,
                    centerValue: fmt.int(totalAnimals),
                    centerLabel: t('Sujets'),
                    size: 174,
                    thickness: 22,
                    label: t('Répartition par espèce'),
                  })
                : chartDonut({
                    segments: phaseSegs,
                    centerValue: fmt.int(board.length),
                    centerLabel: t('Vaches'),
                    size: 174,
                    thickness: 22,
                    label: t('Cycle du troupeau bovin'),
                  })}
            </div>
            <div class="panel-foot">
              <span class="muted">${t('Cliquez sur un segment pour ouvrir la section')}</span>
              <a href="${donutMode === 'species' ? primarySpeciesRoute : '#/repro'}" class="dash-aside-link">${t('Ouvrir')} →</a>
            </div>
          </div>
        </div>

        <div class="dash-grid-split">
          ${panel(t('Flux financiers mensuels'), finMonths.length ? html`
            <div class="dash-chart-stats">
              <div class="dash-mini-stat">
                <span>${t('Recettes (DA)')}</span>
                <strong class="num" style="color:var(--green)">${compactNum(revVal)} <small>${t('DA')}</small></strong>
              </div>
              <div class="dash-mini-stat">
                <span>${t('Dépenses (DA)')}</span>
                <strong class="num" style="color:var(--red)">${compactNum(expVal)} <small>${t('DA')}</small></strong>
              </div>
              <div class="dash-mini-stat">
                <span>${t('Marge')}</span>
                <strong class="num" style="color:${profitVal < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.num(fk.margin_pct || 0, 1)}%</strong>
              </div>
            </div>
            <div class="legend-inline">
              <span><i style="background:${COLORS.cow}"></i>${t('Recettes (DA)')}</span>
              <span><i style="background:${COLORS.red}"></i>${t('Dépenses (DA)')}</span>
            </div>
            ${chartBars({
              mode: 'grouped',
              items: finMonths.map(m => ({ label: m.month.length >= 7 ? m.month.slice(2) : m.month, values: [m.revenue, m.expenses] })),
              seriesLabels: [t('Recettes (DA)'), t('Dépenses (DA)')],
              colors: [COLORS.cow, COLORS.red],
              left: 48,
              height: 196,
              w: 640,
              yFmt: v => compactNum(v),
              valueFmt: v => fmt.int(v) + ' ' + t('DA'),
              label: t('Recettes vs Dépenses'),
            })}
          ` : html`<div class="empty-state muted">
            <b>${t('Aucune donnée financière')}</b>
            <p style="margin:0 0 12px">${t('Ajoutez une dépense ou une recette pour afficher la courbe mensuelle.')}</p>
            <button type="button" class="btn small primary" data-go="#/costs">${t('Coûts et finances')} →</button>
          </div>`, {
            cls: 'dash-panel',
            aside: html`<a href="#/costs" class="dash-aside-link">${t('Finances')} →</a>`,
          })}

          ${panel(t('Vêlages attendus (6 mois)'), (d.upcoming_calvings && d.upcoming_calvings.length) ? html`
            <div class="legend-inline">
              <span><i style="background:${COLORS.cow}"></i>${t('Vaches')}</span>
              <span><i style="background:${COLORS.heifer}"></i>${t('Génisses')}</span>
            </div>
            ${chartBars({
              items: d.upcoming_calvings.map(m => ({ label: monthYearLabel(m), values: [m.cows, m.heifers] })),
              seriesLabels: [t('Vaches'), t('Génisses')],
              colors: [COLORS.cow, COLORS.heifer],
              height: 205,
              w: 600,
              label: t('Vêlages attendus'),
            })}
          ` : html`<div class="empty-state muted">
            <b>${t('Aucune naissance prévue.')}</b>
            <button type="button" class="btn small" data-go="#/repro">${t('Reproduction')} →</button>
          </div>`, {
            cls: 'dash-panel',
            aside: html`<span class="aside num">${t('{n} prévu(s)', { n: totalCalvingsUpcoming })}</span>`,
            foot: html`<span class="muted">${t('Prévisions basées sur les gestations confirmées')}</span><a href="#/repro" class="dash-aside-link">${t('Calendrier')} →</a>`,
          })}
        </div>

        <div class="dash-grid-split">
          <div class="panel dash-panel">
            <div class="panel-head">
              <h2>${t('Pouls opérationnel & risques')}</h2>
              <a href="#/alerts" class="dash-aside-link">${t('Centre alertes')} →</a>
            </div>
            <div class="panel-body">
              <div class="dash-pulse-grid">
                <button type="button" class="dash-pulse-tile ${withdrawals.length ? 'is-crit' : 'is-ok'}" data-go="#/health">
                  <span class="dash-pulse-lbl">${t('Retraits lait')}</span>
                  <strong class="num">${fmt.int(withdrawals.length)}</strong>
                  <small>${withdrawals.length ? t('À écarter') : t('Tout livrable')}</small>
                </button>
                <button type="button" class="dash-pulse-tile ${(overdueTasks || tasks.length) ? 'is-warn' : 'is-ok'}" data-go="#/tasks">
                  <span class="dash-pulse-lbl">${t('Tâches ouvertes')}</span>
                  <strong class="num">${fmt.int(tasks.length)}</strong>
                  <small>${overdueTasks ? t('{n} en retard', { n: overdueTasks }) : t('À jour')}</small>
                </button>
                <button type="button" class="dash-pulse-tile ${fk.low_stock_count ? 'is-crit' : 'is-ok'}" data-go="#/warehouse">
                  <span class="dash-pulse-lbl">${t('Stocks faibles')}</span>
                  <strong class="num">${fmt.int(fk.low_stock_count || 0)}</strong>
                  <small>${compactNum(fk.warehouse_value || 0)} ${t('DA')}</small>
                </button>
                <button type="button" class="dash-pulse-tile ${items.length ? 'is-warn' : 'is-ok'}" data-go="#/alerts">
                  <span class="dash-pulse-lbl">${t('Rappels repro')}</span>
                  <strong class="num">${fmt.int(items.length)}</strong>
                  <small>${d.heifer_dg && d.heifer_dg.length ? t('+{n} génisses DG', { n: d.heifer_dg.length }) : t('Cycle suivi')}</small>
                </button>
              </div>

              <div class="dash-sev-box">
                <div class="dash-sev-head">
                  <span>${t('Répartition des alertes actives')}</span>
                  <strong class="num">${fmt.int(sevTotal)}</strong>
                </div>
                <div class="dash-sev-bar" aria-label="${t('Gravité des alertes')}">
                  ${sevTotal > 0 ? html`
                    ${critW > 0 ? html`<i class="is-crit" style="width:${critW}%"></i>` : ''}
                    ${warnW > 0 ? html`<i class="is-warn" style="width:${warnW}%"></i>` : ''}
                    ${infoW > 0 ? html`<i class="is-info" style="width:${infoW}%"></i>` : ''}
                  ` : html`<i class="is-ok" style="width:100%"></i>`}
                </div>
                <div class="dash-sev-legend">
                  <span><i style="background:var(--red)"></i>${t('Critiques')} : <b class="num">${fmt.int(critCount)}</b></span>
                  <span><i style="background:var(--orange)"></i>${t('Attention')} : <b class="num">${fmt.int(warnCount)}</b></span>
                  <span><i style="background:var(--blue)"></i>${t('Info')} : <b class="num">${fmt.int(infoCount)}</b></span>
                </div>
              </div>
            </div>
          </div>

          <div class="panel dash-panel">
            <div class="panel-head">
              <h2>${t('Repères de reproduction')}</h2>
              <a href="#/repro" class="dash-aside-link">${t('Reproduction')} →</a>
            </div>
            <div class="panel-body">
              <div class="dash-bench-list">
                ${renderBenchRow(t('Vêlage à première chaleur'), k.avg_ivc1, 45)}
                ${renderBenchRow(t('Vêlage à première IA'), k.avg_vi1, 65)}
                ${renderBenchRow(t('Vêlage à IA fécondante'), k.avg_vif, 95)}
                ${renderBenchRow(t('Entre deux vêlages'), k.avg_ivv, 385)}
              </div>
            </div>
            <div class="panel-foot">
              <span class="muted">${t('Moyennes observées par rapport aux objectifs laitiers')}</span>
              ${k.avg_lact_months != null ? html`<span class="num muted">${t('Lact. moy.')} ${fmt.num(k.avg_lact_months, 1)} ${t('mois')}</span>` : ''}
            </div>
          </div>
        </div>

        ${(spCards.length > 1 || crops.length) ? section(t('Ateliers & surfaces'), html`
          <div class="dash-atelier-grid">
            ${spCards.map(s => {
              const occPct = Math.min(100, Math.round(s.occupancy_pct || 0));
              return html`<button type="button" class="dash-atelier-card" data-go="${s.code === 'cows' ? '#/herd' : ('#/species/' + s.code)}">
                <div class="dash-atelier-head">
                  <span class="sp-title-ic">${icon(s.icon || 'paw')}</span>
                  <b>${spLabel(s)}</b>
                  <span class="dash-atelier-num num">${fmt.int(s.headcount || 0)}</span>
                </div>
                <div class="dash-atelier-meta">
                  <span>${s.habitat_type === 'pond' ? t('Bassins') : t('Enclos')} : ${fmt.int(s.habitats_count || 0)}</span>
                  <span class="num">${occPct}% ${t('occ.')}</span>
                </div>
                <div class="dash-kpi-bar"><i style="width:${occPct}%;background:${s.habitat_type === 'pond' ? 'var(--blue)' : 'var(--green)'}"></i></div>
              </button>`;
            })}
            ${crops.map(cr => {
              const pList = plots.filter(p => p.crop_type_code === cr.code);
              const ha = sumNums(pList, p => p.area_ha || 0);
              const maxHa = Math.max(1, Number(fk.total_crop_ha || ha || 1));
              const share = Math.min(100, Math.round((ha / maxHa) * 100));
              return html`<button type="button" class="dash-atelier-card is-crop" data-go="#/crop/${cr.code}">
                <div class="dash-atelier-head">
                  <span class="sp-title-ic">${icon(cr.icon || 'sprout')}</span>
                  <b>${spLabel(cr)}</b>
                  <span class="dash-atelier-num num">${fmt.num(ha, 1)} <small>${t('ha')}</small></span>
                </div>
                <div class="dash-atelier-meta">
                  <span>${t('{n} parcelle(s)', { n: pList.length })}</span>
                  <span class="num">${fmt.int(cr.growth_days || 90)} ${t('j')}</span>
                </div>
                <div class="dash-kpi-bar"><i style="width:${pList.length ? Math.max(12, share) : 0}%;background:var(--green)"></i></div>
              </button>`;
            })}
          </div>
        `, html`<a href="#/warehouse" class="dash-aside-link">${t('Entrepôt')} →</a>`) : ''}
      `;
    },
    bind(root, d) {
      const applyBtn = $('[data-df-apply]', root);
      if (applyBtn) {
        applyBtn.onclick = () => {
          P.dashboard._scope = ($('#df-scope', root) || {}).value || 'all';
          P.dashboard._dateFrom = ($('#df-from', root) || {}).value || '';
          P.dashboard._dateTo = ($('#df-to', root) || {}).value || '';
          GT.refresh();
        };
      }
      const resetBtn = $('[data-df-reset]', root);
      if (resetBtn) {
        resetBtn.onclick = () => {
          P.dashboard._scope = 'all';
          P.dashboard._dateFrom = '';
          P.dashboard._dateTo = '';
          GT.refresh();
        };
      }
      $$('[data-dash-donut]', root).forEach(btnEl => {
        btnEl.addEventListener('click', () => {
          const mode = btnEl.getAttribute('data-dash-donut');
          if (mode && mode !== P.dashboard._donutMode) {
            P.dashboard._donutMode = mode;
            GT.refresh();
          }
        });
      });
      root.addEventListener('click', e => {
        const more = e.target.closest('[data-more]');
        if (!more) return;
        const kind = more.dataset.more;
        if (kind === 'dash-wd') {
          const withdrawals = d.withdrawals || [];
          GT.openListModal(t('Lait à écarter'),
            withdrawals.map(w => html`<div class="row-line go" data-go="#/animal/${w.animal_type}/${w.animal_id}">
              <div class="grow"><b>${w.animal_number}</b></div>
              <span class="pill red">${t("jusqu'au {d}", { d: fmt.date(w.withdrawal_until, { day: 'numeric', month: 'long' }) })}</span>
            </div>`.s).join(''), false);
        }
      });

      const intvSlot = $('#gt-intervention-slot', root);
      if (GT.runInterventions) {
        const critCount = (d.board || []).filter(b => b.alerts && b.alerts.length).length + (d.withdrawals || []).length + (d.tasks || []).filter(x => x.overdue).length;
        GT.runInterventions('dashboard_load', { critical_flags_count: critCount }, intvSlot);
      }
      const addonSlot = $('#gt-addons-dashboard-slot', root);
      if (addonSlot && GT.addons && GT.addons.mountDashboard) {
        GT.addons.mountDashboard(addonSlot, root);
      }
      GT.loadBadge();
    },
  };
})();
