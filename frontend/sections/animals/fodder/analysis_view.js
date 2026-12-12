/* Vue d'analyse économique & technique Fourrages (reprise par Coûts de production → Vaches).
 * Chargé avant sections/animals/fodder.js ; expose globalThis.FarmSections.Animals.FodderAnalysis.
 */
(function () {
  'use strict';
  const { html, t, section, panel, fdDir, fdNum, fdCatLabel, fdStatusBadge } = PageCommon;

  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});

  function renderAnalysisView(d) {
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
  }

  Animals.FodderAnalysis = {
    renderAnalysisView,
  };
})();
