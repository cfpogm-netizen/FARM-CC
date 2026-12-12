/* Shell unifié Gestion financière (#/finance, #/costs, #/financial-management). */
(function () {
  'use strict';
  const {
    html, raw, esc, t, fmt, $, icon, P,
    head, section, panel, moreBtn, recordForm, exportRecords, importCsv, COST_LABEL,
  } = PageCommon;
  const fm = () => globalThis.FarmSections.Farm.FinancialManagement;
  const fmApi = () => fm().api;

  function specLabel(item, fallback) {
    if (!item) return t(fallback || '');
    return I18N.lang === 'ar'
      ? (item.label_ar || item.label_fr || t(fallback || ''))
      : (item.label_fr || item.label_ar || t(fallback || ''));
  }

  function catLabel(k) {
    const map = Object.assign({
      milk_sale: 'Vente de lait',
      animal_sale: 'Vente animal',
      crop_sale: 'Vente culture',
      feed: 'Alimentation',
      vet: 'Vétérinaire',
      insemination: 'Insémination',
      labor: 'Main-d’œuvre',
      energy: 'Énergie / Eau',
      bedding: 'Litière',
      supplement: 'Supplément',
      medicine: 'Médicament / Véto',
      equipment: 'Équipement',
      other: 'Autre',
    }, COST_LABEL || {});
    return map[k] || k;
  }

  function natureBadge(txType) {
    return txType === 'income'
      ? html`<span class="badge-soft ok">${t('Recette')}</span>`
      : html`<span class="badge-soft warn">${t('Dépense')}</span>`;
  }

  function bucketLabel(b, d) {
    const spList = ((d.catalog && d.catalog.animal_types) || fmApi().enabledSpecies());
    const crList = ((d.catalog && d.catalog.crop_types) || fmApi().enabledCrops());
    if (b.scope === 'overhead') return t('Frais généraux');
    if (b.scope === 'crop') {
      const cr = crList.find(c => c.code === b.code);
      return cr ? fmApi().speciesLabel(cr) : t(b.code);
    }
    const sp = spList.find(s => s.code === b.code);
    return sp ? fmApi().speciesLabel(sp) : t(b.code);
  }

  function bucketJumpTarget(b) {
    if (b.scope === 'overhead') return '#/costs/overhead';
    if (b.scope === 'crop') return '#/costs/crop';
    return '#/costs/' + (b.code || 'general');
  }

  function rowScopeLabel(row, d) {
    const spList = ((d.catalog && d.catalog.animal_types) || fmApi().enabledSpecies());
    const crList = ((d.catalog && d.catalog.crop_types) || fmApi().enabledCrops());
    const sc = row.scope || 'species';
    if (row.animal_type_code) {
      const sp = spList.find(s => s.code === row.animal_type_code);
      return sp ? fmApi().speciesLabel(sp) : t(row.animal_type_code);
    }
    if (row.crop_type_code) {
      const cr = crList.find(c => c.code === row.crop_type_code);
      return cr ? fmApi().speciesLabel(cr) : row.crop_type_code;
    }
    return t(sc === 'crop' ? 'Cultures' : sc === 'overhead' ? 'Frais généraux' : 'Animaux');
  }

  function animalCellLabel(x) {
    if (x.animal_type === 'herd' || x.animal_number === 'Troupeau' || x.animal_number === 'القطيع') {
      return t('Troupeau');
    }
    return x.animal_number || '—';
  }

  function renderMainTabs(d, mainTab) {
    const api = fmApi();
    const tabs = (d.uiSpec && d.uiSpec.main_tabs) || api.DEFAULT_UI_SPEC.main_tabs;
    return html`<div class="tabs" role="tablist" style="margin-bottom:14px">
      ${tabs.map(tb => html`<button type="button" role="tab" aria-selected="${mainTab === tb.id ? 'true' : 'false'}" data-fm-tab="${tb.id}">${specLabel(tb, tb.id)}</button>`)}
    </div>`;
  }

  function renderFilterBar(d, mainTab) {
    const api = fmApi();
    const presets = (d.uiSpec && d.uiSpec.period_presets) || api.DEFAULT_UI_SPEC.period_presets;
    const preset = d.periodPreset || 'all';
    const sc = d.scope || 'all';
    const catSp = (d.catalog && d.catalog.animal_types) || api.enabledSpecies();
    const catCr = (d.catalog && d.catalog.crop_types) || api.enabledCrops();
    const spLabel = api.speciesLabel;
    const showScopeSelect = mainTab !== 'production';
    const hasCustomFilter = Boolean(d.dateFrom || d.dateTo || preset !== 'all' || (showScopeSelect && sc !== 'all'));

    return html`<div class="dash-filter-bar">
      <div class="fld-inline">
        <label for="fin-period">${t('Période')}</label>
        <select id="fin-period" class="field-in">
          ${presets.map(p => html`<option value="${p.id}" ${preset === String(p.id) ? raw('selected') : ''}>${specLabel(p, p.id)}</option>`)}
          ${preset === 'custom' ? html`<option value="custom" selected>${t('Période personnalisée')}</option>` : ''}
        </select>
      </div>
      ${showScopeSelect ? html`<div class="fld-inline">
        <label for="fin-scope">${t('Périmètre')}</label>
        <select id="fin-scope" class="field-in">
          <option value="all" ${sc === 'all' ? raw('selected') : ''}>${t('Toute la ferme')}</option>
          <option value="species" ${sc === 'species' ? raw('selected') : ''}>${t('Tous les animaux')}</option>
          <option value="crop" ${sc === 'crop' ? raw('selected') : ''}>${t('Toutes les cultures')}</option>
          <option value="overhead" ${sc === 'overhead' ? raw('selected') : ''}>${t('Frais généraux')}</option>
          ${catSp.filter(s => s && Number(s.enabled) !== 0).map(s => html`<option value="species:${s.code}" ${sc === ('species:' + s.code) ? raw('selected') : ''}>${spLabel(s)}</option>`)}
          ${catCr.filter(cr => cr && Number(cr.enabled) !== 0).map(cr => html`<option value="crop:${cr.code}" ${sc === ('crop:' + cr.code) ? raw('selected') : ''}>${spLabel(cr)}</option>`)}
        </select>
      </div>` : ''}
      <div class="fld-inline"><label for="fin-from">${t('Du')}</label><input id="fin-from" type="date" class="field-in" value="${d.dateFrom || ''}"></div>
      <div class="fld-inline"><label for="fin-to">${t('Au')}</label><input id="fin-to" type="date" class="field-in" value="${d.dateTo || ''}"></div>
      <button type="button" class="btn small" data-fin-apply>${t('Appliquer')}</button>
      ${hasCustomFilter ? html`<button type="button" class="btn small ghost" data-fin-reset>${t('Réinitialiser')}</button>` : ''}
    </div>`;
  }

  function renderOverview(d) {
    const an = d.analytics || null;
    const t0 = d.totals || {};
    const cash = d.cash_summary || (an && an.cash_summary) || {};
    const rev = Number(an ? an.revenue : (t0.revenue || 0));
    const exp = Number(an ? an.expenses : (t0.expenses != null ? t0.expenses : (t0.cost || 0)));
    const margin = Number(an ? an.profit : (t0.profit != null ? t0.profit : (t0.margin || (rev - exp))));
    const marginPct = Number(an ? an.margin_pct : (t0.margin_pct != null ? t0.margin_pct : (rev > 0 ? (margin / rev * 100) : 0)));
    const buckets = (an && an.by_bucket) || d.by_bucket || [];
    const months = d.months || [];
    const margins = d.margins || [];

    const cashRows = [
      [t('Lait livré (estimé)'), `${fmt.num(cash.milk_liters || 0)} L × ${fmt.num(cash.weighted_price || 0, 2)} ${t('DA/L')}`, fmt.int(cash.milk_estimated || 0), ''],
      [t('Lait encaissé'), `${fmt.num(cash.milk_payment_rate_pct || 0, 1)}% (${cash.payments_count || 0})`, fmt.int(cash.milk_paid || 0), 'var(--green)'],
      [t('Reste dû (lait)'), t('Estimé − encaissé'), fmt.int(cash.milk_unpaid || 0), (cash.milk_unpaid || 0) > 0 ? 'var(--red)' : 'inherit'],
      [t('Revenu lait reconnu'), t('Encaissé si > 0 sinon estimé'), fmt.int(cash.milk_recognized || 0), ''],
      [t('Recettes opérations & coûts (income)'), `${cash.tx_income_count || 0} ${t('opérations')}`, fmt.int(cash.tx_income || 0), 'var(--green)'],
      [t('Dépenses opérations (expense)'), `${cash.tx_expense_count || 0} ${t('opérations')}`, fmt.int(cash.tx_expense || 0), ''],
      [t('Coûts de production (costs)'), `${cash.costs_count || 0} ${t('lignes')}`, fmt.int(cash.costs_expense || 0), ''],
      [t('Trésorerie nette encaissée'), t('Encaissements réels − dépenses'), fmt.int(cash.cash_net != null ? cash.cash_net : 0), (cash.cash_net || 0) < 0 ? 'var(--red)' : 'var(--green)'],
    ];

    return html`
      <div id="finance-intervention-slot"></div>
      <dl class="kpi-strip four">
        <div>
          <dt>${t('Recettes')}</dt>
          <dd>${fmt.int(rev)}<small>${t('DA')}</small></dd>
        </div>
        <div>
          <dt>${t('Dépenses')}</dt>
          <dd>${fmt.int(exp)}<small>${t('DA')}</small></dd>
        </div>
        <div>
          <dt>${t('Résultat net')}</dt>
          <dd style="color:${margin < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(margin)}<small>${t('DA')} · ${fmt.num(marginPct, 1)}%</small></dd>
        </div>
        <div>
          <dt>${t('Encaissements lait')}</dt>
          <dd>${fmt.int(cash.milk_paid || 0)}<small>${t('DA')} · ${fmt.num(cash.milk_payment_rate_pct || 0, 1)}%</small></dd>
        </div>
      </dl>

      ${section(t('Synthèse trésorerie & paiements'), html`
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('Poste financier')}</th><th>${t('Détail')}</th><th class="n">${t('Montant (DA)')}</th>
        </tr></thead><tbody>
          ${cashRows.map(([lbl, sub, valStr, color]) => html`<tr class="static">
            <td><b>${lbl}</b></td>
            <td class="muted">${sub}</td>
            <td class="n" ${color ? raw(`style="color:${color};font-weight:700"`) : ''}>${valStr}</td>
          </tr>`)}
        </tbody></table></div>
      `)}

      ${buckets.length ? section(t('Analytique par espèce & culture'), html`
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('Périmètre')}</th><th>${t('Branche')}</th><th class="n">${t('Recettes')}</th><th class="n">${t('Dépenses')}</th><th class="n">${t('Marge')}</th><th class="n">${t('Marge %')}</th><th></th>
        </tr></thead><tbody>
          ${buckets.map(b => html`<tr class="static">
            <td>${t(b.scope === 'crop' ? 'Culture' : b.scope === 'overhead' ? 'Frais généraux' : 'Espèce')}</td>
            <td><b>${bucketLabel(b, d)}</b></td>
            <td class="n">${fmt.int(b.revenue)}</td>
            <td class="n">${fmt.int(b.expenses)}</td>
            <td class="n" style="color:${b.profit < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(b.profit)}</td>
            <td class="n">${fmt.num(b.margin_pct != null ? b.margin_pct : (b.revenue > 0 ? b.profit / b.revenue * 100 : 0), 1)}%</td>
            <td class="n"><button type="button" class="btn small ghost" data-go="${bucketJumpTarget(b)}">${t('Analyser')}</button></td>
          </tr>`)}
        </tbody></table></div>
      `) : ''}

      ${section(t('Résultat par mois'), months.length ? html`
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('Mois')}</th><th class="n">${t('Recettes')}</th><th class="n">${t('Dépenses')}</th><th class="n">${t('Marge')}</th><th class="n">${t('Marge %')}</th>
        </tr></thead><tbody>
          ${months.map(m => {
            const mp = m.revenue > 0 ? (m.margin / m.revenue * 100) : 0;
            return html`<tr class="static">
              <td>${m.month}</td>
              <td class="n">${fmt.int(m.revenue)}</td>
              <td class="n">${fmt.int(m.cost)}</td>
              <td class="n" style="color:${m.margin < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(m.margin)}</td>
              <td class="n">${fmt.num(mp, 1)}%</td>
            </tr>`;
          })}
        </tbody></table></div>
      ` : GT.empty(t('Aucune donnée financière'), t('Ajoutez une opération ou un paiement.')))}

      <div style="margin-top:24px">
        ${panel(t('Marge par vache'), margins.length ? html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Vache')}</th><th class="n">${t('Litres')}</th><th class="n">${t('Recette')}</th><th class="n">${t('Coût')}</th><th class="n">${t('Marge')}</th></tr></thead><tbody>
          ${margins.slice().sort((a, b) => b.margin - a.margin).slice(0, 7).map(m => html`<tr class="static"><td><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${m.id}">${m.number}</a></td><td class="n">${fmt.num(m.liters)}</td><td class="n">${fmt.int(m.revenue)}</td><td class="n">${fmt.int(m.cost)}</td><td class="n" style="color:${m.margin < 0 ? 'var(--red)' : 'inherit'}">${fmt.int(m.margin)}</td></tr>`)}</tbody></table></div>` : html`<p class="muted">${t('Aucun paiement laitier enregistré.')}</p>`,
          { cls: 'fixed-sm', aside: margins.length ? `${margins.length}` : '', foot: moreBtn('fin-margins', margins.length, 7) })}
      </div>
    `;
  }

  function renderLedger(d) {
    const txFilter = d.txTypeFilter || 'all';
    const allTx = d.transactions || [];
    const allCosts = d.cost_rows || [];
    const payments = d.payments || [];
    const cash = d.cash_summary || {};

    const filteredTx = txFilter === 'all'
      ? allTx
      : allTx.filter(x => (x.tx_type || 'expense') === txFilter);
    const filteredCosts = txFilter === 'all'
      ? allCosts
      : allCosts.filter(x => (x.tx_type || 'expense') === txFilter);

    return html`
      <dl class="kpi-strip four">
        <div><dt>${t('Recettes (transactions)')}</dt><dd style="color:var(--green)">${fmt.int(cash.tx_income || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Dépenses (transactions)')}</dt><dd>${fmt.int(cash.tx_expense || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Coûts de production')}</dt><dd>${fmt.int(cash.costs_expense || 0)}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Encaissements lait')}</dt><dd>${fmt.int(cash.milk_paid || 0)}<small>${t('DA')}</small></dd></div>
      </dl>

      <div class="toolbar" style="margin-bottom:14px">
        <div class="tabs" role="tablist">
          <button type="button" role="tab" aria-selected="${txFilter === 'all' ? 'true' : 'false'}" data-tx-filter="all">${t('Toutes')} (${allTx.length + allCosts.length})</button>
          <button type="button" role="tab" aria-selected="${txFilter === 'expense' ? 'true' : 'false'}" data-tx-filter="expense">${t('Dépenses')}</button>
          <button type="button" role="tab" aria-selected="${txFilter === 'income' ? 'true' : 'false'}" data-tx-filter="income">${t('Recettes')}</button>
        </div>
      </div>

      ${section(t('Transactions'), filteredTx.length ? html`
        <div class="table-wrap" id="tx-table"><table class="t"><thead><tr>
          <th>${t('Date')}</th><th>${t('Nature')}</th><th>${t('Catégorie')}</th><th>${t('Périmètre')}</th><th>${t('Animal')}</th><th>${t('Description')}</th><th class="n">${t('Montant (DA)')}</th><th></th>
        </tr></thead><tbody>
          ${filteredTx.slice(0, 80).map(x => html`<tr class="static">
            <td>${fmt.date(x.day)}</td>
            <td>${natureBadge(x.tx_type)}</td>
            <td>${t(catLabel(x.category))}</td>
            <td>${rowScopeLabel(x, d)}</td>
            <td>${animalCellLabel(x)}</td>
            <td>${x.description || '—'}</td>
            <td class="n" style="color:${x.tx_type === 'income' ? 'var(--green)' : 'inherit'};font-weight:700">${x.tx_type === 'income' ? '+' : ''}${fmt.int(x.amount)}</td>
            <td class="n"><div class="row-actions"><button type="button" class="btn small" data-edit-tx="${x.id}">${t('Modifier')}</button><button type="button" class="btn small ghost" data-del-tx="${x.id}">${t('Supprimer')}</button></div></td>
          </tr>`)}
        </tbody></table></div>
      ` : GT.empty(t('Aucune opération'), t('Ajoutez une dépense ou une recette.')), `${filteredTx.length}`)}

      ${section(t('Coûts de production enregistrés'), filteredCosts.length ? html`
        <div class="table-wrap" id="cost-table"><table class="t"><thead><tr>
          <th>${t('Date')}</th><th>${t('Nature')}</th><th>${t('Catégorie')}</th><th>${t('Périmètre')}</th><th>${t('Groupe')}</th><th>${t('Notes')}</th><th class="n">${t('Montant (DA)')}</th><th></th>
        </tr></thead><tbody>
          ${filteredCosts.slice(0, 80).map(c => html`<tr class="static">
            <td>${fmt.date(c.date)}</td>
            <td>${natureBadge(c.tx_type)}</td>
            <td>${t(catLabel(c.category))}</td>
            <td>${rowScopeLabel(c, d)}</td>
            <td>${c.animal_group_code || '—'}</td>
            <td>${c.notes || '—'}</td>
            <td class="n" style="color:${c.tx_type === 'income' ? 'var(--green)' : 'inherit'};font-weight:700">${fmt.int(c.amount)}</td>
            <td class="n"><div class="row-actions"><button type="button" class="btn small" data-edit-cost="${c.id}">${t('Modifier')}</button><button type="button" class="btn small ghost" data-del-cost="${c.id}">${t('Supprimer')}</button></div></td>
          </tr>`)}
        </tbody></table></div>
      ` : GT.empty(t('Aucun coût enregistré'), t('Enregistrez un coût de production ou importez un CSV.')), `${filteredCosts.length}`)}

      ${section(t('Paiements du lait'), payments.length ? html`
        <div class="table-wrap" id="pay-table"><table class="t"><thead><tr>
          <th>${t('Date')}</th><th class="n">${t('Litres')}</th><th class="n">${t('Prix/L (DA)')}</th><th class="n">${t('Estimé (DA)')}</th><th class="n">${t('Reçu (DA)')}</th><th class="n">${t('Reste dû (DA)')}</th><th>${t('Référence')}</th><th></th>
        </tr></thead><tbody>
          ${payments.slice(0, 60).map(p => html`<tr class="static">
            <td>${fmt.date(p.day)}</td>
            <td class="n">${fmt.num(p.liters)}</td>
            <td class="n">${fmt.num(p.price_per_liter, 2)}</td>
            <td class="n">${fmt.int(p.estimated != null ? p.estimated : (Number(p.liters || 0) * Number(p.price_per_liter || 0)))}</td>
            <td class="n" style="color:var(--green);font-weight:700">${fmt.int(p.amount_paid)}</td>
            <td class="n" style="color:${(p.unpaid || 0) > 0 ? 'var(--red)' : 'inherit'}">${fmt.int(p.unpaid || 0)}</td>
            <td>${p.details || '—'}</td>
            <td class="n"><div class="row-actions"><button type="button" class="btn small" data-edit-pay="${p.id}">${t('Modifier')}</button><button type="button" class="btn small ghost" data-del-pay="${p.id}">${t('Supprimer')}</button></div></td>
          </tr>`)}
        </tbody></table></div>
      ` : GT.empty(t('Aucun paiement'), t('Saisissez les livraisons et paiements du centre laitier.')), `${payments.length}`)}
    `;
  }

  fm().shell = {
    view(d, forcedMainTab) {
      const mainTab = forcedMainTab || d.mainTab || fm().state.mainTab || 'overview';
      let body;
      if (mainTab === 'production') body = P.costs._productionBody(d);
      else if (mainTab === 'ledger') body = renderLedger(d);
      else body = renderOverview(d);

      return html`${head(
        t('Gestion financière'),
        t('Vue générale, coûts de production par espèce et culture, journal des opérations et paiements laitiers.'),
        html`
          <button type="button" class="btn primary" data-add-tx>${icon('plus')}${t('Nouvelle opération')}</button>
          <button type="button" class="btn" data-add-pay>${t('Paiement du lait')}</button>
          ${d.costSpec ? html`<button type="button" class="btn" data-add-cost>${t('Nouveau coût')}</button>` : ''}
          <button type="button" class="btn" data-export>${t('Exporter')}</button>
          <button type="button" class="btn" data-import-costs>${t('Importer des coûts')}</button>
          <button type="button" class="btn" data-print>${t('Imprimer')}</button>`
      )}
      ${renderMainTabs(d, mainTab)}
      ${renderFilterBar(d, mainTab)}
      ${body}`;
    },

    bind(root, d, forcedMainTab) {
      const api = fmApi();
      const st = fm().state;
      const mainTab = forcedMainTab || d.mainTab || st.mainTab || 'overview';

      root.addEventListener('click', e => {
        const fmTabBtn = e.target.closest('[data-fm-tab]');
        if (fmTabBtn) {
          const nextTab = fmTabBtn.dataset.fmTab;
          st.mainTab = nextTab;
          let target = '#/finance';
          if (nextTab === 'production') target = '#/costs/' + (st.prodTab || 'all');
          else if (nextTab === 'ledger') target = '#/finance/ledger';
          if ((location.hash || '') === target) GT.refresh();
          else location.hash = target;
          return;
        }
        const costTabBtn = e.target.closest('[data-cost-tab]');
        if (costTabBtn) {
          const code = costTabBtn.dataset.costTab;
          st.mainTab = 'production';
          st.prodTab = code;
          P.costs._tab = code;
          const target = '#/costs/' + code;
          if ((location.hash || '') === target) GT.refresh();
          else location.hash = target;
          return;
        }
        const txFilterBtn = e.target.closest('[data-tx-filter]');
        if (txFilterBtn) {
          st.txTypeFilter = txFilterBtn.dataset.txFilter || 'all';
          GT.refresh();
          return;
        }
        const more = e.target.closest('[data-more]');
        if (more && more.dataset.more === 'fin-margins') {
          const sorted = (d.margins || []).slice().sort((a, b) => b.margin - a.margin);
          GT.openListModal(
            t('Liste complète — {t}', { t: t('Marge par vache') }),
            `<div class="table-wrap"><table class="t"><thead><tr><th>${esc(t('Vache'))}</th><th class="n">${esc(t('Litres'))}</th><th class="n">${esc(t('Recette'))}</th><th class="n">${esc(t('Coût'))}</th><th class="n">${esc(t('Marge'))}</th></tr></thead><tbody>${sorted.map(m => html`<tr class="static"><td><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${m.id}">${m.number}</a></td><td class="n">${fmt.num(m.liters)}</td><td class="n">${fmt.int(m.revenue)}</td><td class="n">${fmt.int(m.cost)}</td><td class="n" style="color:${m.margin < 0 ? 'var(--red)' : 'inherit'}">${fmt.int(m.margin)}</td></tr>`.s).join('')}</tbody></table></div>`,
            true
          );
        }
      });

      const periodSel = $('#fin-period', root);
      const fromIn = $('#fin-from', root);
      const toIn = $('#fin-to', root);
      const scopeSel = $('#fin-scope', root);

      if (periodSel) periodSel.onchange = () => {
        const val = periodSel.value || 'all';
        st.periodPreset = val;
        if (val !== 'custom') {
          st.dateFrom = '';
          st.dateTo = '';
          if (fromIn) fromIn.value = '';
          if (toIn) toIn.value = '';
          GT.refresh();
        }
      };
      const markCustom = () => {
        if (periodSel) periodSel.value = 'custom';
        st.periodPreset = 'custom';
      };
      if (fromIn) fromIn.onchange = markCustom;
      if (toIn) toIn.onchange = markCustom;

      const finApply = $('[data-fin-apply]', root);
      if (finApply) finApply.onclick = () => {
        if (scopeSel) st.scope = scopeSel.value || 'all';
        st.dateFrom = (fromIn && fromIn.value) || '';
        st.dateTo = (toIn && toIn.value) || '';
        st.periodPreset = (st.dateFrom || st.dateTo) ? 'custom' : ((periodSel && periodSel.value) || 'all');
        GT.refresh();
      };

      const finReset = $('[data-fin-reset]', root);
      if (finReset) finReset.onclick = () => {
        st.scope = 'all';
        st.periodPreset = 'all';
        st.dateFrom = '';
        st.dateTo = '';
        st.txTypeFilter = 'all';
        GT.refresh();
      };

      const addTxBtn = $('[data-add-tx]', root);
      if (addTxBtn) addTxBtn.onclick = () => recordForm(d.txSpec, null, { noun: t('opération') });
      const addPayBtn = $('[data-add-pay]', root);
      if (addPayBtn) addPayBtn.onclick = () => recordForm(d.paySpec, null, { noun: t('paiement du lait') });
      const addCostBtn = $('[data-add-cost]', root);
      if (addCostBtn && d.costSpec) addCostBtn.onclick = () => recordForm(d.costSpec, null, { noun: t('coût') });
      const expBtn = $('[data-export]', root);
      if (expBtn) expBtn.onclick = e => exportRecords('costs', e.currentTarget);
      const impBtn = $('[data-import-costs]', root);
      if (impBtn) impBtn.onclick = e => importCsv('costs', e.currentTarget);
      const printBtn = $('[data-print]', root);
      if (printBtn) printBtn.onclick = () => GT.printTable(
        t('Gestion financière'),
        t('Situation actuelle'),
        [t('Date'), t('Nature'), t('Catégorie'), t('Animal'), t('Montant (DA)')],
        (d.transactions || []).slice(0, 80).map(x => [
          fmt.date(x.day),
          t(x.tx_type === 'income' ? 'Recette' : 'Dépense'),
          t(catLabel(x.category)),
          animalCellLabel(x),
          fmt.int(x.amount),
        ]),
        true
      );

      const txById = id => (d.transactions || []).find(x => String(x.id) === id);
      const payById = id => (d.payments || []).find(x => String(x.id) === id);
      const costById = id => (d.cost_rows || []).find(x => String(x.id) === id);

      const txWrap = $('#tx-table', root);
      if (txWrap) txWrap.addEventListener('click', async e => {
        const edit = e.target.closest('[data-edit-tx]');
        if (edit) { const row = txById(edit.dataset.editTx); if (row) recordForm(d.txSpec, row); return; }
        const del = e.target.closest('[data-del-tx]');
        if (del) {
          if (!await GT.confirm(t('Supprimer cette opération ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await api.deleteTransaction(del.dataset.delTx); GT.toast(t('Opération supprimée.'), { undo: true }); GT.refresh(); }
          catch (er) { GT.toast(er.message, { error: true }); }
        }
      });

      const costWrap = $('#cost-table', root);
      if (costWrap) costWrap.addEventListener('click', async e => {
        const edit = e.target.closest('[data-edit-cost]');
        if (edit) { const row = costById(edit.dataset.editCost); if (row && d.costSpec) recordForm(d.costSpec, row); return; }
        const del = e.target.closest('[data-del-cost]');
        if (del) {
          if (!await GT.confirm(t('Supprimer ce coût ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await api.deleteCostRecord(del.dataset.delCost); GT.toast(t('Coût supprimé.'), { undo: true }); GT.refresh(); }
          catch (er) { GT.toast(er.message, { error: true }); }
        }
      });

      const payWrap = $('#pay-table', root);
      if (payWrap) payWrap.addEventListener('click', async e => {
        const edit = e.target.closest('[data-edit-pay]');
        if (edit) { const row = payById(edit.dataset.editPay); if (row) recordForm(d.paySpec, row); return; }
        const del = e.target.closest('[data-del-pay]');
        if (del) {
          if (!await GT.confirm(t('Supprimer ce paiement ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await api.deleteMilkPayment(del.dataset.delPay); GT.toast(t('Paiement supprimé.'), { undo: true }); GT.refresh(); }
          catch (er) { GT.toast(er.message, { error: true }); }
        }
      });

      if (mainTab === 'overview') {
        const rev = (d.analytics && d.analytics.revenue) || (d.totals && d.totals.revenue) || 0;
        if (rev > 0) {
          api.evaluateFeedIntervention({
            transactions: d.transactions || [],
            serviceTotals: d.service_totals,
            revenue: rev,
            slot: $('#finance-intervention-slot', root),
          });
        }
      } else if (mainTab === 'production') {
        api.evaluateFeedIntervention({
          transactionsByCategory: d.transactions_by_category,
          serviceTotals: d.service_totals,
          revenue: d.revenue,
          slot: $('#costs-intervention-slot', root),
        });
      }
    },
  };

  P.finance = {
    title: () => t('Gestion financière'),
    _scope: 'all',
    _dateFrom: '',
    _dateTo: '',
    load(tab, subTab) {
      const nextMain = (tab === 'production' || tab === 'ledger') ? tab : 'overview';
      const opts = { mainTab: nextMain };
      if (nextMain === 'production' && subTab) opts.prodTab = subTab;
      return fmApi().loadUnifiedFinance(opts);
    },
    view(d) {
      return fm().shell.view(d);
    },
    bind(root, d) {
      return fm().shell.bind(root, d);
    },
  };

  P['financial-management'] = P.finance;
  P.financial_management = P.finance;
})();
