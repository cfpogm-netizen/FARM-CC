/* Page Fourrages (planification alimentaire) — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, P, call, num, sub, head, btn, section, panel, moreBtn, fdState, fdDir, fdNum, fdFeedName, fdUnit, fdCatLabel, fdAlertBadge, fdStatusBadge, fdActBadge, fodderReportSections } = PageCommon;

  /* ===================== Estimateur des besoins du troupeau =================
   * Portage de l'outil « تقدير احتياجات القطيع من الأعلاف ».
   * Lié à la base (lecture seule) : effectifs réels cows/heifers/calves
   * (dernier vêlage, tarissement, IA → vêlage prévu, race, dernier lait),
   * catalogue fodder_feeds + surcouche warehouse_items (prix, unité,
   * kg/unité, stock), rations fodder_rations (9 phases → 10 stades) et
   * paramètres fodder_settings. Repli sur fodder_cow_groups/fodder_calves.
   * Local/interactif : date de début, durée, % de veaux conservés, éditions
   * du troupeau, grille des rations, prix et poids d'unité. Ces surcharges
   * sont conservées dans localStorage (`gt.fodderEstimate.v1`) et ne sont
   * jamais écrites dans warehouse_items/warehouse_movements.
   */
  const EST_KEY = 'gt.fodderEstimate.v1';
  const EST_DAY = 86400000;
  const EST_STAGES = [
    ['c1', 'Vache : pic de lactation (1–140 j)', 0, 140, 'L'],
    ['c2', 'Vache : lactation décroissante (141–305 j)', 141, 305, 'L'],
    ['c0', 'Vache tarie', 0, 0, 'T'],
    ['y1', 'Veau 0–40 j', 0, 40, 'Y'],
    ['y2', 'Veau 40–90 j', 40, 90, 'Y'],
    ['y3', 'Veau 3–6 mois', 90, 180, 'Y'],
    ['y4', 'Génisse 6–9 mois', 180, 270, 'Y'],
    ['y5', 'Génisse 9–14 mois', 270, 420, 'Y'],
    ['y6', 'Génisse 14–17 mois', 420, 510, 'Y'],
    ['y7', 'Génisse 17 mois et +', 510, 100000, 'Y'],
  ];
  const EST_HERD_TYPES = [['L', 'Vache en lactation'], ['T', 'Tarie'], ['Y', 'Jeune']];
  const EST_R0 = {
    c1: { em: 15, lf: 9, sb: 3, c18: 9, my: 0.015, cmv: 0.09 },
    c2: { pa: 2, em: 18, lf: 7, sb: 2, c18: 7, my: 0.015, cmv: 0.09 },
    c0: { pa: 10, em: 6, c14: 3 },
    y1: { lt: 6 },
    y2: { lt: 6, pa: 1, lf: 0.5, c18: 2, ml: 0.1 },
    y3: { em: 3.5, lf: 2, c18: 2.7 },
    y4: { em: 6, lf: 3.5, c16: 3 },
    y5: { em: 10, lf: 3, c16: 3 },
    y6: { pa: 2, em: 10 },
    y7: { pa: 3, em: 12 },
  };
  const EST_RA = {
    c1: { em: 17, c18: 9, my: 0.015, cmv: 0.09 },
    c2: { em: 17, c18: 9, my: 0.015, cmv: 0.09 },
    c0: { c14: 5, em: 10, pa: 10 },
    y1: { lt: 4 },
    y2: { lt: 4, pa: 1, lf: 0.5, c18: 2, ml: 0.1 },
    y3: { c18: 3, pa: 1, lf: 1 },
    y5: { c16: 3, pa: 4, lf: 3 },
    y6: { c16: 3, pa: 4, lf: 3 },
    y7: { c16: 3, pa: 4, lf: 3 },
  };

  const estDay = value => {
    const s = String(value == null ? '' : value).slice(0, 10);
    return /^\d{4}-\d{2}-\d{2}$/.test(s) ? Date.parse(s + 'T00:00:00Z') : NaN;
  };
  const estIso = tms => new Date(tms).toISOString().slice(0, 10);
  const estToday = () => (GT.today ? GT.today() : estIso(Date.now()));
  const estQtyUnit = code => code === 'lt' ? fdUnit('لتر') : fdUnit('كغ');

  const estRead = () => {
    try {
      const value = JSON.parse(localStorage.getItem(EST_KEY) || 'null');
      return value && value.v === 1 ? value : null;
    } catch (error) { return null; }
  };
  const estWrite = model => {
    try { localStorage.setItem(EST_KEY, JSON.stringify(model)); } catch (error) { /* stockage plein */ }
  };

  const estFromBaseline = base => {
    const rations = {};
    EST_STAGES.forEach(([code]) => { rations[code] = Object.assign({}, (base.rations && base.rations[code]) || {}); });
    const prices = {}, kgs = {};
    (base.feeds || []).forEach(f => {
      prices[f.code] = Number(f.price_per_kg || 0);
      kgs[f.code] = Number(f.kg_per_unit || 0);
    });
    return {
      v: 1, sig: base.signature || '', dirty: false, stale: false,
      cfg: {
        start: (base.settings && base.settings.start) || estToday(),
        days: Number((base.settings && base.settings.days) || 90),
        keep: Number((base.settings && base.settings.keep) || 100),
      },
      herd: (base.herd || []).map(h => ({
        id: h.id || '', t: h.t || 'L', b: h.b || '', d: h.d || estToday(),
        n: h.n || '', m: h.m == null ? '' : h.m, kind: h.kind || '',
      })),
      prices, kgs, rations,
    };
  };

  const estResolve = (base, ui) => {
    if (ui.estModel && ui.estBaseSig === base.signature) return ui.estModel;
    let model = estRead();
    if (!model) model = estFromBaseline(base);
    else if (model.sig === base.signature) model.stale = false;
    else if (model.dirty) model.stale = true;
    else model = estFromBaseline(base);
    ui.estModel = model;
    ui.estBaseSig = base.signature;
    estWrite(model);
    return model;
  };

  const estStageOf = (animal, tms) => {
    if (animal.t === 'Y') {
      const birth = estDay(animal.d);
      if (isNaN(birth)) return null;
      const age = (tms - birth) / EST_DAY;
      if (age < 0) return null;
      const found = EST_STAGES.find(s => s[0][0] === 'y' && age >= s[2] && age < s[3]);
      return found ? found[0] : null;
    }
    let milkDay = null;
    const expected = estDay(animal.n);
    if (animal.n && !isNaN(expected) && tms >= expected) milkDay = (tms - expected) / EST_DAY;
    else if (animal.t === 'L') {
      const last = estDay(animal.d);
      if (!isNaN(last)) milkDay = (tms - last) / EST_DAY;
    }
    return (milkDay == null || milkDay > 305) ? 'c0' : milkDay <= 140 ? 'c1' : 'c2';
  };

  const estCompute = (model, base) => {
    const feeds = base.feeds || [];
    const feedByCode = Object.fromEntries(feeds.map(f => [f.code, f]));
    const startDay = estDay(model.cfg.start);
    const t0 = isNaN(startDay) ? estDay(estToday()) : startDay;
    const days = Math.max(1, Math.min(1095, Math.round(Number(model.cfg.days) || 1)));
    const keep = Math.max(0, Math.min(100, Number(model.cfg.keep) || 0)) / 100;
    const animals = model.herd.map(a => Object.assign({}, a));
    model.herd.forEach(a => {
      if (a.t !== 'Y' && a.n) animals.push({ t: 'Y', d: a.n, f: keep, projected: true });
    });
    const totals = {}, byGroup = { L: {}, T: {}, Y: {} }, monthly = {}, stageStart = {}, stageEnd = {};
    for (let i = 0; i < days; i++) {
      const tms = t0 + i * EST_DAY;
      const month = estIso(tms).slice(0, 7);
      for (const animal of animals) {
        const stage = estStageOf(animal, tms);
        if (!stage) continue;
        const group = stage[0] === 'y' ? 'Y' : (stage === 'c0' ? 'T' : 'L');
        const factor = animal.f == null ? 1 : Number(animal.f);
        const ration = model.rations[stage] || {};
        if (i === 0 && animal.f == null) stageStart[stage] = (stageStart[stage] || 0) + 1;
        if (i === days - 1) stageEnd[stage] = (stageEnd[stage] || 0) + factor;
        for (const code in ration) {
          const qty = Number(ration[code] || 0) * factor;
          if (!qty) continue;
          totals[code] = (totals[code] || 0) + qty;
          byGroup[group][code] = (byGroup[group][code] || 0) + qty;
          (monthly[month] = monthly[month] || {})[code] = (monthly[month][code] || 0) + qty;
        }
      }
    }
    const usedFeeds = feeds.filter(f => (totals[f.code] || 0) > 0).map(f => f.code);
    const priceOf = code => {
      const value = model.prices[code];
      if (value != null && value !== '') return Number(value) || 0;
      return Number((feedByCode[code] || {}).price_per_kg || 0);
    };
    const kgOf = code => {
      const value = model.kgs[code];
      if (value != null && value !== '') return Number(value) || 0;
      return Number((feedByCode[code] || {}).kg_per_unit || 0);
    };
    const feedCosts = Object.fromEntries(usedFeeds.map(code => [code, (totals[code] || 0) * priceOf(code)]));
    const total = usedFeeds.reduce((acc, code) => acc + feedCosts[code], 0);
    const months = Object.keys(monthly).sort();
    const monthlyCosts = {};
    months.forEach(month => {
      monthlyCosts[month] = usedFeeds.reduce((acc, code) => acc + (monthly[month][code] || 0) * priceOf(code), 0);
    });
    return {
      start: estIso(t0), end: estIso(t0 + (days - 1) * EST_DAY), days,
      totals, byGroup, monthly, monthlyCosts, months, stageStart, stageEnd,
      usedFeeds, feedCosts, total, avg: total / days,
      headsStart: Object.values(stageStart).reduce((a, b) => a + b, 0),
      headsEnd: Object.values(stageEnd).reduce((a, b) => a + b, 0),
      priceOf, kgOf, feedByCode,
    };
  };

  const estProjectionHtml = (base, model) => {
    const res = estCompute(model, base);
    const groupLabel = g => g === 'L' ? t('Lact.') : g === 'T' ? t('Taries') : t('Jeunes');
    return html`
      ${section(t('Paramètres de la projection'), html`
        <div class="settings-grid" dir="${fdDir()}">
          <div class="fld"><label>${t('Date de début')}</label><input class="field-in" type="date" value="${esc(model.cfg.start)}" data-est-cfg="start" data-fid="est-start"></div>
          <div class="fld"><label>${t('Durée (jours)')}</label><input class="field-in" type="number" min="1" max="1095" step="1" value="${model.cfg.days}" data-est-cfg="days" data-fid="est-days"></div>
          <div class="fld"><label>${t('% de veaux conservés')}</label><input class="field-in" type="number" min="0" max="100" step="1" value="${model.cfg.keep}" data-est-cfg="keep" data-fid="est-keep"></div>
        </div>
        <div class="fodder-inline-bar" style="margin-top:10px">
          <button type="button" class="btn small" data-est-days="30">${t('1 mois')}</button>
          <button type="button" class="btn small" data-est-days="90">${t('3 mois')}</button>
          <button type="button" class="btn small" data-est-days="180">${t('6 mois')}</button>
          <button type="button" class="btn small" data-est-days="365">${t('1 an')}</button>
          <span class="grow"></span>
          <button type="button" class="btn small ghost" data-est-sync>${t('Synchroniser depuis la base')}</button>
        </div>
      `)}
      <dl class="kpi-strip" dir="${fdDir()}" style="margin-bottom:18px">
        <div><dt>${t('Coût total sur la période')}</dt><dd>${fdNum(res.total)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Coût journalier moyen')}</dt><dd>${fdNum(res.avg)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Effectif au début')}</dt><dd>${fdNum(res.headsStart, 1)}<small>${t('têtes')}</small></dd></div>
        <div><dt>${t('Effectif à la fin')}</dt><dd>${fdNum(res.headsEnd, 1)}<small>${t('têtes')}</small></dd></div>
      </dl>
      <p class="muted" dir="${fdDir()}">${t('Période :')} <b>${esc(res.start)}</b> → <b>${esc(res.end)}</b> · ${res.days} ${t('jours')}</p>
      ${section(t('Quantités et coûts'), html`
        <div class="table-wrap" dir="${fdDir()}"><table class="t"><thead><tr>
          <th>${t('Aliment')}</th><th class="n">${t('Quantité')}</th><th class="n">${t('Unités')}</th>
          <th class="n">${t('Prix (DA/kg ou L)')}</th><th class="n">${t('Coût')}</th>
          <th class="n">${groupLabel('L')}</th><th class="n">${groupLabel('T')}</th><th class="n">${groupLabel('Y')}</th>
        </tr></thead><tbody>
          ${res.usedFeeds.length ? res.usedFeeds.map(code => {
            const feed = res.feedByCode[code] || {};
            const qty = res.totals[code] || 0;
            const kg = res.kgOf(code);
            const units = kg > 0 ? Math.ceil(qty / kg) : null;
            return html`<tr class="static">
              <td><b>${esc(fdFeedName(feed))}</b></td>
              <td class="n">${fdNum(qty)} ${esc(estQtyUnit(code))}</td>
              <td class="n">${units == null ? '—' : html`${fdNum(units)} ${esc(fdUnit(feed.unit))}`}</td>
              <td class="n">${fdNum(res.priceOf(code), 2)}</td>
              <td class="n"><b>${fdNum(res.feedCosts[code])} ${t('DA')}</b></td>
              <td class="n">${fdNum(res.byGroup.L[code] || 0)}</td>
              <td class="n">${fdNum(res.byGroup.T[code] || 0)}</td>
              <td class="n">${fdNum(res.byGroup.Y[code] || 0)}</td>
            </tr>`;
          }) : html`<tr class="static"><td colspan="8"><div class="empty-state">${t('Aucun aliment consommé sur la période.')}</div></td></tr>`}
          <tr class="static" data-no-sort style="background:var(--paper-2);font-weight:700">
            <td>${t('Total')}</td><td></td><td></td><td></td>
            <td class="n">${fdNum(res.total)} ${t('DA')}</td><td colspan="3"></td>
          </tr>
        </tbody></table></div>
      `)}
      ${res.months.length ? section(t('Répartition mensuelle'), html`
        <div class="table-wrap" dir="${fdDir()}"><table class="t"><thead><tr>
          <th>${t('Mois')}</th>${res.usedFeeds.map(code => html`<th class="n">${esc(fdFeedName(res.feedByCode[code]))}</th>`)}<th class="n">${t('Coût')}</th>
        </tr></thead><tbody>
          ${res.months.map(month => html`<tr class="static">
            <td><b>${esc(month)}</b></td>
            ${res.usedFeeds.map(code => html`<td class="n">${fdNum((res.monthly[month] || {})[code] || 0)}</td>`)}
            <td class="n"><b>${fdNum(res.monthlyCosts[month] || 0)} ${t('DA')}</b></td>
          </tr>`)}
        </tbody></table></div>
      `) : ''}
      ${section(t('Répartition du troupeau par stade'), html`
        <div class="table-wrap" dir="${fdDir()}"><table class="t"><thead><tr>
          <th>${t('Stade')}</th><th class="n">${t('Au début')}</th><th class="n">${t('À la fin')}</th>
        </tr></thead><tbody>
          ${EST_STAGES.map(stage => html`<tr class="static">
            <td>${t(stage[1])}</td>
            <td class="n">${fdNum(res.stageStart[stage[0]] || 0, 1)}</td>
            <td class="n">${fdNum(res.stageEnd[stage[0]] || 0, 1)}</td>
          </tr>`)}
        </tbody></table></div>
      `)}
    `;
  };

  const estHerdHtml = (base, model) => {
    const counts = { L: 0, T: 0, Y: 0 };
    model.herd.forEach(a => { if (counts[a.t] != null) counts[a.t] += 1; });
    const kindLabel = kind => kind === 'cow' ? t('Vache') : kind === 'heifer' ? t('Génisse')
      : kind === 'calf' ? t('Veau') : kind === 'group' ? t('Groupe') : '';
    return html`
      <div class="fodder-inline-bar" dir="${fdDir()}" style="margin-bottom:10px">
        <button type="button" class="btn primary small" data-est-add="L">+ ${t('Vache')}</button>
        <button type="button" class="btn primary small" data-est-add="Y">+ ${t('Veau / génisse')}</button>
        <span class="muted grow">${t('Le tableau est pré-rempli avec les animaux réels. Modifiez les dates, catégories ou effectifs : les changements restent locaux.')}</span>
        <button type="button" class="btn small ghost" data-est-sync>${t('Synchroniser depuis la base')}</button>
      </div>
      <p class="muted" dir="${fdDir()}">${t('« Date » = dernier vêlage pour une vache, date de naissance pour un jeune. « Vêlage prévu » est optionnel (vache tarie ou gestante).')}</p>
      <div class="table-wrap" dir="${fdDir()}"><table class="t"><thead><tr>
        <th>${t('N°')}</th><th>${t('Catégorie')}</th><th>${t('Race')}</th><th>${t('Date')}</th>
        <th>${t('Vêlage prévu')}</th><th class="n">${t('Lait (L)')}</th><th></th>
      </tr></thead><tbody>
        ${model.herd.map((a, i) => html`<tr class="static">
          <td><input class="field-in in-sm" style="width:96px" value="${esc(a.id)}" data-est-herd="${i}:id" data-fid="est-herd-${i}-id">${kindLabel(a.kind) ? html`<br><small class="muted">${esc(kindLabel(a.kind))}</small>` : ''}</td>
          <td><select class="field-in in-sm" data-est-herd="${i}:t" data-fid="est-herd-${i}-t">
            ${EST_HERD_TYPES.map(([value, label]) => html`<option value="${value}" ${raw(a.t === value ? 'selected' : '')}>${t(label)}</option>`)}
          </select></td>
          <td><input class="field-in in-sm" style="width:96px" value="${esc(a.b)}" data-est-herd="${i}:b" data-fid="est-herd-${i}-b"></td>
          <td><input class="field-in in-sm" type="date" value="${a.d || ''}" data-est-herd="${i}:d" data-fid="est-herd-${i}-d"></td>
          <td><input class="field-in in-sm" type="date" value="${a.n || ''}" ${raw(a.t === 'Y' ? 'disabled' : '')} data-est-herd="${i}:n" data-fid="est-herd-${i}-n"></td>
          <td class="n"><input class="field-in in-sm" style="width:78px" type="number" step="0.1" value="${a.m == null ? '' : a.m}" ${raw(a.t === 'Y' ? 'disabled' : '')} data-est-herd="${i}:m" data-fid="est-herd-${i}-m"></td>
          <td class="n"><button type="button" class="btn small ghost" data-est-del="${i}" title="${t('Supprimer')}">✕</button></td>
        </tr>`)}
      </tbody></table></div>
      <p class="muted" dir="${fdDir()}">${t('Vaches en lactation')} : ${counts.L} · ${t('Taries')} : ${counts.T} · ${t('Jeunes')} : ${counts.Y}</p>
    `;
  };

  const estRationsHtml = (base, model) => {
    const feeds = base.feeds || [];
    const valueOr = (value, fallback) => value == null || value === '' ? fallback : value;
    return html`
      <div class="fodder-inline-bar" dir="${fdDir()}" style="margin-bottom:10px">
        <button type="button" class="btn small" data-est-preset="db">${t('Rations de la planification')}</button>
        <button type="button" class="btn small" data-est-preset="excel">${t('Rations du fichier Excel')}</button>
        <button type="button" class="btn small" data-est-preset="actual">${t('Ration réelle du 19/11/2026')}</button>
        <span class="muted grow">${t('Les prix, poids d’unité et stocks viennent du catalogue fourrager et de l’entrepôt. Les valeurs modifiées ici restent locales.')} ${t('Les rations proviennent de la planification (9 phases) ; la phase 0–3 mois est utilisée pour les deux stades veaux 0–40 j et 40–90 j.')}</span>
      </div>
      ${section(t('Rations journalières par stade (kg brut / tête / jour, lait en L)'), html`
        <div class="table-wrap" dir="${fdDir()}"><table class="t"><thead><tr>
          <th>${t('Stade')}</th>${feeds.map(f => html`<th class="n">${esc(fdFeedName(f))}<br><small class="muted">${esc(fdUnit(f.unit))}</small></th>`)}
        </tr></thead><tbody>
          ${EST_STAGES.map(([stage, label]) => html`<tr class="static">
            <td><b>${t(label)}</b></td>
            ${feeds.map(f => {
              const value = (model.rations[stage] || {})[f.code];
              return html`<td class="n"><input class="field-in in-sm" style="width:64px" type="number" step="any" value="${value == null || value === 0 ? '' : value}" data-est-ration="${stage}:${f.code}" data-fid="est-rat-${stage}-${f.code}"></td>`;
            })}
          </tr>`)}
          <tr class="static" data-no-sort style="background:var(--paper-2);font-weight:700">
            <td>${t('Prix (DA/kg ou L)')}</td>
            ${feeds.map(f => html`<td class="n"><input class="field-in in-sm" style="width:64px" type="number" step="any" value="${valueOr(model.prices[f.code], f.price_per_kg)}" data-est-price="${f.code}" data-fid="est-price-${f.code}"></td>`)}
          </tr>
          <tr class="static" data-no-sort style="background:var(--paper-2);font-weight:700">
            <td>${t('Poids de l’unité (kg) — 0 = sans unité')}</td>
            ${feeds.map(f => html`<td class="n"><input class="field-in in-sm" style="width:64px" type="number" step="any" value="${valueOr(model.kgs[f.code], f.kg_per_unit)}" data-est-kg="${f.code}" data-fid="est-kg-${f.code}"></td>`)}
          </tr>
          <tr class="static" data-no-sort style="background:var(--paper-2);font-weight:700">
            <td>${t('Stock entrepôt (kg)')}</td>
            ${feeds.map(f => html`<td class="n">${fdNum(f.stock_kg || 0, 1)}</td>`)}
          </tr>
          <tr class="static" data-no-sort style="background:var(--paper-2);font-weight:700">
            <td>${t('Stock entrepôt (unités)')}</td>
            ${feeds.map(f => html`<td class="n">${f.stock_units ? fdNum(f.stock_units, 1) : '—'}</td>`)}
          </tr>
        </tbody></table></div>
      `)}
    `;
  };

  const estRenderTab = (base, ui) => {
    if (!base) return html`<div class="empty-state">${t('Estimateur indisponible : rechargez la page ou vérifiez la base.')}</div>`;
    const model = estResolve(base, ui);
    const tabs = [['projection', t('Projections')], ['herd', t('Troupeau')], ['rations', t('Rations et prix')]];
    if (!tabs.some(([id]) => id === ui.estTab)) ui.estTab = 'projection';
    const src = base.sources || {};
    const srcLabel = src.herd === 'animals' ? t('Effectifs réels (vaches, génisses, veaux)')
      : src.herd === 'fodder_groups' ? t('Groupes fourragers (repli)') : t('Aucun effectif');
    const body = ui.estTab === 'projection' ? estProjectionHtml(base, model)
      : ui.estTab === 'herd' ? estHerdHtml(base, model) : estRationsHtml(base, model);
    return html`
      <div class="note" dir="${fdDir()}">
        ${t('Données pré-remplies depuis la base : effectifs réels, catalogue fourrager, stock de l’entrepôt, rations et paramètres. Les modifications restent locales et n’écrivent pas dans l’entrepôt.')}
        <b>${srcLabel}</b>.
      </div>
      ${model.stale ? html`<div class="note" dir="${fdDir()}" style="border-color:var(--orange)">
        ${t('La base a changé depuis vos modifications locales. Cliquez sur « Synchroniser depuis la base » pour repartir des données actuelles.')}
      </div>` : ''}
      <div class="tabs" dir="${fdDir()}" style="margin-bottom:18px" role="tablist">
        ${tabs.map(([id, label]) => html`<button type="button" role="tab" aria-selected="${ui.estTab === id ? 'true' : 'false'}" data-est-tab="${id}">${label}</button>`)}
      </div>
      ${body}
    `;
  };

  P.fodder = {
    title: () => t('Planification des fourrages'),
    load: () => call('fodder_state'),
    analysisView(d) {
      const dir = fdDir(), r = d.results, k = r.kpis;
        const m1 = r.milk && r.milk.m1, m2 = r.milk && r.milk.m2;
        const ce = (r.calves_eval && r.calves_eval.ce) || [];
        const scRows = (r.calves_eval && r.calves_eval.sc_rows) || [];
        const sc2Rows = (r.calves_eval && r.calves_eval.sc2_rows) || [];
        const cgRows = (r.calves_eval && r.calves_eval.cg_rows) || [];
        const bestScAge = r.calves_eval && r.calves_eval.sc_best_age;
        const split = (r.calves_eval && r.calves_eval.split) || { cow: 0, calf: 0 };
        const actEval = (r.feed_eval || []).filter(x => x.need_kg > 0 || x.stock_units > 0);
        const monthly = r.monthly || { feed_indices: [], rows: [], max_cost: 1 };
        const recs = r.recommendations || [];
        const resPhases = (I18N.lang === 'ar' ? d.phase_labels_ar : d.phase_labels_fr) || [];

        const milkCard = (title, m) => panel(title, html`
          <dl class="kpi-strip stack" dir="${dir}">
            <div><dt>${t('Production laitière totale')}</dt><dd>${fdNum(m.p)}<small>${t('L')}</small></dd></div>
            <div><dt>${t('Alloué aux veaux / vendu')}</dt><dd>${fdNum(m.cvl)} / ${fdNum(m.sold)}<small>${t('L')}</small></dd></div>
            <div><dt>${t('Valeur du lait vs alimentation')}</dt><dd>${fdNum(m.v)} / ${fdNum(m.c)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Solde net')}</dt><dd style="color:${m.b < 0 ? 'var(--red)' : 'var(--green)'}">${fdNum(m.b)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Coût alimentaire / marge par L')}</dt><dd>${m.cl == null ? '—' : m.cl.toFixed(1)} / ${m.m == null ? '—' : m.m.toFixed(1)}<small>${t('DA/L')}</small></dd></div>
          </dl>
        `, { cls: 'fixed-sm' });

        return html`
          <div class="cols eq" dir="${dir}">
            ${milkCard(t('Bilan lait théorique (sur l’horizon)'), m1 || { p: 0, cvl: 0, sold: 0, v: 0, c: 0, b: 0 })}
            ${m2 ? milkCard(t('Bilan lait réel (période enregistrée)'), m2) : panel(t('Répartition du coût entre vaches et veaux'), html`
              <dl class="kpi-strip stack" dir="${dir}">
                <div><dt>${t('Coût des vaches')}</dt><dd>${fdNum(split.cow)}<small>${t('DA')}</small></dd></div>
                <div><dt>${t('Coût des veaux et génisses')}</dt><dd>${fdNum(split.calf)}<small>${t('DA')}</small></dd></div>
                <div><dt>${t('Coût total')}</dt><dd>${fdNum(k.total_cost)}<small>${t('DA')}</small></dd></div>
              </dl>
            `, { cls: 'fixed-sm' })}
          </div>

          ${section(t('Coût et effectif par tranche d’âge et phase physiologique'), html`
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>${t('Catégorie')}</th><th class="n">${t('Têtes aujourd’hui')}</th><th class="n">${t('Moyenne têtes')}</th><th class="n">${t('Coût alimentaire (DA)')}</th><th class="n">${t('Part')}</th>
            </tr></thead><tbody>
              ${(r.categories || []).map(c => html`<tr class="static">
                <td><b>${fdCatLabel(c)}</b></td>
                <td class="n">${fdNum(c.heads_today, 1)}</td>
                <td class="n">${fdNum(c.heads_avg, 1)}</td>
                <td class="n">${fdNum(c.cost)} ${t('DA')}</td>
                <td class="n">${k.total_cost > 0 ? (c.cost / k.total_cost * 100).toFixed(1) + '%' : '0%'}</td>
              </tr>`)}
            </tbody></table></div>
          `)}

          ${section(t('Évaluation du stock, des besoins et des dates de rupture'), html`
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>${t('Aliment')}</th><th>${t('Unité')}</th><th class="n">${t('Besoin')}</th><th class="n">${t('Stock')}</th><th class="n">${t('Autoproduction')}</th><th class="n">${t('Solde')}</th><th>${t('Rupture')}</th><th class="n">${t('À acheter')}</th><th class="n">${t('Coût d’achat')}</th><th>${t('Statut')}</th>
            </tr></thead><tbody>
              ${actEval.map(x => {
                const [scls, slab] = fdStatusBadge(x.status);
                return html`<tr class="static">
                  <td><b>${x.name}</b></td><td>${x.unit}</td>
                  <td class="n">${fdNum(x.need_units, 1)}</td>
                  <td class="n">${fdNum(x.stock_units, 1)}</td>
                  <td class="n">${fdNum(x.own_units, 1)}</td>
                  <td class="n" style="color:${x.balance_units < 0 ? 'var(--red)' : 'inherit'}"><b>${fdNum(x.balance_units, 1)}</b></td>
                  <td>${x.runout_iso ? `${x.runout_iso} (${x.runout_day} ${t('j')})` : t('Suffisant')}</td>
                  <td class="n">${fdNum(x.to_buy_units)}</td>
                  <td class="n">${fdNum(x.buy_cost)} ${t('DA')}</td>
                  <td><span class="badge-soft ${scls}">${slab}</span></td>
                </tr>`;
              })}
            </tbody></table></div>
          `)}

          ${actEval.some(x => x.need_kg > 0) ? section(t('Matrice détaillée des besoins par catégorie (kg brut)'), html`
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>${t('Aliment')}</th>${resPhases.map(p => html`<th class="n">${p}</th>`)}<th class="n">${t('Total (kg)')}</th>
            </tr></thead><tbody>
              ${actEval.filter(x => x.need_kg > 0).map(x => html`<tr class="static">
                <td><b>${x.name}</b></td>
                ${resPhases.map((_, pIdx) => html`<td class="n">${fdNum((r.need_matrix[pIdx] && r.need_matrix[pIdx][x.i]) || 0)}</td>`)}
                <td class="n"><b>${fdNum(x.need_kg)}</b></td>
              </tr>`)}
            </tbody></table></div>
          `) : ''}

          ${ce.length ? section(t('Évaluation des veaux et indicateur de vente optimale'), html`
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>${t('Lot')}</th><th>${t('Sexe')}</th><th class="n">${t('Nombre')}</th><th class="n">${t('Âge (j)')}</th><th class="n">${t('Poids (kg)')}</th><th class="n">${t('GMQ réel')}</th><th class="n">${t('GMQ cible')}</th><th class="n">${t('Coût kg gagné')}</th><th class="n">${t('Marge actuelle/tête')}</th><th>${t('Meilleure vente prévue')}</th>
            </tr></thead><tbody>
              ${ce.map(e => html`<tr class="static">
                <td><b>${e.id}</b></td><td>${e.sx === 'F' ? t('Femelle') : t('Mâle')}</td>
                <td class="n">${fdNum(e.n)}</td><td class="n">${fdNum(e.a)}</td>
                <td class="n">${fdNum(e.w, 1)}</td>
                <td class="n">${e.gmq == null ? '—' : fdNum(e.gmq) + ' ' + t('g')}</td>
                <td class="n">${e.gmT == null ? '—' : fdNum(e.gmT) + ' ' + t('g')}</td>
                <td class="n">${e.ckg == null ? '—' : fdNum(e.ckg) + ' ' + t('DA')}</td>
                <td class="n" style="color:${e.mNow < 0 ? 'var(--red)' : 'var(--green)'}"><b>${fdNum(e.mNow)} ${t('DA')}</b></td>
                <td>${e.sx === 'M' ? `${e.date} (${e.d} ${t('j')} · ${fdNum(e.wS, 0)} ${t('kg')} · ${t('marge')} ${fdNum(e.mS)} ${t('DA')})` : t('Renouvellement')}</td>
              </tr>`)}
            </tbody></table></div>
          `) : ''}

          ${scRows.length ? section(t('Scénarios de vente des veaux à quatre stades types'), html`
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>${t('Stade de vente')}</th><th class="n">${t('Âge (j)')}</th><th class="n">${t('Poids (kg)')}</th><th class="n">${t('Recette (DA)')}</th><th class="n">${t('Coût alim.')}</th><th class="n">${t('Autres charges')}</th><th class="n">${t('Net par tête')}</th><th class="n">${t('Gain vs naissance')}</th><th class="n">${t('Net / jour')}</th>
            </tr></thead><tbody>
              ${scRows.map(x => html`<tr class="static ${x.a === bestScAge ? 'star-row' : ''}">
                <td><b>${x.a === bestScAge ? '★ ' : ''}${x.lab}</b></td>
                <td class="n">${x.a}</td><td class="n">${fdNum(x.w, 0)}</td>
                <td class="n">${fdNum(x.rev)}</td><td class="n">${fdNum(x.feed)}</td><td class="n">${fdNum(x.oh)}</td>
                <td class="n"><b>${fdNum(x.net)} ${t('DA')}</b></td>
                <td class="n">${x.vs >= 0 ? '+' : ''}${fdNum(x.vs)}</td>
                <td class="n">${x.nd == null ? '—' : fdNum(x.nd) + ' ' + t('DA')}</td>
              </tr>`)}
            </tbody></table></div>
            ${sc2Rows.length ? html`<div class="table-wrap" dir="${dir}" style="margin-top:12px"><table class="t"><thead><tr>
              <th>${t('Lot mâles')}</th><th class="n">${t('Nombre')}</th>${scRows.map(x => html`<th class="n">${x.lab}</th>`)}<th>${t('Optimum du lot')}</th>
            </tr></thead><tbody>
              ${sc2Rows.map(row => html`<tr class="static">
                <td><b>${row.id}</b></td><td class="n">${fdNum(row.n)}</td>
                ${row.options.map((o, idx) => html`<td class="n ${idx === row.best_idx ? 'star-row' : ''}">${o.cohort_total == null ? '—' : fdNum(o.cohort_total) + ' ' + t('DA')}</td>`)}
                <td><b>${row.best_label || '—'}</b></td>
              </tr>`)}
            </tbody></table></div>` : ''}
          `) : ''}

          ${cgRows.length ? section(t('Trajectoire standard de croissance du veau et coût du kg'), html`
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th class="n">${t('Âge (j / mois)')}</th><th class="n">${t('Poids (kg)')}</th><th class="n">${t('Coût cumulé')}</th><th class="n">${t('Coût du kg gagné')}</th><th class="n">${t('Coût marginal / jour')}</th><th class="n">${t('Valeur gain / jour')}</th><th class="n">${t('Marge cumulée')}</th>
            </tr></thead><tbody>
              ${cgRows.map(g => html`<tr class="static">
                <td class="n">${g.age_days} ${t('j')} (${g.age_months} ${t('mois')})</td>
                <td class="n">${fdNum(g.weight, 1)}</td>
                <td class="n">${fdNum(g.cum_cost)} ${t('DA')}</td>
                <td class="n">${g.cost_per_kg == null ? '—' : fdNum(g.cost_per_kg) + ' ' + t('DA')}</td>
                <td class="n">${fdNum(g.marginal_day_cost, 1)} ${t('DA')}</td>
                <td class="n">${fdNum(g.daily_growth_value, 1)} ${t('DA')}</td>
                <td class="n" style="color:${g.margin_at_age < 0 ? 'var(--red)' : 'var(--green)'}"><b>${fdNum(g.margin_at_age)} ${t('DA')}</b></td>
              </tr>`)}
            </tbody></table></div>
          `) : ''}

          ${monthly.rows && monthly.rows.length ? section(t('Consommation mensuelle prévue et coût mensuel'), html`
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>${t('Mois')}</th><th class="n">${t('Moyenne vaches')}</th><th class="n">${t('Moyenne veaux')}</th><th class="n">${t('Coût mensuel (DA)')}</th><th style="width:160px">${t('Répartition')}</th>
            </tr></thead><tbody>
              ${monthly.rows.map(m => {
                const w = monthly.max_cost > 0 ? Math.min(100, Math.round(m.cost / monthly.max_cost * 100)) : 0;
                return html`<tr class="static">
                  <td><b>${m.month}</b></td>
                  <td class="n">${fdNum(m.cw, 1)}</td>
                  <td class="n">${fdNum(m.cf, 1)}</td>
                  <td class="n"><b>${fdNum(m.cost)} ${t('DA')}</b></td>
                  <td><div class="rank" style="grid-template-columns:1fr"><div class="bar"><i style="width:${w}%"></i></div></div></td>
                </tr>`;
              })}
            </tbody></table></div>
          `) : ''}

          ${section(t('Recommandations et pistes d’action ({n})', { n: recs.length }), html`
            <div class="fodder-recs" dir="${dir}">
              ${recs.length ? recs.map(rc => html`<div class="fodder-rec"><b>${rc.title}</b><span>${rc.body}</span></div>`)
                : html`<p class="muted">${t('Aucune recommandation supplémentaire pour le moment.')}</p>`}
            </div>
          `)}
        `;
    },
    view(d) {
      const ui = fdState(), dir = fdDir();
      const s = d.state, r = d.results, st = s.settings, k = r.kpis;
      const feeds = s.feeds || [], alerts = r.alerts || [], dismissed = s.dismissed_alerts || [];
      const shownAlerts = alerts.slice(0, 6);
      const lim3 = (s.limits && (s.limits['3'] || s.limits[3])) || {};
      const actFeeds = feeds.filter((f, idx) => (r.feed_eval[idx] && r.feed_eval[idx].need_kg > 0) || f.actual_consumed_units > 0 || f.stock_units > 0);

      const TABS = [
        ['rations', t('1. Rations')],
        ['stock', t('2. Stock et prix')],
        ['actual', t('3. Consommation réelle')],
        ['report', t('4. Rapport')],
        ['estimate', t('5. Estimation des besoins du troupeau')],
      ];
      if (!TABS.some(([id]) => id === ui.tab)) ui.tab = 'rations';

      const numField = (key, label, val, opts) => {
        const o = opts || {};
        return html`<div class="fld"><label>${label}</label><input class="field-in" type="${o.type || 'number'}" ${o.step != null ? raw(`step="${o.step}"`) : raw('step="any"')} value="${val == null ? '' : val}" data-set="${key}" data-fid="set-${key}"></div>`;
      };

      const notifBlock = html`
        <div class="fodder-notif" dir="${dir}">
          <div class="fodder-notif-head">
            <h3>${t('Centre de notifications et alertes ({n})', { n: alerts.length })}${r.critical_alerts_count ? ` · ${t('{n} critique(s)', { n: r.critical_alerts_count })}` : ''}</h3>
            <div class="fodder-inline-bar" style="margin:0">
              ${alerts.length > 6 ? moreBtn('fodder-alerts', alerts.length, 6) : ''}
              ${dismissed.length ? html`<button type="button" class="btn small" data-fodder-act="restore-alerts">${t('Restaurer les masquées ({n})', { n: dismissed.length })}</button>` : ''}
            </div>
          </div>
          ${alerts.length
            ? html`<div class="fodder-notif-list">${shownAlerts.map(a => {
                const [bcls, blab] = fdAlertBadge(a.l);
                return html`<div class="fodder-alert">
                  <span class="badge-soft ${bcls}">${blab}</span>
                  <div class="msg">${a.t}</div>
                  <button type="button" class="dismiss" title="${t('Masquer cette alerte')}" data-fodder-dismiss="${a.k}">×</button>
                </div>`;
              })}</div>`
            : html`<p class="muted" style="margin:0">${dismissed.length ? t('Toutes les alertes sont temporairement masquées — vous pouvez les restaurer ci-dessus.') : t('Aucune alerte pour le moment — la situation est stable.')}</p>`}
        </div>
      `;

      let tabBody = '';
      if (ui.tab === 'rations') {
        const phases = (I18N.lang === 'ar' ? d.phase_labels_ar : d.phase_labels_fr) || [];
        const limFeeds = [
          [3, t('Plafond jours ensilage (0–3 mois)')],
          [8, t('Plafond jours paille/mélasse (0–3 mois)')],
          [10, t('Plafond jours luzerne (0–3 mois)')],
          [12, t('Plafond jours aliment démarrage (0–3 mois)')],
          [16, t('Plafond jours lait (0–3 mois)')],
        ];
        const phaseDayCost = phases.map((_, pIdx) => feeds.reduce((acc, f, fIdx) => acc + Number((s.rations[pIdx] && s.rations[pIdx][fIdx]) || 0) * Number(f.price_per_kg || 0), 0));

        tabBody = html`
          <div class="note" dir="${dir}">${t('Les valeurs sont en kg brut / tête / jour sur les 9 phases physiologiques (0 à 8). Modifiez n’importe quelle cellule : les besoins sont recalculés immédiatement.')}</div>
          ${section(t('Limites en jours pour la première phase (veaux 0–3 mois)'), panel('', html`
            <div class="settings-grid" dir="${dir}">
              ${limFeeds.map(([fIdx, lbl]) => {
                const curLim = lim3[String(fIdx)] != null ? lim3[String(fIdx)] : (lim3[fIdx] != null ? lim3[fIdx] : '');
                return html`<div class="fld"><label>${lbl}</label><input class="field-in" type="number" step="1" value="${curLim}" data-limit="3:${fIdx}" data-fid="lim-3-${fIdx}"></div>`;
              })}
            </div>
          `))}
          ${section(t('Grille des rations journalières par catégorie (23 aliments × 9 phases)'), html`
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>#</th><th>${t('Aliment')}</th>${phases.map((p, idx) => html`<th class="n">${idx + 1}. ${p}</th>`)}
            </tr></thead><tbody>
              ${feeds.map((f, fIdx) => html`<tr class="static">
                <td class="n muted">${fIdx + 1}</td>
                <td><b>${fdFeedName(f)}</b> <span class="muted" style="font-size:12px">(${fdUnit(f.unit)})</span></td>
                ${phases.map((_, pIdx) => {
                  const q = (s.rations[pIdx] && s.rations[pIdx][fIdx]) || 0;
                  return html`<td class="n"><input class="field-in in-sm" style="width:74px" type="number" step="0.01" value="${q}" data-ration="${pIdx}:${fIdx}" data-fid="rat-${pIdx}-${fIdx}"></td>`;
                })}
              </tr>`)}
              <tr class="static" data-no-sort style="background:var(--paper-2);font-weight:700">
                <td></td><td>${t('Coût journalier de la ration (DA/tête/jour)')}</td>
                ${phaseDayCost.map(c => html`<td class="n">${fdNum(c, 0)}</td>`)}
              </tr>
            </tbody></table></div>
          `)}
        `;
      } else if (ui.tab === 'stock') {
        const whLinks = (d.warehouse_feed_links && d.warehouse_feed_links.linked_feeds) || [];
        tabBody = html`
          ${section(t('Inventaire des prix et matière sèche des aliments ({n})', { n: feeds.length }), html`
            <div class="fodder-inline-bar" dir="${dir}" style="margin-bottom:10px">
              <span class="muted grow">${t('Le stock des aliments est géré dans l’Entrepôt central. Ajoutez un nouvel aliment dans l’entrepôt, puis liez-le ci-dessous pour suivre sa déduction spécifique aux vaches.')}</span>
              <button type="button" class="btn primary small" data-go="#/warehouse">+ ${t('Ajouter dans l’Entrepôt central')}</button>
            </div>
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>#</th><th>${t('Aliment')}</th><th>${t('Unité')}</th><th class="n">${t('kg / unité')}</th><th class="n">${t('Prix (DA/kg)')}</th><th class="n">${t('Matière sèche (%)')}</th>
            </tr></thead><tbody>
              ${feeds.map(f => html`<tr class="static">
                  <td class="n muted">${f.idx + 1}</td>
                  <td><b>${fdFeedName(f)}</b></td>
                  <td><input class="field-in in-sm" style="width:76px" type="text" value="${fdUnit(f.unit)}" data-feed="${f.idx}:unit" data-fid="fd-${f.idx}-u"></td>
                  <td class="n"><input class="field-in in-sm" type="number" step="0.1" value="${f.kg_per_unit}" data-feed="${f.idx}:kg_per_unit" data-fid="fd-${f.idx}-kgu"></td>
                  <td class="n"><input class="field-in in-sm" type="number" step="0.5" value="${f.price_per_kg}" data-feed="${f.idx}:price_per_kg" data-fid="fd-${f.idx}-pr"></td>
                  <td class="n"><input class="field-in in-sm" type="number" step="0.5" value="${f.dry_matter_pct}" data-feed="${f.idx}:dry_matter_pct" data-fid="fd-${f.idx}-dm"></td>
                </tr>`)}
            </tbody></table></div>
          `)}
          ${section(t('Aliments de l’Entrepôt central liés aux Vaches'), html`
            <div class="fodder-inline-bar" dir="${dir}" style="margin-bottom:10px">
              <span class="muted grow">${t('Liez des aliments ou récoltes depuis l’Entrepôt central pour suivre et déduire le stock spécifique aux vaches.')}</span>
              <button type="button" class="btn primary small" data-cow-link-wh>+ ${t('Lier un aliment de l’entrepôt')}</button>
            </div>
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>${t('Aliment')}</th><th>${t('Catégorie')}</th><th class="n">${t('Stock disponible')}</th><th class="n">${t('Seuil min')}</th><th class="n">${t('Coût unit. (DA)')}</th><th>${t('Emplacement')}</th><th></th>
            </tr></thead><tbody>
              ${whLinks.length ? whLinks.map(lf => html`<tr class="static">
                <td><b>${lf.display_name || lf.name}</b>${lf.batch_id ? html` <small class="muted">(${lf.batch_id})</small>` : ''}${lf.is_low ? html` <span class="pill red">${t('Stock bas')}</span>` : ''}</td>
                <td>${t(lf.category)}</td>
                <td class="n"><b>${fdNum(lf.quantity, 1)}</b> ${lf.unit || 'kg'}</td>
                <td class="n">${fdNum(lf.min_stock_threshold || 0, 1)}</td>
                <td class="n">${fdNum(lf.unit_cost || 0, 2)}</td>
                <td>${lf.location || '—'}</td>
                <td class="n"><div class="row-actions">
                  <button type="button" class="btn small primary" data-cow-feed-use="${lf.warehouse_item_id}">${t('Distribuer')}</button>
                  <button type="button" class="btn small ghost" data-cow-feed-unlink="${lf.link_id}">${t('Délier')}</button>
                </div></td>
              </tr>`) : html`<tr class="static"><td colspan="7"><div class="empty-state">${t('Aucun aliment lié pour cette espèce')}</div></td></tr>`}
            </tbody></table></div>
          `)}
        `;
      } else if (ui.tab === 'actual') {
        const act = r.actual || { days: 0, rows: [] };
        tabBody = html`
          ${section(t('Période réelle et production laitière réelle'), panel('', html`
            <div class="settings-grid" dir="${dir}">
              ${numField('actual_period_start', t('Début de la période réelle'), st.actual_period_start, { type: 'date', step: null })}
              ${numField('actual_period_end', t('Fin de la période réelle'), st.actual_period_end, { type: 'date', step: null })}
              ${numField('milk_actual_period_l', t('Production laitière réelle sur la période (L)'), st.milk_actual_period_l, { step: '10' })}
              <div class="fld"><label>${t('Durée calculée de la période')}</label><div class="field-in" style="display:flex;align-items:center;font-weight:700">${act.days || 0} ${t('jours')}</div></div>
            </div>
          `))}

          ${section(t('Consommation réelle enregistrée vs théorique sur la période'), html`
            <div class="table-wrap" dir="${dir}" style="margin-bottom:18px"><table class="t"><thead><tr>
              <th>${t('Aliment')}</th><th>${t('Unité')}</th><th class="n">${t('Quantité réelle consommée (unités)')}</th><th class="n">${t('Réel (kg)')}</th><th class="n">${t('Théorique (kg)')}</th><th class="n">${t('Écart (kg)')}</th><th class="n">${t('Écart %')}</th><th>${t('Statut')}</th><th class="n">${t('Projection annuelle réelle (kg)')}</th><th class="n">${t('Projection annuelle théorique (kg)')}</th>
            </tr></thead><tbody>
              ${act.rows && act.rows.length ? act.rows.map(row => {
                const f = feeds[row.i] || {};
                const [acls, alab] = fdActBadge(row.status);
                return html`<tr class="static">
                  <td><b>${row.name}</b></td>
                  <td>${fdUnit(f.unit)}</td>
                  <td class="n"><input class="field-in in-sm" type="number" step="0.5" value="${f.actual_consumed_units || 0}" data-feed="${row.i}:actual_consumed_units" data-fid="act-${row.i}"></td>
                  <td class="n">${fdNum(row.ac)}</td>
                  <td class="n">${fdNum(row.th)}</td>
                  <td class="n" style="color:${row.bad ? 'var(--red)' : 'inherit'}">${row.dv > 0 ? '+' : ''}${fdNum(row.dv)}</td>
                  <td class="n">${row.p == null ? '—' : (row.p > 0 ? '+' : '') + row.p.toFixed(1) + '%'}</td>
                  <td><span class="badge-soft ${acls}">${alab}</span></td>
                  <td class="n">${fdNum(row.annual_actual)}</td>
                  <td class="n">${fdNum(row.annual_theoretical)}</td>
                </tr>`;
              }) : actFeeds.map(f => html`<tr class="static">
                <td><b>${fdFeedName(f)}</b></td><td>${fdUnit(f.unit)}</td>
                <td class="n"><input class="field-in in-sm" type="number" step="0.5" value="${f.actual_consumed_units || 0}" data-feed="${f.idx}:actual_consumed_units" data-fid="act-${f.idx}"></td>
                <td class="n">${fdNum(Number(f.actual_consumed_units || 0) * Number(f.kg_per_unit || 1))}</td>
                <td colspan="6" class="muted">${t('Définissez le début et la fin de la période réelle ci-dessus pour calculer les écarts.')}</td>
              </tr>`)}
            </tbody></table></div>
          `)}
        `;
      } else if (ui.tab === 'report') {
        const rep = fodderReportSections(d);
        tabBody = html`
          <div class="toolbar" dir="${dir}">
            <button type="button" class="btn primary" data-fodder-act="print-report">${t('Imprimer / PDF')}</button>
            <button type="button" class="btn dark" data-fodder-act="copy-report">${t('Copie texte')}</button>
          </div>
          ${raw(rep.html)}
        `;
      } else if (ui.tab === 'estimate') {
        tabBody = estRenderTab(d.estimate, ui);
      }

      return html`
        ${head(t('Planification des fourrages'), ui.tab === 'estimate'
          ? `${t('Estimateur lié à la base')} · ${t('lecture seule')}`
          : `${t('Référence')} ${k.ref_date} → ${k.end_date} · ${k.horizon_days} ${t('jours')}`, html`
          <button type="button" class="btn primary" data-go="#/ration">${t('Optimiser la ration')}</button>
          <button type="button" class="btn" data-fodder-act="seed-herd">${t('Importer du troupeau réel')}</button>
          <button type="button" class="btn" data-fodder-act="seed-demo">${t('Données de démonstration')}</button>
          <button type="button" class="btn ghost" data-fodder-act="reset-defaults">${t('Valeurs par défaut')}</button>
        `)}
        ${(globalThis.FarmLegoBlocks && globalThis.FarmLegoBlocks.renderCowsSectionBar) ? globalThis.FarmLegoBlocks.renderCowsSectionBar('nutrition') : ''}
        ${ui.tab === 'estimate' ? '' : notifBlock}
        ${ui.tab === 'estimate' ? '' : html`
          <dl class="kpi-strip" dir="${dir}" style="margin-bottom:20px">
            <div><dt>${t('Effectif aujourd’hui')}</dt><dd>${fdNum(k.heads_today, 1)}<small>${t('têtes')}</small></dd></div>
            <div><dt>${t('Coût alimentaire sur l’horizon')}</dt><dd>${fdNum(k.total_cost)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Aliments en déficit')}</dt><dd style="color:${k.deficit_count > 0 ? 'var(--red)' : 'var(--green)'}">${fdNum(k.deficit_count)}</dd></div>
            <div><dt>${t('Coût d’achat requis')}</dt><dd>${fdNum(k.buy_cost)}<small>${t('DA')}</small></dd></div>
          </dl>
        `}
        ${ui.tab === 'estimate' ? '' : html`
          <div class="fodder-inline-bar" dir="${dir}">
            <span class="muted grow">${t('Les parcelles fourragères et l’autonomie en matière sèche sont désormais dans Cultures fourragères. Les récoltes qui y sont exportées alimentent l’Entrepôt central et le stock pris en compte dans cette planification.')}</span>
            <button type="button" class="btn primary small" data-go="#/forage">${t('Ouvrir les cultures fourragères')}</button>
          </div>
          <div class="note" dir="${dir}">
            <span class="grow">${t('Les résultats et l’analyse financière (coûts, ventes et marges) ont été déplacés vers Coûts de production → Animaux → Vaches.')}</span>
            <button type="button" class="btn small" data-go="#/costs/cows">${t('Ouvrir l’analyse des coûts')}</button>
          </div>
        `}
        <div class="tabs" dir="${dir}" style="margin-bottom:18px" role="tablist">
          ${TABS.map(([id, lbl]) => html`<button type="button" role="tab" aria-selected="${ui.tab === id ? 'true' : 'false'}" data-fodder-tab="${id}">${lbl}</button>`)}
        </div>
        ${tabBody}
      `;
    },
    bind(root, d) {
      const ui = fdState();
      const estModel = () => (d.estimate ? estResolve(d.estimate, ui) : null);
      const estRefresh = async focusId => {
        GT.saveIndicator('saving');
        try {
          await GT.rerender();
          if (focusId) {
            const el = document.querySelector(`[data-fid="${focusId}"]`);
            if (el) el.focus();
          }
          GT.saveIndicator('saved');
        } catch (error) {
          GT.saveIndicator('error');
          GT.error((error && error.message) || t('Erreur lors de l’opération'));
        }
      };
      const estChange = el => {
        const model = estModel();
        if (!model || !el.dataset) return false;
        let changed = true;
        if (el.dataset.estCfg) {
          const key = el.dataset.estCfg;
          model.cfg[key] = key === 'start' ? el.value : Number(el.value || 0);
        } else if (el.dataset.estHerd) {
          const [idx, field] = el.dataset.estHerd.split(':');
          const row = model.herd[Number(idx)];
          if (!row) return false;
          if (field === 't') {
            row.t = el.value;
            if (row.t === 'Y') { row.n = ''; row.m = ''; }
          } else if (field === 'm') {
            row.m = el.value === '' ? '' : Number(el.value);
          } else {
            row[field] = el.value;
          }
        } else if (el.dataset.estRation) {
          const [stage, code] = el.dataset.estRation.split(':');
          model.rations[stage] = model.rations[stage] || {};
          model.rations[stage][code] = el.value === '' ? 0 : Number(el.value);
        } else if (el.dataset.estPrice) {
          model.prices[el.dataset.estPrice] = el.value === '' ? 0 : Number(el.value);
        } else if (el.dataset.estKg) {
          model.kgs[el.dataset.estKg] = el.value === '' ? 0 : Number(el.value);
        } else {
          changed = false;
        }
        if (!changed) return false;
        model.dirty = true;
        estWrite(model);
        return true;
      };
      const applyResult = async promise => {
        const active = document.activeElement && document.activeElement.getAttribute('data-fid');
        GT.saveIndicator('saving');
        try {
          GT.data = await promise;
          await GT.rerender();
          if (active) {
            const el = document.querySelector(`[data-fid="${active}"]`);
            if (el) el.focus();
          }
          GT.saveIndicator('saved');
        } catch (er) {
          GT.saveIndicator('error');
          GT.error((er && er.message) || t('Erreur lors de l’opération'));
        }
      };

      root.addEventListener('change', e => {
        const el = e.target;
        if (estChange(el)) {
          estRefresh(el.dataset.fid);
          return;
        }
        if (el.dataset.set) {
          const k = el.dataset.set;
          const v = el.type === 'number' ? Number(el.value || 0) : el.value;
          applyResult(call('fodder_save_settings', { [k]: v }));
          return;
        }
        if (el.dataset.ration) {
          const [pIdx, fIdx] = el.dataset.ration.split(':').map(Number);
          applyResult(call('fodder_save_ration', pIdx, fIdx, Number(el.value || 0), null, false));
          return;
        }
        if (el.dataset.limit) {
          const [pIdx, fIdx] = el.dataset.limit.split(':').map(Number);
          const q = (d.state.rations[pIdx] && d.state.rations[pIdx][fIdx]) || 0;
          const lim = el.value === '' ? null : Number(el.value);
          applyResult(call('fodder_save_ration', pIdx, fIdx, q, lim, true));
          return;
        }
        if (el.dataset.feed) {
          const [idx, field] = el.dataset.feed.split(':');
          const row = Object.assign({}, (d.state.feeds || [])[Number(idx)]);
          row[field] = field === 'unit' ? el.value : Number(el.value || 0);
          applyResult(call('fodder_save_feed', row));
          return;
        }
      });

      root.addEventListener('click', async e => {
        const tabBtn = e.target.closest('[data-fodder-tab]');
        if (tabBtn) {
          ui.tab = tabBtn.dataset.fodderTab;
          GT.rerender();
          return;
        }
        const estTabBtn = e.target.closest('[data-est-tab]');
        if (estTabBtn) {
          ui.estTab = estTabBtn.dataset.estTab;
          GT.rerender();
          return;
        }
        const estDaysBtn = e.target.closest('[data-est-days]');
        if (estDaysBtn) {
          const model = estModel();
          if (model) {
            model.cfg.days = Number(estDaysBtn.dataset.estDays);
            model.dirty = true;
            estWrite(model);
            await estRefresh(null);
          }
          return;
        }
        const estAddBtn = e.target.closest('[data-est-add]');
        if (estAddBtn) {
          const model = estModel();
          if (model) {
            model.herd.unshift({ id: '', t: estAddBtn.dataset.estAdd, b: '', d: GT.today(), n: '', m: '', kind: 'local' });
            model.dirty = true;
            estWrite(model);
            await estRefresh(null);
          }
          return;
        }
        const estDelBtn = e.target.closest('[data-est-del]');
        if (estDelBtn) {
          const model = estModel();
          if (model) {
            model.herd.splice(Number(estDelBtn.dataset.estDel), 1);
            model.dirty = true;
            estWrite(model);
            await estRefresh(null);
          }
          return;
        }
        const estPresetBtn = e.target.closest('[data-est-preset]');
        if (estPresetBtn) {
          const model = estModel();
          if (model) {
            const kind = estPresetBtn.dataset.estPreset;
            const source = kind === 'actual' ? EST_RA : kind === 'excel' ? EST_R0 : ((d.estimate && d.estimate.rations) || {});
            model.rations = {};
            EST_STAGES.forEach(([stage]) => { model.rations[stage] = Object.assign({}, source[stage] || {}); });
            model.dirty = true;
            estWrite(model);
            await estRefresh(null);
          }
          return;
        }
        const estSyncBtn = e.target.closest('[data-est-sync]');
        if (estSyncBtn) {
          if (!d.estimate) return;
          const model = estModel();
          if (model && model.dirty) {
            const ok = await GT.confirm(t('Remplacer les modifications locales par les données de la base ?'), { ok: t('Synchroniser') });
            if (!ok) return;
          }
          const fresh = estFromBaseline(d.estimate);
          ui.estModel = fresh;
          ui.estBaseSig = d.estimate.signature;
          estWrite(fresh);
          await estRefresh(null);
          GT.toast(t('Estimateur synchronisé avec la base.'));
          return;
        }
        const disBtn = e.target.closest('[data-fodder-dismiss]');
        if (disBtn) {
          await applyResult(call('fodder_dismiss_alert', disBtn.dataset.fodderDismiss));
          return;
        }
        const more = e.target.closest('[data-more="fodder-alerts"]');
        if (more) {
          const alerts = (d.results && d.results.alerts) || [];
          const listHtml = `<div class="fodder-notif-list" dir="${fdDir()}">${alerts.map(a => {
            const [bcls, blab] = fdAlertBadge(a.l);
            return `<div class="fodder-alert"><span class="badge-soft ${bcls}">${esc(blab)}</span><div class="msg">${esc(a.t)}</div></div>`;
          }).join('')}</div>`;
          GT.openListModal(t('Centre d’alertes ({n})', { n: alerts.length }), listHtml, true);
          return;
        }
        const cowLinkBtn = e.target.closest('[data-cow-link-wh]');
        if (cowLinkBtn) {
          const avail = (d.warehouse_feed_links && d.warehouse_feed_links.available_warehouse_feeds) || [];
          if (!avail.length) {
            GT.alert(t('Aucun aliment disponible'), t('Tous les aliments disponibles de l’entrepôt sont déjà liés, ou ajoutez d’abord un aliment dans Entrepôt & Stocks.'), 'info');
            return;
          }
          GT.form({
            title: t('Lier un aliment de l’entrepôt'),
            values: { warehouse_item_id: avail[0].id, custom_name: '', ration_share_note: '' },
            fields: [
              {
                name: 'warehouse_item_id',
                type: 'choice',
                label: t('Aliment de l’entrepôt central'),
                required: true,
                choices: avail.map(i => ({ value: i.id, label: `${i.name} (${fmt.num(i.quantity, 1)} ${i.unit || 'kg'})` })),
              },
              { name: 'custom_name', label: t('Libellé local pour cette espèce (optionnel)') },
              { name: 'ration_share_note', label: t('Note ration / dosage (optionnel)') },
            ],
            onSubmit: v => call('link_species_feed', 'cows', Number(v.warehouse_item_id), v.custom_name || '', v.ration_share_note || ''),
            done: t('Aliment lié à cette espèce.'),
          });
          return;
        }
        const cowUseBtn = e.target.closest('[data-cow-feed-use]');
        if (cowUseBtn) {
          const whId = Number(cowUseBtn.dataset.cowFeedUse);
          const linkedList = (d.warehouse_feed_links && d.warehouse_feed_links.linked_feeds) || [];
          const chosen = linkedList.find(x => Number(x.warehouse_item_id) === whId);
          GT.form({
            title: t('Nouvelle distribution alimentaire'),
            values: {
              log_date: GT.today(),
              quantity: '',
              unit: (chosen && chosen.unit) || 'kg',
              notes: '',
            },
            fields: [
              { name: 'log_date', type: 'date', label: t('Date'), required: true },
              { name: 'quantity', type: 'number', step: '0.1', label: t('Quantité') + (chosen ? ` (${chosen.display_name || chosen.name})` : ''), required: true },
              { name: 'unit', label: t('Unité') },
              { name: 'notes', type: 'textarea', label: t('Notes') },
            ],
            onSubmit: v => call('save_species_nutrition', {
              animal_type_code: 'cows',
              log_date: v.log_date || GT.today(),
              warehouse_item_id: whId,
              quantity: Number(v.quantity || 0),
              unit: v.unit || 'kg',
              deduct_stock: true,
              notes: v.notes || '',
            }),
            done: t('Distribution enregistrée.'),
          });
          return;
        }
        const cowUnlinkBtn = e.target.closest('[data-cow-feed-unlink]');
        if (cowUnlinkBtn) {
          const linkId = Number(cowUnlinkBtn.dataset.cowFeedUnlink);
          const ok = await GT.confirm(t('Délier cet aliment de cette espèce ? (Le stock central reste intact)'), { ok: t('Délier') });
          if (!ok) return;
          await applyResult(call('unlink_species_feed', 'cows', linkId).then(() => call('fodder_state')));
          GT.toast(t('Aliment délié.'));
          return;
        }
        const actBtn = e.target.closest('[data-fodder-act]');
        if (!actBtn) return;
        const act = actBtn.dataset.fodderAct;
        if (act === 'seed-herd') {
          await applyResult(call('fodder_seed_from_herd'));
          GT.toast(t('Importé depuis le troupeau réel.'));
        } else if (act === 'seed-demo') {
          await applyResult(call('fodder_seed_demo'));
          GT.toast(t('Données de démonstration chargées.'));
        } else if (act === 'reset-defaults') {
          const ok = await GT.confirm(t('Réinitialiser tous les paramètres, rations et stocks fourragers aux valeurs par défaut ?'), { danger: true, ok: t('Réinitialiser') });
          if (!ok) return;
          await applyResult(call('fodder_reset_defaults'));
          GT.toast(t('Réinitialisé aux valeurs par défaut.'));
        } else if (act === 'restore-alerts') {
          await applyResult(call('fodder_restore_alerts'));
          GT.toast(t('Toutes les alertes restaurées.'));
        } else if (act === 'print-report') {
          const rep = fodderReportSections(d);
          const k = (d.results && d.results.kpis) || {};
          const sub = `${t('Date de référence :')} ${k.ref_date || ''} · ${t('Horizon de prévision :')} ${fdNum(k.horizon_days)} ${t('jours')} (${t('au')} ${k.end_date || ''})`;
          const bodyHtml = String(rep.html || '').replace(/<h2>[\s\S]*?<\/h2>\s*<p class="muted">[\s\S]*?<\/p>/i, '');
          GT.printDoc(t('Rapport complet de planification des fourrages et du troupeau'), sub, bodyHtml, true);
        } else if (act === 'copy-report') {
          const rep = fodderReportSections(d);
          try {
            if (navigator.clipboard && navigator.clipboard.writeText) {
              await navigator.clipboard.writeText(rep.text);
            } else {
              const ta = document.createElement('textarea');
              ta.value = rep.text; ta.style.position = 'fixed'; ta.style.opacity = '0';
              document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
            }
            GT.toast(t('Copié dans le presse-papiers.'));
          } catch (er) { GT.toast(er.message || t('Impossible de copier'), { error: true }); }
        }
      });
    },
  };

})();
