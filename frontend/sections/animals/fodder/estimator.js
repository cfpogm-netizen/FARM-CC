/* Estimateur local des besoins du troupeau pour la page Fourrages.
 * Chargé avant sections/animals/fodder.js ; expose globalThis.FarmSections.Animals.FodderEstimator.
 */
(function () {
  'use strict';
  const { html, raw, esc, t, section, fdDir, fdNum, fdFeedName, fdUnit } = PageCommon;

  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});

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

  const handleEstChange = (el, model) => {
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

  Animals.FodderEstimator = {
    EST_KEY,
    EST_DAY,
    EST_STAGES,
    EST_HERD_TYPES,
    EST_R0,
    EST_RA,
    estDay,
    estIso,
    estToday,
    estQtyUnit,
    estRead,
    estWrite,
    estFromBaseline,
    estResolve,
    estStageOf,
    estCompute,
    estProjectionHtml,
    estHerdHtml,
    estRationsHtml,
    estRenderTab,
    handleEstChange,
  };
})();
