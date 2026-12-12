/* Sous-pages détaillées de Gestion financière :
 * #/finance/cows, #/finance/livestock, #/finance/crops,
 * #/finance/operations, #/finance/energy.
 */
(function () {
  'use strict';
  const { html, raw, t, fmt, section, panel, moreBtn, icon } = PageCommon;
  const fm = () => globalThis.FarmSections.Farm.FinancialManagement;
  const fmApi = () => fm().api;

  function catText(row) {
    if (!row) return '—';
    if (row.category === 'custom' && row.custom_category) return row.custom_category;
    const sub = row.subcategory;
    const subMap = {
      solar: 'Énergie solaire',
      fuel: 'Carburant / Pétrole',
      petroleum: 'Carburant / Pétrole',
      electricity: 'Électricité',
      water: 'Eau',
      seeds: 'Semences',
      fertilizer: 'Engrais',
      compost: 'Compost / Engrais organique',
      organic_fertilizer: 'Engrais organique / Fumier',
      organic_waste: 'Fumier / Déchets organiques',
      phytosanitary: 'Phytosanitaire',
      irrigation: 'Irrigation',
      harvest: 'Récolte',
      milk: 'Vente de lait',
      meat: 'Vente de viande',
      live_production: 'Animaux vivants',
      crop_sale: 'Vente culture',
      wages: 'Salaires / Main-d’œuvre',
      maintenance: 'Maintenance',
      equipment: 'Équipement',
      overhead: 'Frais généraux',
    };
    if (sub && subMap[sub]) return t(subMap[sub]);
    const catMap = {
      milk_sale: 'Vente de lait',
      meat_sale: 'Vente de viande',
      animal_sale: 'Vente d’animaux vivants',
      live_animal_sale: 'Vente d’animaux vivants',
      fertilizer_sale: 'Vente d’engrais organique',
      crop_sale: 'Vente culture',
      feed: 'Alimentation',
      vet: 'Vétérinaire',
      insemination: 'Insémination',
      labor: 'Main-d’œuvre',
      energy: 'Énergie / Eau',
      bedding: 'Litière',
      seeds: 'Semences',
      inputs: 'Intrants agricoles',
      maintenance: 'Maintenance & équipement',
      custom: 'Coût personnalisé',
      other: 'Autre',
    };
    return t(catMap[row.category] || row.category || 'Autre');
  }

  function natureBadge(txType) {
    return txType === 'income'
      ? html`<span class="badge-soft ok">${t('Recette')}</span>`
      : html`<span class="badge-soft warn">${t('Dépense')}</span>`;
  }

  function statusTag(row) {
    if (row.source_table === 'transactions' || !row.payment_status) return t('Payé');
    if (row.is_overdue) return html`<span class="fm-status is-overdue">${t('En retard')}</span>`;
    const map = {
      paid: ['is-paid', 'Payé'],
      pending: ['is-pending', 'En attente'],
      unpaid: ['is-unpaid', 'Non payé'],
      partial: ['is-pending', 'Partiel'],
    };
    const [cls, lbl] = map[row.payment_status] || ['is-paid', 'Payé'];
    const partialInfo = (row.payment_status === 'partial' && Number(row.paid_amount || 0) > 0)
      ? ` (${fmt.int(row.paid_amount)} / ${fmt.int(row.amount)})`
      : '';
    return html`<span class="fm-status ${cls}">${t(lbl)}${partialInfo}</span>`;
  }

  function subHeader(title, subtitle, opts) {
    const o = opts || {};
    return html`<div class="fm-subhead">
      <div class="fm-subhead-copy">
        <button type="button" class="btn small ghost fm-back-btn" data-go="#/finance"><span>${t('Tableau financier')}</span></button>
        <div>
          <h2 class="fm-subhead-title">${title}</h2>
          <p class="muted fm-subhead-sub">${subtitle}</p>
        </div>
      </div>
      <div class="fm-subhead-acts">
        ${o.extraBtns || ''}
        <button type="button" class="btn small primary fm-subhead-cta" data-open-cost-drawer
          data-preset-domain="${o.domain || 'livestock'}"
          data-preset-scope="${o.scope || 'species'}"
          data-preset-species="${o.species || ''}"
          data-preset-crop="${o.crop || ''}"
          data-preset-category="${o.category || ''}"
          data-preset-subcategory="${o.subcategory || ''}">
          ${icon('plus')}<span>${o.addLabel || t('Ajouter un coût')}</span>
        </button>
      </div>
    </div>`;
  }

  function renderEntriesTable(title, rows, emptyMsg) {
    return section(title, rows.length ? html`
      <div class="table-wrap"><table class="t"><thead><tr>
        <th>${t('Date')}</th><th>${t('Nature')}</th><th>${t('Libellé / Catégorie')}</th><th>${t('Détail')}</th><th>${t('Paiement')}</th><th class="n">${t('Montant (DA)')}</th>
      </tr></thead><tbody>
        ${rows.slice(0, 60).map(r => html`<tr class="static">
          <td>${fmt.date(r.entry_date || r.date || r.day)}</td>
          <td>${natureBadge(r.tx_type)}</td>
          <td><b>${r.title || catText(r)}</b>${r.title ? html`<span class="muted"> · ${catText(r)}</span>` : ''}</td>
          <td class="muted">${r.description || r.notes || '—'}</td>
          <td>${statusTag(r)}</td>
          <td class="n num" style="color:${r.tx_type === 'income' ? 'var(--green)' : 'inherit'};font-weight:700">${r.tx_type === 'income' ? '+' : ''}${fmt.int(r.amount)}</td>
        </tr>`)}
      </tbody></table></div>
    ` : GT.empty(t('Aucune écriture'), emptyMsg || t('Aucun enregistrement sur la période sélectionnée.')));
  }

  function renderCows(d) {
    const cs = d.cows_summary || {};
    const cash = d.cash_summary || {};
    const margins = d.margins || [];
    const payments = d.payments || [];
    const rows = cs.rows || [];

    const totalRev = cs.total_revenue != null ? cs.total_revenue : (cash.milk_recognized || 0);
    const totalExp = cs.total_expenses != null ? cs.total_expenses : 0;
    const net = cs.profit != null ? cs.profit : (totalRev - totalExp);

    const catSegs = [
      { label: t('Alimentation'), value: cs.feed_cost || 0, color: '#2F6F4E', displayValue: fmt.int(cs.feed_cost || 0) + ' ' + t('DA') },
      { label: t('Vétérinaire'), value: cs.vet_cost || 0, color: '#c45143', displayValue: fmt.int(cs.vet_cost || 0) + ' ' + t('DA') },
      { label: t('Insémination'), value: cs.insemination_cost || 0, color: '#2c74a7', displayValue: fmt.int(cs.insemination_cost || 0) + ' ' + t('DA') },
      { label: t('Litière & Autres'), value: (cs.bedding_cost || 0) + (cs.other_cost || 0), color: '#d98a1e', displayValue: fmt.int((cs.bedding_cost || 0) + (cs.other_cost || 0)) + ' ' + t('DA') },
    ];

    const payByMonth = {};
    payments.forEach(p => {
      const m = String(p.day || '').slice(0, 7) || '—';
      if (!payByMonth[m]) payByMonth[m] = { est: 0, paid: 0 };
      payByMonth[m].est += Number(p.estimated != null ? p.estimated : (Number(p.liters || 0) * Number(p.price_per_liter || 0)));
      payByMonth[m].paid += Number(p.amount_paid || 0);
    });
    const payBars = Object.keys(payByMonth).sort().slice(-8).map(m => ({
      label: m,
      values: [Math.round(payByMonth[m].est), Math.round(payByMonth[m].paid)],
    }));

    return html`
      ${subHeader(
        t('Finances — Vaches & Lait'),
        t('Paiements du centre laitier (estimé, encaissé, reste dû), coûts d’élevage et marge par vache.'),
        {
          domain: 'livestock',
          scope: 'species',
          species: 'cows',
          extraBtns: html`<button type="button" class="btn small ghost" data-go="#/fodder">${t('Planification fourrages')}</button>`,
        }
      )}

      <dl class="kpi-strip four">
        <div>
          <dt>${t('Revenus vaches (Lait + Ventes)')}</dt>
          <dd class="num">${fmt.int(totalRev)}<small>${t('DA')}</small></dd>
        </div>
        <div>
          <dt>${t('Coûts vaches')}</dt>
          <dd class="num">${fmt.int(totalExp)}<small>${t('DA')}</small></dd>
        </div>
        <div>
          <dt>${t('Marge nette vaches')}</dt>
          <dd class="num" style="color:${net < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(net)}<small>${t('DA')}</small></dd>
        </div>
        <div>
          <dt>${t('Lait encaissé / Reste dû')}</dt>
          <dd class="num">${fmt.int(cash.milk_paid || 0)}<small>${t('DA')} · ${t('Dû')} ${fmt.int(cash.milk_unpaid || 0)}</small></dd>
        </div>
      </dl>

      <div class="fm-charts-grid">
        ${panel(t('Répartition des coûts vaches'), raw(Charts.donut({
          segments: catSegs,
          centerValue: fmt.int(totalExp),
          centerLabel: t('DA'),
          label: t('Répartition des coûts vaches'),
        })), { aside: `${fmt.num(cs.cost_per_liter || 0, 2)} ${t('DA')}/L` })}

        ${panel(t('Lait : Estimé vs Encaissé'), payBars.length ? raw(Charts.bars({
          items: payBars,
          mode: 'grouped',
          colors: ['#94a3b8', '#2F6F4E'],
          seriesLabels: [t('Estimé'), t('Encaissé')],
          yFmt: v => fmt.int(v),
          height: 210,
          label: t('Lait : Estimé vs Encaissé'),
        })) : GT.empty(t('Aucun paiement laitier'), t('Saisissez les livraisons du centre laitier pour comparer estimé et encaissé.')), {
          aside: `${fmt.num(cash.milk_payment_rate_pct || 0, 1)}%`,
        })}
      </div>

      ${margins.length ? (() => {
        const ms = cs.margins_summary || d.cow_margins_summary || {};
        const hasAlloc = Number(ms.total_allocated_herd_cost || 0) > 0;
        const hasYoung = Number(ms.youngstock_cost || 0) > 0;
        const hasCross = Number(cs.cross_domain_expenses || 0) > 0;
        return section(t('Marge par vache'), html`
          ${(hasAlloc || hasYoung || hasCross) ? html`<p class="note" style="margin-top:0">
            ${t('Coûts directs')} : <b>${fmt.int(ms.total_direct_cost || 0)} ${t('DA')}</b>
            ${hasAlloc ? html` · ${t('Coûts troupeau alloués')} : <b>${fmt.int(ms.total_allocated_herd_cost || 0)} ${t('DA')}</b> (${fmt.int(ms.allocated_cost_per_cow || 0)} ${t('DA')}/${t('vache')})` : ''}
            ${hasYoung ? html` · ${t('Jeunes bovins (génisses/veaux)')} : <b>${fmt.int(ms.youngstock_cost || 0)} ${t('DA')}</b>` : ''}
            ${hasCross ? html` · ${t('Dont charges énergie/opérations affectées aux vaches')} : <b>${fmt.int(cs.cross_domain_expenses || 0)} ${t('DA')}</b>` : ''}
          </p>` : ''}
          <div class="table-wrap"><table class="t"><thead><tr>
            <th>${t('Vache')}</th><th class="n">${t('Litres')}</th><th class="n">${t('Recette')}</th>${hasAlloc ? html`<th class="n">${t('Coût direct')}</th><th class="n">${t('Troupeau')}</th>` : ''}<th class="n">${t('Coût')}</th><th class="n">${t('Marge')}</th>
          </tr></thead><tbody>
            ${margins.slice().sort((a, b) => b.margin - a.margin).slice(0, 12).map(m => html`<tr class="static">
              <td><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${m.id}">${m.number}</a></td>
              <td class="n num">${fmt.num(m.liters)}</td>
              <td class="n num" title="${t('Lait')}: ${fmt.int(m.milk_revenue != null ? m.milk_revenue : m.revenue)} · ${t('Ventes / autres')}: ${fmt.int(m.other_revenue || 0)}">${fmt.int(m.revenue)}</td>
              ${hasAlloc ? html`<td class="n num">${fmt.int(m.direct_cost || 0)}</td><td class="n num">${fmt.int(m.allocated_cost || 0)}</td>` : ''}
              <td class="n num">${fmt.int(m.cost)}</td>
              <td class="n num" style="color:${m.margin < 0 ? 'var(--red)' : 'var(--green)'};font-weight:700">${fmt.int(m.margin)}</td>
            </tr>`)}
          </tbody></table></div>
          ${margins.length > 12 ? html`<div class="toolbar">${moreBtn('fin-margins', margins.length, 12)}</div>` : ''}
        `, `${margins.length}`);
      })() : ''}

      ${renderEntriesTable(t('Opérations & coûts vaches'), rows, t('Aucune écriture financière enregistrée pour les vaches.'))}
    `;
  }

  function renderLivestock(d) {
    const ls = d.livestock_summary || {};
    const speciesList = fmApi().enabledSpecies();
    const an = d.animalAnalytics || {};
    const rawBuckets = ls.by_species || (an.by_bucket || []).filter(b => b.scope === 'species');
    const byCode = {};
    rawBuckets.forEach(b => { byCode[b.code] = b; });
    speciesList.forEach(s => {
      if (!byCode[s.code]) byCode[s.code] = { key: 'species:' + s.code, scope: 'species', code: s.code, revenue: 0, expenses: 0, profit: 0, margin_pct: 0 };
    });
    const buckets = Object.values(byCode);
    const spLabel = code => {
      const sp = speciesList.find(s => s.code === code);
      return sp ? fmApi().speciesLabel(sp) : t(code);
    };

    const barItems = buckets.map(b => ({
      label: spLabel(b.code),
      values: [Math.round(b.revenue || 0), Math.round(b.expenses || 0)],
    }));
    const palette = ['#2F6F4E', '#2c74a7', '#d98a1e', '#8b5cf6', '#0d9488'];
    const donutSegs = buckets.map((b, i) => ({
      label: spLabel(b.code),
      value: Number(b.expenses || 0),
      color: palette[i % palette.length],
      displayValue: fmt.int(b.expenses || 0) + ' ' + t('DA'),
      route: '#/costs/' + b.code,
    }));

    return html`
      ${subHeader(
        t('Finances — Élevage & Espèces'),
        t('Recettes, dépenses et marges consolidées par espèce animale sans double comptage.'),
        { domain: 'livestock', scope: 'species', species: (speciesList[0] && speciesList[0].code) || 'cows' }
      )}

      <dl class="kpi-strip four">
        <div><dt>${t('Recettes élevage')}</dt><dd class="num">${fmt.int(ls.revenue || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Dépenses élevage')}</dt><dd class="num">${fmt.int(ls.expenses || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Marge élevage')}</dt><dd class="num" style="color:${(ls.profit || 0) < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(ls.profit || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Espèces suivies')}</dt><dd class="num">${buckets.length}</dd></div>
      </dl>

      <div class="fm-charts-grid">
        ${panel(t('Recettes vs Dépenses par espèce'), barItems.length ? raw(Charts.bars({
          items: barItems,
          mode: 'grouped',
          colors: ['#2F6F4E', '#c45143'],
          seriesLabels: [t('Recettes'), t('Dépenses')],
          yFmt: v => fmt.int(v),
          height: 220,
          label: t('Recettes vs Dépenses par espèce'),
        })) : GT.empty(t('Aucune donnée'), t('Aucune espèce active.'))) }

        ${panel(t('Part des coûts par espèce'), raw(Charts.donut({
          segments: donutSegs,
          centerValue: fmt.int(ls.expenses || 0),
          centerLabel: t('DA'),
          label: t('Part des coûts par espèce'),
        })))}
      </div>

      ${section(t('Tableau comparatif par espèce'), html`
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('Espèce')}</th><th class="n">${t('Recettes')}</th><th class="n">${t('Dépenses')}</th><th class="n">${t('Marge')}</th><th class="n">${t('Marge %')}</th><th></th>
        </tr></thead><tbody>
          ${buckets.map(b => html`<tr class="static">
            <td><b>${spLabel(b.code)}</b></td>
            <td class="n num">${fmt.int(b.revenue)}</td>
            <td class="n num">${fmt.int(b.expenses)}</td>
            <td class="n num" style="color:${b.profit < 0 ? 'var(--red)' : 'var(--green)'};font-weight:700">${fmt.int(b.profit)}</td>
            <td class="n num">${fmt.num(b.margin_pct || 0, 1)}%</td>
            <td class="n"><div class="row-actions">
              <button type="button" class="btn small ghost" data-go="#/costs/${b.code}">${t('Détail')}</button>
              <button type="button" class="btn small ghost" data-go="#/species/${b.code}/nutrition">${t('Aliments')}</button>
            </div></td>
          </tr>`)}
        </tbody></table></div>
      `)}

      ${renderEntriesTable(t('Écritures d’élevage'), ls.rows || [], t('Aucune opération d’élevage sur cette période.'))}
    `;
  }

  function renderCrops(d) {
    const cs = d.crops_summary || {};
    const cropsList = fmApi().enabledCrops();
    const cropName = code => {
      const hit = cropsList.find(c => c.code === code);
      return hit ? fmApi().speciesLabel(hit) : t(code);
    };
    const buckets = cs.by_crop || [];

    const segs = [
      { label: t('Semences'), value: cs.seeds_cost || 0, color: '#2F6F4E', displayValue: fmt.int(cs.seeds_cost || 0) + ' ' + t('DA') },
      { label: t('Intrants (Engrais / Phyto / Irrigation)'), value: cs.inputs_cost || 0, color: '#2c74a7', displayValue: fmt.int(cs.inputs_cost || 0) + ' ' + t('DA') },
      { label: t('Autres coûts cultures'), value: cs.care_harvest_cost || 0, color: '#d98a1e', displayValue: fmt.int(cs.care_harvest_cost || 0) + ' ' + t('DA') },
    ];
    const cropBars = buckets.map(b => ({
      label: cropName(b.code),
      values: [Math.round(b.revenue || 0), Math.round(b.expenses || 0)],
    }));

    return html`
      ${subHeader(
        t('Finances — Cultures & Semences'),
        t('Semences, engrais, traitements phytosanitaires, irrigation et ventes par culture.'),
        { domain: 'crops', scope: 'crop', category: 'seeds', subcategory: 'seeds', addLabel: t('Ajouter coût culture / semences') }
      )}

      <dl class="kpi-strip four">
        <div><dt>${t('Semences')}</dt><dd class="num">${fmt.int(cs.seeds_cost || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Intrants agricoles')}</dt><dd class="num">${fmt.int(cs.inputs_cost || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Dépenses cultures')}</dt><dd class="num">${fmt.int(cs.expenses || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Recettes / Marge cultures')}</dt><dd class="num" style="color:${(cs.profit || 0) < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(cs.revenue || 0)}<small>${t('DA')} · ${t('Marge')} ${fmt.int(cs.profit || 0)}</small></dd></div>
      </dl>

      <div class="fm-charts-grid">
        ${panel(t('Structure des coûts cultures'), raw(Charts.donut({
          segments: segs,
          centerValue: fmt.int(cs.expenses || 0),
          centerLabel: t('DA'),
          label: t('Structure des coûts cultures'),
        })))}

        ${panel(t('Recettes vs Dépenses par culture'), cropBars.length ? raw(Charts.bars({
          items: cropBars,
          mode: 'grouped',
          colors: ['#2F6F4E', '#c45143'],
          seriesLabels: [t('Recettes'), t('Dépenses')],
          yFmt: v => fmt.int(v),
          height: 210,
          label: t('Recettes vs Dépenses par culture'),
        })) : GT.empty(t('Aucune culture ventilée'), t('Enregistrez un coût ou une vente associée à une culture.')))}
      </div>

      ${buckets.length ? section(t('Détail par culture'), html`
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('Culture')}</th><th class="n">${t('Recettes')}</th><th class="n">${t('Dépenses')}</th><th class="n">${t('Marge')}</th><th class="n">${t('Marge %')}</th><th></th>
        </tr></thead><tbody>
          ${buckets.map(b => html`<tr class="static">
            <td><b>${cropName(b.code)}</b></td>
            <td class="n num">${fmt.int(b.revenue)}</td>
            <td class="n num">${fmt.int(b.expenses)}</td>
            <td class="n num" style="color:${b.profit < 0 ? 'var(--red)' : 'var(--green)'};font-weight:700">${fmt.int(b.profit)}</td>
            <td class="n num">${fmt.num(b.margin_pct || 0, 1)}%</td>
            <td class="n"><button type="button" class="btn small ghost" data-go="#/crop/${b.code}">${t('Ouvrir la culture')}</button></td>
          </tr>`)}
        </tbody></table></div>
      `) : ''}

      ${renderEntriesTable(t('Dépenses & recettes cultures'), cs.rows || [], t('Aucun coût ni recette enregistré pour les cultures.'))}
    `;
  }

  function renderOperations(d) {
    const op = d.operations_summary || {};
    const pers = op.personnel_indicative || {};
    const segs = [
      { label: t('Main-d’œuvre'), value: op.labor_cost || 0, color: '#2c74a7', displayValue: fmt.int(op.labor_cost || 0) + ' ' + t('DA') },
      { label: t('Maintenance & Équipement'), value: op.maintenance_cost || 0, color: '#d98a1e', displayValue: fmt.int(op.maintenance_cost || 0) + ' ' + t('DA') },
      { label: t('Frais généraux'), value: op.overhead_cost || 0, color: '#64748b', displayValue: fmt.int(op.overhead_cost || 0) + ' ' + t('DA') },
    ];

    return html`
      ${subHeader(
        t('Finances — Main-d’œuvre & Opérations'),
        t('Salaires enregistrés, maintenance du matériel et frais généraux d’exploitation.'),
        {
          domain: 'operations',
          scope: 'overhead',
          category: 'labor',
          subcategory: 'wages',
          extraBtns: html`<button type="button" class="btn small ghost" data-go="#/personnel">${t('Ouvrir Personnel')}</button>`,
        }
      )}

      <dl class="kpi-strip four">
        <div><dt>${t('Main-d’œuvre')}</dt><dd class="num">${fmt.int(op.labor_cost || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Maintenance & Équipement')}</dt><dd class="num">${fmt.int(op.maintenance_cost || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Frais généraux')}</dt><dd class="num">${fmt.int(op.overhead_cost || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Effectif actif (indicatif)')}</dt><dd class="num">${fmt.int(pers.active_count || 0)}<small>${fmt.int(pers.daily_payroll || 0)} ${t('DA')}/j</small></dd></div>
      </dl>

      <div class="fm-charts-grid">
        ${panel(t('Répartition des coûts opérationnels'), raw(Charts.donut({
          segments: segs,
          centerValue: fmt.int(op.expenses || 0),
          centerLabel: t('DA'),
          label: t('Répartition des coûts opérationnels'),
        })))}

        ${panel(t('Contexte Personnel (indicatif, non additionné)'), html`
          <dl class="kpi-strip three" style="margin-bottom:10px">
            <div><dt>${t('Personnel actif')}</dt><dd class="num">${fmt.int(pers.active_count || 0)}</dd></div>
            <div><dt>${t('Masse salariale / jour')}</dt><dd class="num">${fmt.int(pers.daily_payroll || 0)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Estimation / 30 jours')}</dt><dd class="num">${fmt.int(pers.monthly_estimate || 0)}<small>${t('DA')}</small></dd></div>
          </dl>
          <p class="note">${t('Ces montants proviennent de la fiche Personnel à titre estimatif. Seules les dépenses enregistrées dans le journal sont incluses dans le résultat financier.')}</p>
        `)}
      </div>

      ${renderEntriesTable(t('Opérations & coûts généraux'), op.rows || [], t('Aucune dépense de main-d’œuvre ou frais généraux enregistrée.'))}
    `;
  }

  function renderEnergy(d) {
    const en = d.energy_summary || {};
    const monthly = en.monthly || [];
    const ptsSolar = monthly.map((m, i) => ({ x: i, y: Number(m.solar || 0), tip: `${m.month} · ${t('Énergie solaire')}: ${fmt.int(m.solar)} ${t('DA')}` }));
    const ptsFuel = monthly.map((m, i) => ({ x: i, y: Number(m.fuel || 0), tip: `${m.month} · ${t('Carburant / Pétrole')}: ${fmt.int(m.fuel)} ${t('DA')}` }));
    const ptsOther = monthly.map((m, i) => ({ x: i, y: Number(m.other || 0), tip: `${m.month} · ${t('Électricité / Eau')}: ${fmt.int(m.other)} ${t('DA')}` }));
    const xLabels = monthly.map((m, i) => ({ x: i, label: m.month }));

    const segs = [
      { label: t('Énergie solaire'), value: en.solar || 0, color: '#d98a1e', displayValue: fmt.int(en.solar || 0) + ' ' + t('DA') },
      { label: t('Carburant / Pétrole'), value: en.fuel || 0, color: '#c45143', displayValue: fmt.int(en.fuel || 0) + ' ' + t('DA') },
      { label: t('Électricité / Eau'), value: en.other || 0, color: '#2c74a7', displayValue: fmt.int(en.other || 0) + ' ' + t('DA') },
    ];

    return html`
      ${subHeader(
        t('Finances — Énergie (Solaire & Carburant)'),
        t('Suivi mensuel et comparaison entre énergie solaire, carburant/pétrole et électricité/eau.'),
        {
          domain: 'energy',
          scope: 'overhead',
          category: 'energy',
          subcategory: 'solar',
          addLabel: t('Ajouter coût solaire'),
          extraBtns: html`<button type="button" class="btn small" data-open-cost-drawer data-preset-domain="energy" data-preset-scope="overhead" data-preset-category="energy" data-preset-subcategory="fuel">${t('+ Carburant / Pétrole')}</button>`,
        }
      )}

      <dl class="kpi-strip four">
        <div><dt>${t('Total Énergie')}</dt><dd class="num">${fmt.int(en.total || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Énergie solaire')}</dt><dd class="num" style="color:var(--orange)">${fmt.int(en.solar || 0)}<small>${t('DA')} · ${fmt.num(en.solar_pct || 0, 1)}%</small></dd></div>
        <div><dt>${t('Carburant / Pétrole')}</dt><dd class="num" style="color:var(--red)">${fmt.int(en.fuel || 0)}<small>${t('DA')} · ${fmt.num(en.fuel_pct || 0, 1)}%</small></dd></div>
        <div><dt>${t('Électricité / Eau')}</dt><dd class="num">${fmt.int(en.other || 0)}<small>${t('DA')} · ${fmt.num(en.other_pct || 0, 1)}%</small></dd></div>
      </dl>

      <div class="fm-charts-grid">
        ${panel(t('Courbe mensuelle : Solaire vs Carburant'), html`
          ${monthly.length ? html`
            ${raw(Charts.line({
              series: [
                { label: t('Énergie solaire'), color: '#d98a1e', points: ptsSolar },
                { label: t('Carburant / Pétrole'), color: '#c45143', points: ptsFuel },
                { label: t('Électricité / Eau'), color: '#2c74a7', points: ptsOther },
              ],
              xLabels,
              smooth: true,
              markers: true,
              yFmt: v => fmt.int(v),
              height: 225,
              label: t('Courbe mensuelle : Solaire vs Carburant'),
            }))}
            <div class="fm-chart-legend">
              <span><i style="background:#d98a1e"></i>${t('Énergie solaire')}</span>
              <span><i style="background:#c45143"></i>${t('Carburant / Pétrole')}</span>
              <span><i style="background:#2c74a7"></i>${t('Électricité / Eau')}</span>
            </div>
          ` : GT.empty(t('Aucune donnée énergétique'), t('Ajoutez un coût solaire ou carburant pour tracer la courbe.'))}
        `)}

        ${panel(t('Répartition Énergie'), raw(Charts.donut({
          segments: segs,
          centerValue: fmt.int(en.total || 0),
          centerLabel: t('DA'),
          label: t('Répartition Énergie'),
        })))}
      </div>

      ${monthly.length ? section(t('Comparaison mensuelle Énergie'), html`
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('Mois')}</th><th class="n">${t('Énergie solaire')}</th><th class="n">${t('Carburant / Pétrole')}</th><th class="n">${t('Électricité / Eau')}</th><th class="n">${t('Total')}</th>
        </tr></thead><tbody>
          ${monthly.slice().reverse().map(m => html`<tr class="static">
            <td><b>${m.month}</b></td>
            <td class="n num">${fmt.int(m.solar)}</td>
            <td class="n num">${fmt.int(m.fuel)}</td>
            <td class="n num">${fmt.int(m.other)}</td>
            <td class="n num" style="font-weight:700">${fmt.int(m.total)}</td>
          </tr>`)}
        </tbody></table></div>
      `) : ''}

      ${renderEntriesTable(t('Dépenses énergie enregistrées'), en.rows || [], t('Aucune dépense d’énergie enregistrée sur cette période.'))}
    `;
  }

  fm().subpages = {
    render(subpage, d) {
      if (subpage === 'cows') return renderCows(d);
      if (subpage === 'livestock') return renderLivestock(d);
      if (subpage === 'crops') return renderCrops(d);
      if (subpage === 'operations') return renderOperations(d);
      if (subpage === 'energy') return renderEnergy(d);
      return null;
    },
    catText,
    statusTag,
  };
})();
