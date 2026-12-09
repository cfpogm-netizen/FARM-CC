/* Sections/Animals/_shared/frontend/overview_view.js — Tableau de bord d'une espèce animale. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Shared = (Animals.Shared = Animals.Shared || {});

  Shared.renderOverviewTab = function renderOverviewTab(d, ctx) {
    const H = Shared.helpers;
    const { GT, I18N, BL, html, esc, t, fmt, icon, FMC } = H.getEnv();
    const { P } = FMC;
    const {
      SP_CHART_COLORS,
      ovCompactNum,
      ovSumNums,
      ovChartLine,
      ovChartBars,
      ovChartDonut,
      ovPanel,
      ovParseIsoMs,
      ovDateLabels,
      ovSeriesDelta,
      ovGroupDailyPoints,
    } = H;

    const { sp, spSet, isCows, isFish, habTitle, iaThreshold, s, animals, habitats, nutrition, health, production, linkedFeeds, tasks } = ctx;

    const todayIso = String((GT.meta && GT.meta.today) || new Date().toISOString().slice(0, 10)).slice(0, 10);
    const listRoute = isCows ? '#/herd' : `#/species/${sp.code}/list`;
    const healthRoute = isCows ? '#/health' : `#/species/${sp.code}/health`;
    const nutritionRoute = isCows ? '#/fodder' : `#/species/${sp.code}/nutrition`;
    const habitatsRoute = isCows ? '#/pens' : `#/species/${sp.code}/groups`;
    const tasksRoute = isCows ? '#/herd/tasks' : `#/species/${sp.code}/tasks`;
    const growthRoute = isCows ? '#/milk/growth' : `#/species/${sp.code}/growth`;

    const cowDash = d.cowDash || null;
    const cowMilkSeries = (cowDash && Array.isArray(cowDash.milk_series)) ? cowDash.milk_series : [];
    const cowBoard = (cowDash && Array.isArray(cowDash.board)) ? cowDash.board : [];
    const cowWithdrawals = (cowDash && Array.isArray(cowDash.withdrawals)) ? cowDash.withdrawals : [];
    const useCowMilkFallback = isCows && !production.length && cowMilkSeries.length > 0;
    const prodRoute = useCowMilkFallback ? '#/milk' : `#/species/${sp.code}/production`;

    const activeAnimals = animals.filter(a => (a.status || 'active') === 'active');
    const inactiveAnimals = animals.filter(a => (a.status || 'active') !== 'active');
    const totalHeadsAll = ovSumNums(animals, a => a.count != null ? a.count : 1);
    const activeHeads = s.total_count != null ? Number(s.total_count) : ovSumNums(activeAnimals, a => a.count != null ? a.count : 1);
    const activeSharePct = totalHeadsAll > 0 ? Math.min(100, Math.round((activeHeads / totalHeadsAll) * 100)) : (activeHeads > 0 ? 100 : 0);

    const openTasks = tasks.filter(tk => !tk.completed);
    const overdueTasks = openTasks.filter(tk => tk.due_date && String(tk.due_date).slice(0, 10) < todayIso);
    const activeWithdrawals = health.filter(hl => hl.withdrawal_until && String(hl.withdrawal_until).slice(0, 10) >= todayIso);
    const totalWithdrawalsCount = activeWithdrawals.length + (isCows ? cowWithdrawals.length : 0);
    const lowFeedsCount = linkedFeeds.filter(f => f.is_low).length;
    const cowRepeatCount = (isCows && cowDash && Array.isArray(cowDash.agenda))
      ? cowDash.agenda.filter(x => x.type === 'ia_repeat' || x.type === 'heifer_ia_repeat').length
      : 0;
    const iaRepeatCount = isCows
      ? cowRepeatCount
      : Number(s.ia_repeat_alerts_count != null ? s.ia_repeat_alerts_count : animals.filter(a => a.ia_alert_repeat).length);
    const vigilanceTotal = openTasks.length + totalWithdrawalsCount + lowFeedsCount + iaRepeatCount;
    const vigilanceCrit = overdueTasks.length + totalWithdrawalsCount + iaRepeatCount;
    const vigilanceRoute = iaRepeatCount > 0
      ? `#/alerts/${sp.code}`
      : (totalWithdrawalsCount > 0 ? healthRoute : (lowFeedsCount > 0 ? nutritionRoute : (openTasks.length ? tasksRoute : healthRoute)));

    const totalOccupied = ovSumNums(habitats, h => h.occupied || 0);
    const occPct = Math.min(100, Math.round(Number(s.occupancy_rate || 0)));
    const fishTemps = isFish ? habitats.map(h => h.water_temp_c).filter(v => v != null && Number.isFinite(Number(v))).map(Number) : [];
    const avgWaterTemp = fishTemps.length ? (ovSumNums(fishTemps, v => v) / fishTemps.length) : null;
    const totalPondVol = isFish ? ovSumNums(habitats, h => h.volume_m3 || 0) : 0;

    // 1. Production & Yield Curve
    const unitFreq = new Map();
    production.forEach(p => {
      const u = String(p.unit || '').trim();
      if (u) unitFreq.set(u, (unitFreq.get(u) || 0) + 1);
    });
    const dominantProdUnit = useCowMilkFallback
      ? 'L'
      : (Array.from(unitFreq.entries()).sort((a, b) => b[1] - a[1])[0]?.[0] || '');
    const prodPts = useCowMilkFallback
      ? cowMilkSeries
        .filter(m => m && m.day && m.liters != null && Number.isFinite(Number(m.liters)))
        .map(m => {
          const y = Number(m.liters);
          const x = ovParseIsoMs(m.day);
          return Number.isFinite(x) ? { x, y, iso: m.day, tip: `<b>${esc(fmt.num(y, 1))} ${esc(t('L'))}</b> · ${esc(fmt.date(m.day))}` } : null;
        })
        .filter(Boolean)
      : ovGroupDailyPoints(
        production,
        'log_date',
        p => (p.computed_value != null && p.computed_value !== '' ? Number(p.computed_value) : Number(p.quantity || 0)),
        {
          extraFn: p => Number(p.revenue_amount || 0),
          tipFn: (val, b) => {
            const uTxt = dominantProdUnit ? ` ${esc(dominantProdUnit)}` : '';
            const revTxt = b.extra > 0 ? ` · ${esc(fmt.int(b.extra))} ${esc(t('DA'))}` : '';
            return `<b>${esc(fmt.num(val, 1))}${uTxt}</b>${revTxt} · ${esc(fmt.date(b.iso))}`;
          },
        }
      );
    const prodTotalVal = ovSumNums(prodPts, p => p.y);
    const prodAvgVal = prodPts.length ? (prodTotalVal / prodPts.length) : 0;
    const prodPeakVal = prodPts.reduce((m, p) => Math.max(m, p.y), 0);
    const prodDelta = ovSeriesDelta(prodPts);

    // 2. Growth & Nutrition Curves
    const grSummary = d.growthSummary || {};
    const grStats = grSummary.summary || {};
    const grEntities = Array.isArray(grSummary.animals) ? grSummary.animals : [];
    const grWeights = Array.isArray(grSummary.weights) ? grSummary.weights : [];
    const weightedEntities = (grEntities.length ? grEntities : animals).filter(a => a && a.avg_weight_kg != null && Number.isFinite(Number(a.avg_weight_kg)));
    const avgWeightVal = weightedEntities.length
      ? (ovSumNums(weightedEntities, a => a.avg_weight_kg) / weightedEntities.length)
      : (grWeights.length ? (ovSumNums(grWeights, w => w.weight) / grWeights.length) : null);
    const gmqCandidates = [grStats.avg_gmq_0_30_g, grStats.avg_gmq_30_90_g].filter(v => v != null && Number.isFinite(Number(v))).map(Number);
    const avgGmqVal = gmqCandidates.length ? (ovSumNums(gmqCandidates, v => v) / gmqCandidates.length) : null;
    const weighedCountVal = grStats.weighed_count != null ? Number(grStats.weighed_count) : weightedEntities.length;
    const weightPts = ovGroupDailyPoints(
      grWeights,
      'day',
      w => Number(w.weight),
      {
        average: true,
        tipFn: (val, b) => `<b>${esc(fmt.num(val, 2))} ${esc(t('kg'))}</b> (${b.count}) · ${esc(fmt.date(b.iso))}`,
      }
    );
    const feedPts = ovGroupDailyPoints(
      nutrition,
      'log_date',
      n => Number(n.quantity_kg || 0),
      {
        extraFn: n => Number(n.cost || 0),
        tipFn: (val, b) => {
          const cTxt = b.extra > 0 ? ` · ${esc(fmt.int(b.extra))} ${esc(t('DA'))}` : '';
          return `<b>${esc(fmt.num(val, 1))} ${esc(t('kg'))}</b>${cTxt} · ${esc(fmt.date(b.iso))}`;
        },
      }
    );
    const totalFeedKg = ovSumNums(nutrition, n => n.quantity_kg || 0);
    const avgFeedDay = feedPts.length ? (totalFeedKg / feedPts.length) : 0;
    const defaultTrendMode = weightPts.length ? 'growth' : (feedPts.length ? 'nutrition' : 'growth');
    const trendMode = (P.species._ovTrendMode === 'growth' || P.species._ovTrendMode === 'nutrition')
      ? P.species._ovTrendMode
      : defaultTrendMode;

    // 3. Monthly Finance Bars
    const spFin = (d.speciesDash && d.speciesDash.finance) || null;
    let finMonths = (spFin && Array.isArray(spFin.months) && spFin.months.length) ? spFin.months : [];
    if (!finMonths.length && (production.length || nutrition.length || health.length)) {
      const mMap = new Map();
      const pushMonth = (dayStr, rev, exp) => {
        const ym = String(dayStr || '').slice(0, 7);
        if (!ym || ym.length < 7) return;
        const cur = mMap.get(ym) || { month: ym, revenue: 0, expenses: 0 };
        cur.revenue += Number(rev || 0);
        cur.expenses += Number(exp || 0);
        mMap.set(ym, cur);
      };
      production.forEach(p => pushMonth(p.log_date, p.revenue_amount || 0, 0));
      nutrition.forEach(n => pushMonth(n.log_date, 0, n.cost || 0));
      health.forEach(h => pushMonth(h.event_date, 0, h.cost || 0));
      finMonths = Array.from(mMap.values()).sort((a, b) => a.month.localeCompare(b.month)).slice(-12);
    }
    const finRev = (spFin && spFin.months && spFin.months.length) ? Number(spFin.revenue || 0) : Number(s.total_revenue || 0);
    const finExp = (spFin && spFin.months && spFin.months.length) ? Number(spFin.expenses || 0) : Number((s.feed_cost || 0) + (s.health_cost || 0));
    const finProfit = finRev - finExp;
    const finMarginPct = finRev > 0 ? Math.round((finProfit / finRev) * 1000) / 10 : 0;
    const costSharePct = (finRev + finExp) > 0 ? Math.min(100, Math.round((finExp / (finRev + finExp)) * 100)) : 0;

    // 4. Donut Segments
    const groupsList = (d.groups_summary && d.groups_summary.groups) || [];
    const ungroupedList = (d.groups_summary && d.groups_summary.ungrouped_animals) || [];
    const donutTabs = [];
    if (isCows && cowBoard.length) donutTabs.push(['cycle', t('Cycle')]);
    donutTabs.push(['status', t('Statuts')]);
    if (groupsList.length) donutTabs.push(['groups', t('Groupes')]);
    if (habitats.length) donutTabs.push(['habitats', habTitle]);
    const validDonutKeys = donutTabs.map(x => x[0]);
    const donutMode = validDonutKeys.includes(P.species._ovDonutMode) ? P.species._ovDonutMode : donutTabs[0][0];

    const statusDefs = [
      { key: 'active', label: t('Actif'), color: SP_CHART_COLORS.cow },
      { key: 'closed', label: t('Clôturé'), color: SP_CHART_COLORS.hay },
      { key: 'sold', label: t('Vendu'), color: SP_CHART_COLORS.blue },
      { key: 'sick', label: t('Malade'), color: SP_CHART_COLORS.orange },
      { key: 'deceased', label: t('Décédé'), color: SP_CHART_COLORS.red },
    ];
    const statusBuckets = {};
    animals.forEach(a => {
      let k = String(a.status || 'active').toLowerCase();
      if (k === 'dead') k = 'deceased';
      if (!['active', 'closed', 'sold', 'sick', 'deceased'].includes(k)) k = 'active';
      statusBuckets[k] = (statusBuckets[k] || 0) + Number(a.count != null ? a.count : 1);
    });
    const statusSegs = statusDefs
      .map(sd => ({ label: sd.label, value: statusBuckets[sd.key] || 0, color: sd.color, route: listRoute }))
      .filter((sg, idx) => idx === 0 || sg.value > 0);

    const cycleSegs = (isCows && cowBoard.length) ? [
      { label: t(GT.PHASE.pregnant), value: cowBoard.filter(b => b.phase === 'pregnant').length, color: SP_CHART_COLORS.cow, route: '#/repro' },
      { label: t(GT.PHASE.inseminated), value: cowBoard.filter(b => b.phase === 'inseminated').length, color: SP_CHART_COLORS.blue, route: '#/repro' },
      { label: t(GT.PHASE.heat), value: cowBoard.filter(b => b.phase === 'heat').length, color: SP_CHART_COLORS.orange, route: '#/repro' },
      { label: t(GT.PHASE.open), value: cowBoard.filter(b => b.phase === 'open').length, color: '#f2c316', route: '#/repro' },
      { label: t(GT.PHASE.dry), value: cowBoard.filter(b => b.phase === 'dry').length, color: SP_CHART_COLORS.hay, route: '#/repro' },
    ] : [];

    const palette = [SP_CHART_COLORS.cow, SP_CHART_COLORS.blue, SP_CHART_COLORS.orange, SP_CHART_COLORS.purple, SP_CHART_COLORS.hay, SP_CHART_COLORS.red];
    const groupsRoute = `#/species/${sp.code}/groups`;
    const groupSegs = groupsList.slice(0, 6).map((g, idx) => ({
      label: g.name,
      value: Number(g.headcount || 0),
      color: palette[idx % palette.length],
      route: groupsRoute,
    }));
    const ungroupedHeads = ovSumNums(ungroupedList, u => u.count != null ? u.count : 1);
    if (ungroupedHeads > 0) {
      groupSegs.push({ label: t('Non classés'), value: ungroupedHeads, color: '#8f9b93', route: groupsRoute });
    }
    const habSegs = habitats.slice(0, 6).map((h, idx) => ({
      label: h.name ? `${h.code} · ${h.name}` : h.code,
      value: Number(h.occupied || 0),
      color: palette[idx % palette.length],
      route: habitatsRoute,
    }));

    const activeDonut = donutMode === 'cycle'
      ? { title: t('Cycle du troupeau bovin'), segs: cycleSegs, centerVal: fmt.int(cowBoard.length), centerLbl: t('Vaches'), route: '#/repro' }
      : donutMode === 'groups'
        ? { title: t('Répartition par groupes'), segs: groupSegs, centerVal: fmt.int(groupsList.length), centerLbl: t('Groupes'), route: groupsRoute }
        : donutMode === 'habitats'
          ? { title: t('Occupation par habitat'), segs: habSegs, centerVal: fmt.int(totalOccupied), centerLbl: t('Placés'), route: habitatsRoute }
          : { title: t('Répartition par statut'), segs: statusSegs, centerVal: fmt.int(totalHeadsAll), centerLbl: sp.unit_label || t('Sujets'), route: listRoute };

    // 5. Pulse & Health Breakdown Bar
    const pulseOk = Math.max(0, activeAnimals.length - (statusBuckets.sick || 0));
    const pulseWarn = lowFeedsCount + Math.max(0, openTasks.length - overdueTasks.length);
    const pulseCrit = vigilanceCrit + (statusBuckets.sick || 0);
    const pulseTotal = pulseOk + pulseWarn + pulseCrit;
    const pulseCritW = pulseTotal > 0 ? Math.round((pulseCrit / pulseTotal) * 100) : 0;
    const pulseWarnW = pulseTotal > 0 ? Math.round((pulseWarn / pulseTotal) * 100) : 0;
    const pulseOkW = pulseTotal > 0 ? Math.max(0, 100 - pulseCritW - pulseWarnW) : 100;

    // 6. Optional Modules & Custom Sections Summary Links
    const modsCfg = (spSet && spSet.modules) || (sp && sp.modules) || {};
    const optionalLinks = [];
    if (modsCfg.groups || modsCfg.resting_place || (!isCows && modsCfg.habitats)) {
      optionalLinks.push({
        key: 'groups',
        route: `#/species/${sp.code}/groups`,
        icon: 'pens',
        label: t('Groupes & lieux de repos'),
        num: fmt.int(groupsList.length),
        meta: `${t('{n} groupe(s) configuré(s)', { n: groupsList.length })} · ${t('{n} placé(s)', { n: totalOccupied })}`,
        pct: (groupsList.length || totalOccupied) ? Math.min(100, Math.max(occPct, groupsList.length ? 100 : 0)) : 20,
      });
    }
    if (modsCfg.genealogy) {
      const withParents = animals.filter(a => a.dam_id || a.sire_id || a.dam_ref || a.sire_ref || a.dam_animals_id || a.sire_animals_id).length;
      optionalLinks.push({
        key: 'genealogy',
        route: isCows ? '#/herd/genealogy' : `#/species/${sp.code}/genealogy`,
        icon: 'tag',
        label: t('Généalogie'),
        num: fmt.int(withParents),
        meta: t('{n} filiation(s)', { n: withParents }),
        pct: animals.length ? Math.round((withParents / animals.length) * 100) : 0,
      });
    }
    if (modsCfg.growth) {
      optionalLinks.push({
        key: 'growth',
        route: growthRoute,
        icon: 'scale',
        label: t('Croissance & GMQ'),
        num: avgGmqVal != null ? fmt.num(avgGmqVal, 0) : fmt.int(grWeights.length),
        meta: avgGmqVal != null ? t('GMQ moy. (g/j)') : t('{n} pesée(s)', { n: grWeights.length }),
        pct: grWeights.length ? 100 : 20,
      });
    }
    if (modsCfg.sheep_program) {
      optionalLinks.push({
        key: 'sheep_program',
        route: '#/sheep_program',
        icon: 'calendar',
        label: t('Programme agnelage'),
        num: '→',
        meta: t('Luttes & mises bas'),
        pct: 75,
      });
    }
    if (modsCfg.rations) {
      optionalLinks.push({
        key: 'rations',
        route: isCows ? '#/ration' : `#/species/${sp.code}/settings`,
        icon: 'ration',
        label: t('Rations'),
        num: fmt.int(linkedFeeds.length),
        meta: t('{n} aliment(s) lié(s)', { n: linkedFeeds.length }),
        pct: linkedFeeds.length ? 85 : 15,
      });
    }
    const customSecs = ((spSet.menu_config && spSet.menu_config.custom_sections) || []);
    customSecs.forEach(sec => {
      const secLbl = I18N.lang === 'ar' ? (sec.label_ar || sec.label_fr) : (sec.label_fr || sec.label_ar);
      optionalLinks.push({
        key: `custom:${sec.key}`,
        route: `#/species/${sp.code}/custom/${sec.key}`,
        icon: sec.icon || 'tag',
        label: secLbl || sec.key,
        num: '→',
        meta: sec.unit ? `${t('Section de suivi')} (${sec.unit})` : t('Section de suivi'),
        pct: 60,
      });
    });

    const heroProdBig = useCowMilkFallback
      ? html`${cowDash.recent_avg != null ? fmt.num(cowDash.recent_avg, 1) : ovCompactNum(prodTotalVal)}<small>${cowDash.recent_avg != null ? t('L/j') : t('L')}</small>`
      : (Number(s.total_revenue || 0) > 0 || !prodTotalVal
        ? html`${ovCompactNum(s.total_revenue || 0)}<small>${t('DA')}</small>`
        : html`${ovCompactNum(prodTotalVal)}${dominantProdUnit ? html`<small>${esc(dominantProdUnit)}</small>` : ''}`);

    return html`
      <div class="kpi-strip dash-kpi-hero" role="region" aria-label="${t('Indicateurs clés')}">
        <button type="button" class="dash-kpi-card" data-go="${listRoute}">
          <div class="dash-kpi-top">
            <span class="dash-kpi-lbl">${t('Effectif actif')}</span>
            <span class="dash-kpi-ic">${icon(sp.icon || 'paw')}</span>
          </div>
          <div class="dash-kpi-val num">${fmt.int(activeHeads)}${sp.unit_label ? html`<small>${esc(sp.unit_label)}</small>` : ''}</div>
          <div class="dash-kpi-sub">
            <span>${t('{n} lot(s)', { n: s.batches_count || 0 })} · ${inactiveAnimals.length ? t('{n} inactif(s)', { n: inactiveAnimals.length }) : `${occPct}% ${t('occ.')}`}</span>
          </div>
          <div class="dash-kpi-bar"><i style="width:${activeSharePct}%;background:var(--green)"></i></div>
        </button>

        <button type="button" class="dash-kpi-card" data-go="${prodRoute}">
          <div class="dash-kpi-top">
            <span class="dash-kpi-lbl">${useCowMilkFallback ? t('Lait moyen / vache') : t('Production & revenus')}</span>
            <span class="dash-kpi-ic is-blue">${icon(useCowMilkFallback ? 'milk' : 'finance')}</span>
          </div>
          <div class="dash-kpi-val num">${heroProdBig}</div>
          <div class="dash-kpi-sub">
            <span>${t('Volume')}: <b>${ovCompactNum(prodTotalVal)}${dominantProdUnit ? ` ${esc(dominantProdUnit)}` : ''}</b></span>
            ${prodDelta != null ? html`<span class="dash-delta ${prodDelta >= 0 ? 'is-up' : 'is-down'}">${prodDelta >= 0 ? '+' : ''}${prodDelta}%</span>` : ''}
          </div>
          <div class="dash-kpi-bar"><i style="width:${prodPeakVal > 0 ? Math.min(100, Math.round((prodAvgVal / prodPeakVal) * 100)) : 0}%;background:var(--blue)"></i></div>
        </button>

        <button type="button" class="dash-kpi-card" data-go="${nutritionRoute}">
          <div class="dash-kpi-top">
            <span class="dash-kpi-lbl">${t('Alimentation & soins')}</span>
            <span class="dash-kpi-ic">${icon('ration')}</span>
          </div>
          <div class="dash-kpi-val num">${ovCompactNum((s.feed_cost || 0) + (s.health_cost || 0))}<small>${t('DA')}</small></div>
          <div class="dash-kpi-sub">
            <span>${t('Conso.')}: <b>${ovCompactNum(totalFeedKg)} ${t('kg')}</b> · ${t('{n} alim.', { n: s.linked_feeds_count || 0 })}</span>
          </div>
          <div class="dash-kpi-bar"><i style="width:${lowFeedsCount ? 38 : (nutrition.length ? 82 : 20)}%;background:${lowFeedsCount ? 'var(--orange)' : 'var(--conifer-3)'}"></i></div>
        </button>

        <button type="button" class="dash-kpi-card" data-go="${vigilanceRoute}">
          <div class="dash-kpi-top">
            <span class="dash-kpi-lbl">${t('Vigilance & tâches')}</span>
            <span class="dash-kpi-ic ${vigilanceCrit ? 'is-red' : (vigilanceTotal ? 'is-warn' : 'is-green')}">${icon('warn')}</span>
          </div>
          <div class="dash-kpi-val num" style="color:${vigilanceCrit ? 'var(--red)' : (vigilanceTotal ? 'var(--orange)' : 'var(--green)')}">${fmt.int(vigilanceTotal)}</div>
          <div class="dash-kpi-sub">
            <span>${vigilanceTotal ? t('{a} tâche(s) · {b} alerte(s)', { a: openTasks.length, b: totalWithdrawalsCount + lowFeedsCount + iaRepeatCount }) : t('Tout est à jour')}</span>
          </div>
          <div class="dash-kpi-bar"><i style="width:${vigilanceTotal ? Math.min(100, vigilanceTotal * 16) : 100}%;background:${vigilanceCrit ? 'var(--red)' : (vigilanceTotal ? 'var(--orange)' : 'var(--green)')}"></i></div>
        </button>

        <button type="button" class="dash-kpi-card" data-go="${habitatsRoute}">
          <div class="dash-kpi-top">
            <span class="dash-kpi-lbl">${habTitle}</span>
            <span class="dash-kpi-ic">${icon(isFish ? 'pond' : 'pens')}</span>
          </div>
          <div class="dash-kpi-val num">${fmt.int(s.habitats_count || 0)}${s.total_capacity ? html`<small>/ ${fmt.int(s.total_capacity)}</small>` : ''}</div>
          <div class="dash-kpi-sub">
            <span>${t('Occupation')}: <b>${occPct}%</b></span>
            <span>${isFish && avgWaterTemp != null ? `${fmt.num(avgWaterTemp, 1)} °C` : `${fmt.int(totalOccupied)} ${t('placés')}`}</span>
          </div>
          <div class="dash-kpi-bar"><i style="width:${occPct}%;background:${occPct >= 95 ? 'var(--red)' : (occPct >= 80 ? 'var(--orange)' : 'var(--green)')}"></i></div>
        </button>
      </div>

      <div id="gt-addons-species-overview-slot"></div>
      ${BL.renderCharacteristicsBanner ? BL.renderCharacteristicsBanner(d.characteristics_summary, sp, spSet) : ''}

      <div class="dash-grid-main">
        ${ovPanel(useCowMilkFallback ? t('Courbe de production laitière') : t('Courbe de production & rendement'), html`
          <div class="dash-chart-stats">
            <div class="dash-mini-stat">
              <span>${t('Volume cumulé')}</span>
              <strong class="num">${ovCompactNum(prodTotalVal)}${dominantProdUnit ? html` <small>${esc(dominantProdUnit)}</small>` : ''}</strong>
            </div>
            <div class="dash-mini-stat">
              <span>${t('Moyenne / jour')}</span>
              <strong class="num">${fmt.num(prodAvgVal, 1)}${dominantProdUnit ? html` <small>${esc(dominantProdUnit)}</small>` : ''}</strong>
            </div>
            <div class="dash-mini-stat">
              <span>${t('Pic journalier')}</span>
              <strong class="num">${fmt.num(prodPeakVal, 1)}${dominantProdUnit ? html` <small>${esc(dominantProdUnit)}</small>` : ''}</strong>
            </div>
          </div>
          ${ovChartLine({
            points: prodPts,
            smooth: true,
            area: true,
            markers: prodPts.length <= 12,
            color: SP_CHART_COLORS.blue,
            height: 225,
            xLabels: ovDateLabels(prodPts, 5),
            yFmt: v => fmt.num(v, v >= 10 ? 0 : 1),
            avg: prodAvgVal > 0 ? { value: prodAvgVal, label: `${t('Moy.')} ${fmt.num(prodAvgVal, 1)}${dominantProdUnit ? ' ' + dominantProdUnit : ''}` } : null,
            label: t('Courbe de production & rendement'),
            emptyHtml: `<p class="muted" style="margin:0 0 10px">${esc(t('Aucun relevé de production pour afficher la courbe.'))}</p><button type="button" class="btn small primary" data-go="${prodRoute}">${esc(t('Revenus & conso.'))} →</button>`,
          })}
        `, {
          cls: 'dash-panel',
          aside: html`<a href="${prodRoute}" class="dash-aside-link">${t('Revenus & conso.')} →</a>`,
          foot: html`<span class="muted">${prodPts.length ? t('{n} jour(s) mesuré(s) · Recettes : {r} DA', { n: prodPts.length, r: fmt.int(s.total_revenue || 0) }) : t('Enregistrez la production pour suivre l’évolution dans le temps.')}</span>`,
        })}

        <div class="panel dash-panel">
          <div class="panel-head">
            <h2>${activeDonut.title}</h2>
            ${donutTabs.length > 1 ? html`
              <div class="tabs dash-mini-tabs" role="tablist">
                ${donutTabs.map(([dk, dlbl]) => html`<button type="button" role="tab" data-sp-ov-donut="${dk}" aria-selected="${donutMode === dk ? 'true' : 'false'}">${dlbl}</button>`)}
              </div>
            ` : html`<a href="${listRoute}" class="dash-aside-link">${t('Liste')} →</a>`}
          </div>
          <div class="panel-body dash-donut-body">
            ${ovChartDonut({
              segments: activeDonut.segs,
              centerValue: activeDonut.centerVal,
              centerLabel: activeDonut.centerLbl,
              size: 174,
              thickness: 22,
              label: activeDonut.title,
            })}
          </div>
          <div class="panel-foot">
            <span class="muted">${t('Cliquez sur un segment pour ouvrir la section')}</span>
            <a href="${activeDonut.route}" class="dash-aside-link">${t('Ouvrir')} →</a>
          </div>
        </div>
      </div>

      <div class="dash-grid-split">
        <div class="panel dash-panel">
          <div class="panel-head">
            <h2>${trendMode === 'growth' ? t('Courbe de croissance (poids)') : t('Consommation alimentaire')}</h2>
            <div class="tabs dash-mini-tabs" role="tablist">
              <button type="button" role="tab" data-sp-ov-trend="growth" aria-selected="${trendMode === 'growth' ? 'true' : 'false'}">${t('Croissance')}</button>
              <button type="button" role="tab" data-sp-ov-trend="nutrition" aria-selected="${trendMode === 'nutrition' ? 'true' : 'false'}">${t('Alimentation')}</button>
            </div>
          </div>
          <div class="panel-body">
            ${trendMode === 'growth' ? html`
              <div class="dash-chart-stats">
                <div class="dash-mini-stat">
                  <span>${t('Poids moyen')}</span>
                  <strong class="num">${avgWeightVal != null ? fmt.num(avgWeightVal, 1) : '—'} <small>${t('kg')}</small></strong>
                </div>
                <div class="dash-mini-stat">
                  <span>${t('GMQ moyen')}</span>
                  <strong class="num">${avgGmqVal != null ? fmt.num(avgGmqVal, 0) : '—'} <small>${t('g/j')}</small></strong>
                </div>
                <div class="dash-mini-stat">
                  <span>${t('Sujets pesés')}</span>
                  <strong class="num">${fmt.int(weighedCountVal)}</strong>
                </div>
              </div>
              ${ovChartLine({
                points: weightPts,
                smooth: true,
                area: true,
                markers: weightPts.length <= 12,
                color: SP_CHART_COLORS.cow,
                height: 200,
                xLabels: ovDateLabels(weightPts, 5),
                yFmt: v => fmt.num(v, 1),
                avg: avgWeightVal != null ? { value: Number(avgWeightVal), label: `${t('Moy.')} ${fmt.num(avgWeightVal, 1)} ${t('kg')}` } : null,
                label: t('Courbe de croissance (poids)'),
                emptyHtml: `<p class="muted" style="margin:0 0 10px">${esc(t('Aucune pesée enregistrée pour tracer la courbe de croissance.'))}</p><button type="button" class="btn small primary" data-go="${modsCfg.growth ? growthRoute : listRoute}">${esc(t(modsCfg.growth ? 'Croissance & GMQ' : 'Liste'))} →</button>`,
              })}
            ` : html`
              <div class="dash-chart-stats">
                <div class="dash-mini-stat">
                  <span>${t('Volume distribué')}</span>
                  <strong class="num">${ovCompactNum(totalFeedKg)} <small>${t('kg')}</small></strong>
                </div>
                <div class="dash-mini-stat">
                  <span>${t('Moyenne / jour')}</span>
                  <strong class="num">${fmt.num(avgFeedDay, 1)} <small>${t('kg')}</small></strong>
                </div>
                <div class="dash-mini-stat">
                  <span>${t('Coût alim. (DA)')}</span>
                  <strong class="num">${ovCompactNum(s.feed_cost || 0)} <small>${t('DA')}</small></strong>
                </div>
              </div>
              ${ovChartLine({
                points: feedPts,
                smooth: true,
                area: true,
                markers: feedPts.length <= 12,
                color: SP_CHART_COLORS.hay,
                height: 200,
                xLabels: ovDateLabels(feedPts, 5),
                yFmt: v => fmt.num(v, 1),
                avg: avgFeedDay > 0 ? { value: avgFeedDay, label: `${t('Moy.')} ${fmt.num(avgFeedDay, 1)} ${t('kg')}` } : null,
                label: t('Consommation alimentaire'),
                emptyHtml: `<p class="muted" style="margin:0 0 10px">${esc(t('Aucune distribution enregistrée pour afficher la courbe.'))}</p><button type="button" class="btn small primary" data-go="${nutritionRoute}">${esc(t('Alimentation'))} →</button>`,
              })}
            `}
          </div>
          <div class="panel-foot">
            <span class="muted">${trendMode === 'growth' ? t('{n} pesée(s) enregistrée(s)', { n: grWeights.length }) : t('{n} distribution(s) · {k} aliment(s) lié(s)', { n: nutrition.length, k: linkedFeeds.length })}</span>
            <a href="${trendMode === 'growth' ? (modsCfg.growth ? growthRoute : listRoute) : nutritionRoute}" class="dash-aside-link">${trendMode === 'growth' ? t('Voir détail') : t('Alimentation')} →</a>
          </div>
        </div>

        ${ovPanel(t('Flux financiers mensuels'), finMonths.length ? html`
          <div class="dash-chart-stats">
            <div class="dash-mini-stat">
              <span>${t('Recettes (DA)')}</span>
              <strong class="num" style="color:var(--green)">${ovCompactNum(finRev)} <small>${t('DA')}</small></strong>
            </div>
            <div class="dash-mini-stat">
              <span>${t('Dépenses (DA)')}</span>
              <strong class="num" style="color:var(--red)">${ovCompactNum(finExp)} <small>${t('DA')}</small></strong>
            </div>
            <div class="dash-mini-stat">
              <span>${t('Solde')}</span>
              <strong class="num" style="color:${finProfit < 0 ? 'var(--red)' : 'var(--green)'}">${finProfit > 0 ? '+' : ''}${ovCompactNum(finProfit)} <small>${t('DA')}</small></strong>
            </div>
          </div>
          <div class="legend-inline">
            <span><i style="background:${SP_CHART_COLORS.cow}"></i>${t('Recettes (DA)')}</span>
            <span><i style="background:${SP_CHART_COLORS.red}"></i>${t('Dépenses (DA)')}</span>
          </div>
          ${ovChartBars({
            mode: 'grouped',
            items: finMonths.map(m => ({ label: m.month.length >= 7 ? m.month.slice(2) : m.month, values: [m.revenue, m.expenses] })),
            seriesLabels: [t('Recettes (DA)'), t('Dépenses (DA)')],
            colors: [SP_CHART_COLORS.cow, SP_CHART_COLORS.red],
            left: 48,
            height: 196,
            w: 640,
            yFmt: v => ovCompactNum(v),
            valueFmt: v => fmt.int(v) + ' ' + t('DA'),
            label: t('Recettes vs Dépenses'),
          })}
        ` : html`<div class="empty-state muted">
          <b>${t('Aucune donnée financière')}</b>
          <p style="margin:0 0 12px">${t('Enregistrez une production, une ration ou un soin pour afficher l’évolution mensuelle.')}</p>
          <button type="button" class="btn small primary" data-go="${prodRoute}">${t('Revenus & conso.')} →</button>
        </div>`, {
          cls: 'dash-panel',
          aside: html`<a href="${isCows ? '#/costs/cows' : prodRoute}" class="dash-aside-link">${t('Finances')} →</a>`,
          foot: html`<span class="muted">${t('Marge')} : ${fmt.num(finMarginPct, 1)}% (${costSharePct}% ${t('part des charges')})</span>`,
        })}
      </div>

      <div class="dash-grid-split">
        <div class="panel dash-panel">
          <div class="panel-head">
            <h2>${t('Pouls opérationnel & santé')}</h2>
            <a href="${healthRoute}" class="dash-aside-link">${t('Santé')} →</a>
          </div>
          <div class="panel-body">
            <div class="dash-pulse-grid">
              <button type="button" class="dash-pulse-tile ${overdueTasks.length ? 'is-crit' : (openTasks.length ? 'is-warn' : 'is-ok')}" data-go="${tasksRoute}">
                <span class="dash-pulse-lbl">${t('Tâches ouvertes')}</span>
                <strong class="num">${fmt.int(openTasks.length)}</strong>
                <small>${overdueTasks.length ? t('{n} en retard', { n: overdueTasks.length }) : t('À jour')}</small>
              </button>
              <button type="button" class="dash-pulse-tile ${totalWithdrawalsCount ? 'is-crit' : 'is-ok'}" data-go="${healthRoute}">
                <span class="dash-pulse-lbl">${t('Délais d’attente')}</span>
                <strong class="num">${fmt.int(totalWithdrawalsCount)}</strong>
                <small>${t('{n} intervention(s)', { n: health.length })}</small>
              </button>
              <button type="button" class="dash-pulse-tile ${lowFeedsCount ? 'is-warn' : 'is-ok'}" data-go="${nutritionRoute}">
                <span class="dash-pulse-lbl">${t('Aliments liés')}</span>
                <strong class="num">${fmt.int(linkedFeeds.length)}</strong>
                <small>${lowFeedsCount ? t('{n} faible(s)', { n: lowFeedsCount }) : t('Stocks conformes')}</small>
              </button>
              <button type="button" class="dash-pulse-tile ${iaRepeatCount ? 'is-crit' : 'is-ok'}" data-go="${listRoute}">
                <span class="dash-pulse-lbl">${t('Sujets / lots actifs')}</span>
                <strong class="num">${fmt.int(activeAnimals.length)}</strong>
                <small>${iaRepeatCount ? (iaThreshold === 4 ? t('{n} alerte(s) 4+ IA', { n: iaRepeatCount }) : t('{n} alerte(s) {k}+ IA', { n: iaRepeatCount, k: iaThreshold })) : (inactiveAnimals.length ? t('{n} clôturé(s) / autre(s)', { n: inactiveAnimals.length }) : t('Tout actif'))}</small>
              </button>
            </div>

            <div class="dash-sev-box">
              <div class="dash-sev-head">
                <span>${t('Synthèse de vigilance')}</span>
                <strong class="num">${fmt.int(vigilanceTotal)}</strong>
              </div>
              <div class="dash-sev-bar" aria-label="${t('Synthèse de vigilance')}">
                ${pulseCritW > 0 ? html`<i class="is-crit" style="width:${pulseCritW}%"></i>` : ''}
                ${pulseWarnW > 0 ? html`<i class="is-warn" style="width:${pulseWarnW}%"></i>` : ''}
                ${pulseOkW > 0 ? html`<i class="is-ok" style="width:${pulseOkW}%"></i>` : ''}
              </div>
              <div class="dash-sev-legend">
                <span><i style="background:var(--red)"></i>${t('Critiques')} : <b class="num">${fmt.int(pulseCrit)}</b></span>
                <span><i style="background:var(--orange)"></i>${t('Attention')} : <b class="num">${fmt.int(pulseWarn)}</b></span>
                <span><i style="background:var(--green)"></i>${t('Conformes')} : <b class="num">${fmt.int(pulseOk)}</b></span>
              </div>
            </div>
          </div>
          <div class="panel-foot">
            <span class="muted">${t('Consultez les onglets dédiés pour le détail des relevés')}</span>
            <a href="${listRoute}" class="dash-aside-link">${t('Liste')} →</a>
          </div>
        </div>

        <div class="panel dash-panel">
          <div class="panel-head">
            <h2>${habitats.length ? habTitle : t('Modules & sections de suivi')}</h2>
            <a href="${habitats.length ? habitatsRoute : `#/species/${sp.code}/settings`}" class="dash-aside-link">${habitats.length ? t('Voir tout') : t('Paramètres')} →</a>
          </div>
          <div class="panel-body">
            ${habitats.length ? html`
              <div class="dash-chart-stats">
                <div class="dash-mini-stat">
                  <span>${t('Capacité totale')}</span>
                  <strong class="num">${fmt.int(s.total_capacity || 0)}</strong>
                </div>
                <div class="dash-mini-stat">
                  <span>${t('Occupés')}</span>
                  <strong class="num">${fmt.int(totalOccupied)}</strong>
                </div>
                <div class="dash-mini-stat">
                  <span>${isFish && totalPondVol > 0 ? t('Volume total') : t('Occupation')}</span>
                  <strong class="num">${isFish && totalPondVol > 0 ? fmt.num(totalPondVol, 1) : occPct}<small>${isFish && totalPondVol > 0 ? ' m³' : '%'}</small></strong>
                </div>
              </div>
              <div class="dash-bench-list" style="margin-bottom:${optionalLinks.length ? '16px' : '0'}">
                ${habitats.slice(0, 4).map(h => {
                  const cap = Number(h.capacity || 0);
                  const occ = Number(h.occupied || 0);
                  const pct = cap > 0 ? Math.min(100, Math.round((occ / cap) * 100)) : (occ > 0 ? 100 : 0);
                  const cls = pct >= 95 ? 'is-bad' : (pct >= 80 ? 'is-warn' : 'is-ok');
                  return html`<div class="dash-bench-item ${cls}">
                    <div class="dash-bench-top">
                      <span class="dash-bench-lbl">${h.code}${h.name ? ` — ${h.name}` : ''}</span>
                      <span class="dash-bench-val num">${fmt.int(occ)}${cap ? html` <small>/ ${fmt.int(cap)}</small>` : ''}</span>
                    </div>
                    <div class="dash-bench-track">
                      <div class="dash-bench-fill" style="width:${pct}%"></div>
                    </div>
                  </div>`;
                })}
              </div>
            ` : ''}

            ${optionalLinks.length ? html`
              <div class="dash-atelier-grid">
                ${optionalLinks.map(m => html`<button type="button" class="dash-atelier-card" data-go="${m.route}">
                  <div class="dash-atelier-head">
                    <span class="sp-title-ic">${icon(m.icon)}</span>
                    <b>${m.label}</b>
                    <span class="dash-atelier-num num">${m.num}</span>
                  </div>
                  <div class="dash-atelier-meta">
                    <span>${m.meta}</span>
                  </div>
                  <div class="dash-kpi-bar"><i style="width:${Math.max(12, Math.min(100, m.pct || 0))}%;background:var(--conifer-3)"></i></div>
                </button>`)}
              </div>
            ` : (!habitats.length ? html`
              <div class="dash-atelier-grid">
                <button type="button" class="dash-atelier-card" data-go="${listRoute}">
                  <div class="dash-atelier-head"><span class="sp-title-ic">${icon('tag')}</span><b>${t('Liste')}</b><span class="dash-atelier-num num">${fmt.int(activeAnimals.length)}</span></div>
                  <div class="dash-atelier-meta"><span>${t('Gérer les sujets et lots')}</span></div>
                  <div class="dash-kpi-bar"><i style="width:100%;background:var(--green)"></i></div>
                </button>
                <button type="button" class="dash-atelier-card" data-go="${nutritionRoute}">
                  <div class="dash-atelier-head"><span class="sp-title-ic">${icon('ration')}</span><b>${t('Alimentation')}</b><span class="dash-atelier-num num">${fmt.int(linkedFeeds.length)}</span></div>
                  <div class="dash-atelier-meta"><span>${t('Stocks et distributions')}</span></div>
                  <div class="dash-kpi-bar"><i style="width:80%;background:var(--conifer-3)"></i></div>
                </button>
                <button type="button" class="dash-atelier-card" data-go="${healthRoute}">
                  <div class="dash-atelier-head"><span class="sp-title-ic">${icon('health')}</span><b>${t('Santé')}</b><span class="dash-atelier-num num">${fmt.int(health.length)}</span></div>
                  <div class="dash-atelier-meta"><span>${t('Suivi sanitaire & soins')}</span></div>
                  <div class="dash-kpi-bar"><i style="width:70%;background:var(--blue)"></i></div>
                </button>
                <button type="button" class="dash-atelier-card" data-go="${prodRoute}">
                  <div class="dash-atelier-head"><span class="sp-title-ic">${icon('finance')}</span><b>${t('Revenus & conso.')}</b><span class="dash-atelier-num num">${fmt.int(production.length)}</span></div>
                  <div class="dash-atelier-meta"><span>${t('Productions et ventes')}</span></div>
                  <div class="dash-kpi-bar"><i style="width:70%;background:var(--hay)"></i></div>
                </button>
              </div>
            ` : '')}
          </div>
          <div class="panel-foot">
            <span class="muted">${habitats.length > 4 ? t('+{n} autre(s) habitat(s) dans la vue dédiée', { n: habitats.length - 4 }) : t('Accès rapide aux vues détaillées de l’espèce')}</span>
            <a href="${habitats.length ? habitatsRoute : listRoute}" class="dash-aside-link">${t('Ouvrir')} →</a>
          </div>
        </div>
      </div>
    `;
  };
})();
