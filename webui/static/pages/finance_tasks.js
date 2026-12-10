/* Pages Coûts, Tâches, Finances & Journal — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, tag, icon, P, call, num, sub, head, btn, section, panel, moreBtn, recordForm, exportRecords, importCsv, COST_LABEL, fdDir } = PageCommon;

  const costSpecies = () => (((GT.meta && GT.meta.animal_types) || [])
    .filter(s => s && Number(s.enabled) !== 0));
  const costSpeciesLabel = s => I18N.lang === 'ar'
    ? (s.name_ar || s.name_fr || s.code)
    : (s.name_fr || s.name_ar || s.code);

  P.costs = {
    title: () => t('Coûts de production'),
    _tab: 'all',
    async load(tab) {
      const valid = costSpecies().map(s => s.code);
      const allowed = ['all', 'general', 'crop', 'overhead', ...valid];
      P.costs._tab = (tab && allowed.includes(tab)) ? tab : 'all';
      const sel = P.costs._tab;
      const scope = sel === 'all' ? 'all'
        : sel === 'general' ? 'species'
          : (sel === 'crop' || sel === 'overhead') ? sel
            : 'species:' + sel;
      const others = sel === 'general' ? valid.filter(code => code !== 'cows') : [];
      const wantSpecies = valid.includes(sel) && sel !== 'cows';
      const [c, analytics, animalAnalytics, fodder, species, ...overviews] = await Promise.all([
        call('costs', 90),
        call('finance_analytics', null, null, scope).catch(() => null),
        call('finance_analytics', null, null, 'species').catch(() => null),
        (sel === 'general' || sel === 'cows') ? call('fodder_state').catch(() => null) : Promise.resolve(null),
        wantSpecies ? call('species_overview', sel).catch(() => null) : Promise.resolve(null),
        ...others.map(code => call('species_overview', code).catch(() => null)),
      ]);
      const speciesAll = {};
      others.forEach((code, i) => { speciesAll[code] = overviews[i]; });
      return Object.assign({}, c, { analytics, animalAnalytics, fodder, species, speciesAll });
    },
    _bucket(d, code) {
      const list = (d.animalAnalytics && d.animalAnalytics.by_bucket) || [];
      return list.find(b => b.scope === 'species' && b.code === code)
        || { code: code, scope: 'species', revenue: 0, expenses: 0, profit: 0 };
    },
    _speciesName(d, code) {
      const sp = costSpecies().find(s => s.code === code);
      return sp ? costSpeciesLabel(sp) : code;
    },
    _generalView(d) {
      const an = d.animalAnalytics || {};
      const buckets = (an.by_bucket || []).filter(b => b.scope === 'species');
      const feed = (d.fodder && d.fodder.results && d.fodder.results.kpis) || {};
      const tx = d.transactions_by_category || {};
      const srv = (d.service_totals && d.service_totals.by_category) || {};
      const feedExpense = Object.entries(tx).reduce(
        (sum, [k, v]) => /aliment|feed/i.test(k) ? sum + Number(v || 0) : sum, 0
      ) + Number(srv.feed || 0);
      const totalExp = Number(an.expenses || 0);
      const overviews = d.speciesAll || {};
      const codes = [];
      buckets.forEach(b => { if (!codes.includes(b.code)) codes.push(b.code); });
      costSpecies().forEach(sp => { if (!codes.includes(sp.code)) codes.push(sp.code); });
      const rows = codes.map(code => {
        const b = P.costs._bucket(d, code);
        let heads = 0, perHead = 0;
        if (code === 'cows') {
          heads = Number(feed.heads_today || 0);
        } else {
          const sp = overviews[code] || null;
          const k = (sp && sp.kpis) || {};
          const r = (sp && sp.species_settings && sp.species_settings.feed_rations) || {};
          heads = Number(k.total_count || 0);
          perHead = Number(r.daily_ration_per_head_kg || 0);
        }
        return { code, b, heads, perHead, need: heads * perHead };
      });
      return html`
        <dl class="kpi-strip six">
          <div><dt>${t('Recettes')}</dt><dd>${fmt.int(an.revenue || 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Dépenses')}</dt><dd>${fmt.int(totalExp)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge')}</dt><dd style="color:${(an.profit || 0) < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(an.profit || 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Coût alimentaire enregistré (90 j)')}</dt><dd>${fmt.int(feedExpense)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Coût alimentaire théorique (horizon)')}</dt><dd>${fmt.int(feed.total_cost || 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Achat d’aliments requis')}</dt><dd>${fmt.int(feed.buy_cost || 0)}<small>${t('DA')}</small></dd></div>
        </dl>
        ${section(t('Recettes, dépenses et marge par espèce'), rows.length ? html`
          <div class="table-wrap"><table class="t"><thead><tr>
            <th>${t('Espèce')}</th><th class="n">${t('Effectif')}</th><th class="n">${t('Besoin par tête')}</th><th class="n">${t('Besoin total / jour')}</th><th class="n">${t('Recettes')}</th><th class="n">${t('Dépenses')}</th><th class="n">${t('Marge')}</th><th class="n">${t('Part des dépenses')}</th>
          </tr></thead><tbody>
            ${rows.map(r => html`<tr class="static">
              <td><b>${P.costs._speciesName(d, r.code)}</b></td>
              <td class="n">${fmt.int(r.heads)}</td>
              <td class="n">${r.code === 'cows' ? '—' : fmt.num(r.perHead) + ' ' + t('kg/j')}</td>
              <td class="n">${r.code === 'cows' ? '—' : fmt.num(r.need) + ' ' + t('kg/j')}</td>
              <td class="n">${fmt.int(r.b.revenue)}</td>
              <td class="n">${fmt.int(r.b.expenses)}</td>
              <td class="n" style="color:${r.b.profit < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(r.b.profit)}</td>
              <td class="n">${totalExp > 0 ? (r.b.expenses / totalExp * 100).toFixed(1) + '%' : '0%'}</td>
            </tr>`)}
          </tbody></table></div>
        ` : GT.empty(t('Aucune donnée animale'), t('Enregistrez une opération ou un coût pour voir la répartition par espèce.')))}
        ${section(t('Besoins alimentaires du troupeau'), html`
          <p class="muted" style="margin-top:0">${t('Les besoins fourragers détaillés des vaches sont calculés dans la planification des fourrages. Utilisez l’onglet Vaches pour l’analyse complète.')}</p>
          <div class="toolbar">
            <button type="button" class="btn small" data-go="#/costs/cows">${t('Ouvrir l’analyse des coûts')}</button>
            <button type="button" class="btn small" data-go="#/fodder">${t('Ouvrir la planification des fourrages')}</button>
          </div>
        `)}
        <p class="note">${t('La somme des lignes par espèce correspond exactement au total général : aucun coût ni aucune vente n’est compté deux fois. Le coût alimentaire théorique est un modèle et n’est pas additionné aux dépenses enregistrées.')}</p>
      `;
    },
    _cowsView(d) {
      const b = P.costs._bucket(d, 'cows');
      const analysis = (P.fodder && typeof P.fodder.analysisView === 'function' && d.fodder && d.fodder.results)
        ? P.fodder.analysisView(d.fodder)
        : GT.empty(t('Analyse indisponible'), t('La planification des fourrages n’a pas pu être chargée.'));
      return html`
        <dl class="kpi-strip three">
          <div><dt>${t('Recettes')}</dt><dd>${fmt.int(b.revenue)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Dépenses')}</dt><dd>${fmt.int(b.expenses)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge')}</dt><dd style="color:${b.profit < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(b.profit)}<small>${t('DA')}</small></dd></div>
        </dl>
        <p class="note">${t('Les chiffres financiers ci-dessus proviennent des opérations et coûts enregistrés. L’analyse fourragère ci-dessous est un modèle théorique en lecture seule : elle n’est pas additionnée aux dépenses afin d’éviter tout double comptage.')}</p>
        ${analysis}
      `;
    },
    _speciesView(d, code) {
      const b = P.costs._bucket(d, code);
      const sp = d.species || null;
      const k = (sp && sp.kpis) || {};
      const settings = (sp && sp.species_settings) || {};
      const rations = settings.feed_rations || {};
      const links = (sp && sp.linked_feeds) || [];
      if (!sp) {
        return html`<dl class="kpi-strip three">
          <div><dt>${t('Recettes')}</dt><dd>${fmt.int(b.revenue)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Dépenses')}</dt><dd>${fmt.int(b.expenses)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge')}</dt><dd style="color:${b.profit < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(b.profit)}<small>${t('DA')}</small></dd></div>
        </dl>${GT.empty(t('Aucune donnée pour cette espèce.'), t('Enregistrez des sujets ou des opérations pour cette espèce.'))}`;
      }
      return html`
        <dl class="kpi-strip five">
          <div><dt>${t('Recettes')}</dt><dd>${fmt.int(b.revenue)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Dépenses')}</dt><dd>${fmt.int(b.expenses)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge')}</dt><dd style="color:${b.profit < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(b.profit)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Effectif')}</dt><dd>${fmt.int(k.total_count || 0)}<small>${t('têtes')}</small></dd></div>
          <div><dt>${t('Besoin journalier par tête')}</dt><dd>${fmt.num(rations.daily_ration_per_head_kg || 0)}<small>${t('kg/j')}</small></dd></div>
        </dl>
        ${section(t('Besoins alimentaires'), html`
          <div class="fodder-inline-bar" dir="${fdDir()}">
            <span class="muted grow">${t('Besoins et rations de cette espèce sont gérés dans sa fiche. Effectif actif : {n}. Aliments liés : {k}.', { n: fmt.int(k.total_count || 0), k: fmt.int(links.length) })}</span>
            <button type="button" class="btn primary small" data-go="#/species/${code}/nutrition">${t('Ouvrir le stock des aliments')}</button>
            <button type="button" class="btn small" data-go="#/species/${code}/settings">${t('Paramètres de l’animal')}</button>
          </div>
          ${links.length ? html`<div class="table-wrap" dir="${fdDir()}"><table class="t"><thead><tr>
            <th>${t('Aliment')}</th><th>${t('Unité')}</th><th class="n">${t('Part de ration')}</th>
          </tr></thead><tbody>
            ${links.map(l => html`<tr class="static">
              <td><b>${l.display_name || l.name || l.custom_name || '—'}</b></td>
              <td>${l.unit || '—'}</td>
              <td class="n">${l.ration_share_note || '—'}</td>
            </tr>`)}
          </tbody></table></div>` : ''}
        `)}
        ${section(t('Détails d’élevage (indicatif, non additionné)'), html`
          <dl class="kpi-strip three">
            <div><dt>${t('Coût alimentaire enregistré')}</dt><dd>${fmt.int(k.feed_cost || 0)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Coût sanitaire enregistré')}</dt><dd>${fmt.int(k.health_cost || 0)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Production enregistrée')}</dt><dd>${fmt.int(k.total_revenue || 0)}<small>${t('DA')}</small></dd></div>
          </dl>
          <p class="note">${t('Ces montants proviennent du journal d’élevage de l’espèce. Ils sont indicatifs et ne sont pas additionnés aux recettes et dépenses financières ci-dessus.')}</p>
        `)}
      `;
    },
    _allView(d) {
      const cats = Object.assign({}, d.transactions_by_category);
      const service = (d.service_totals && d.service_totals.by_category) || {};
      Object.keys(service).forEach(k => { const v = service[k]; if (typeof v === 'number' && v) cats[COST_LABEL[k] || k] = (cats[COST_LABEL[k] || k] || 0) + v; });
      const list = Object.entries(cats).sort((a, b) => b[1] - a[1]), mx = Math.max(1, ...list.map(x => x[1]));
      const bal = d.revenue - d.expenses;
      const an = d.analytics || null;
      return html`
        <dl class="kpi-strip three">
          <div><dt>${t('Dépenses')}</dt><dd>${fmt.int(an ? an.expenses : d.expenses)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Recettes')}</dt><dd>${fmt.int(an ? an.revenue : d.revenue)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Solde')}</dt><dd style="color:${(an ? an.profit : bal) < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(an ? an.profit : bal)}<small>${t('DA')}</small></dd></div>
        </dl>
        ${section(t('Par catégorie'), list.length ? html`${list.map(([k, v]) => html`<div class="cost-row"><span>${t(k)}</span><div class="bar"><i style="width:${Math.round(v / mx * 100)}%"></i></div><span class="num" style="text-align:end">${fmt.int(v)} ${t('DA')}</span></div>`)}` : GT.empty(t('Aucune dépense saisie'), t('Les dépenses des 90 derniers jours apparaîtront ici.')))}
        ${d.transactions.length ? section(t('Dernières opérations'), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Catégorie')}</th><th>${t('Périmètre')}</th><th>${t('Description')}</th><th class="n">${t('Montant (DA)')}</th></tr></thead><tbody>${d.transactions.slice(0, 20).map(x => html`<tr class="static"><td>${fmt.date(x.day)}</td><td>${t(x.category)}</td><td>${x.animal_type_code || x.crop_type_code || t(x.scope || 'species')}</td><td>${x.description || ''}</td><td class="n">${fmt.int(x.amount)}</td></tr>`)}</tbody></table></div>`) : ''}`;
    },
    _scopeView(d, kind) {
      const an = d.analytics || {};
      const buckets = (an.by_bucket || []).filter(b => b.scope === kind);
      const cropTypes = (GT.meta && GT.meta.crop_types) || [];
      const label = code => {
        if (kind === 'overhead') return t('Frais généraux');
        const cr = cropTypes.find(c => c.code === code);
        return cr ? costSpeciesLabel(cr) : code;
      };
      return html`
        <dl class="kpi-strip three">
          <div><dt>${t('Recettes')}</dt><dd>${fmt.int(an.revenue || 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Dépenses')}</dt><dd>${fmt.int(an.expenses || 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge')}</dt><dd style="color:${(an.profit || 0) < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(an.profit || 0)}<small>${t('DA')}</small></dd></div>
        </dl>
        ${section(t('Détail par périmètre'), buckets.length ? html`
          <div class="table-wrap"><table class="t"><thead><tr>
            <th>${t('Périmètre')}</th><th class="n">${t('Recettes')}</th><th class="n">${t('Dépenses')}</th><th class="n">${t('Marge')}</th>
          </tr></thead><tbody>
            ${buckets.map(b => html`<tr class="static">
              <td><b>${label(b.code)}</b></td>
              <td class="n">${fmt.int(b.revenue)}</td>
              <td class="n">${fmt.int(b.expenses)}</td>
              <td class="n" style="color:${b.profit < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(b.profit)}</td>
            </tr>`)}
          </tbody></table></div>
        ` : GT.empty(t('Aucune donnée'), t('Aucune opération pour ce périmètre.')))}
        <p class="note">${t('Les montants proviennent du périmètre sélectionné ; ils sont déjà inclus dans « Toute la ferme ».')}</p>
      `;
    },
    view(d) {
      const tab = P.costs._tab || 'all';
      const tabs = [
        ['all', t('Toute la ferme')],
        ['general', t('Général')],
        ...costSpecies().map(s => [s.code, costSpeciesLabel(s)]),
        ['crop', t('Cultures')],
        ['overhead', t('Frais généraux')],
      ];
      let body;
      if (tab === 'all') body = P.costs._allView(d);
      else if (tab === 'general') body = P.costs._generalView(d);
      else if (tab === 'cows') body = P.costs._cowsView(d);
      else if (tab === 'crop' || tab === 'overhead') body = P.costs._scopeView(d, tab);
      else body = P.costs._speciesView(d, tab);
      return html`${head(t('Coûts de production'), t('Résultats et analyse par animal, coûts et marges de la ferme.'), html`<button class="btn" data-go="#/finance">${t('Coûts et finances')}</button><button class="btn" data-export>${t('Exporter')}</button><button class="btn" data-import-costs>${t('Importer des coûts')}</button>`)}
        <div id="costs-intervention-slot"></div>
        <div class="tabs" role="tablist" style="margin-bottom:16px">
          ${tabs.map(([code, lbl]) => html`<button type="button" role="tab" aria-selected="${tab === code ? 'true' : 'false'}" data-cost-tab="${code}">${lbl}</button>`)}
        </div>
        ${body}`;
    },
    bind(root, d) {
      root.addEventListener('click', e => {
        const ct = e.target.closest('[data-cost-tab]');
        if (ct) {
          const code = ct.dataset.costTab;
          P.costs._tab = code;
          const target = '#/costs/' + code;
          if ((location.hash || '') === target) GT.refresh();
          else location.hash = target;
        }
      });
      $('[data-export]', root).onclick = e => exportRecords('costs', e.currentTarget);
      $('[data-import-costs]', root).onclick = e => importCsv('costs', e.currentTarget);
      const slot = $('#costs-intervention-slot', root);
      if (GT.runInterventions && slot && d.revenue > 0) {
        const tx = d.transactions_by_category || {};
        const srv = (d.service_totals && d.service_totals.by_category) || {};
        const feedTx = Object.entries(tx).reduce(
          (sum, [k, v]) => /aliment|feed/i.test(k) ? sum + Number(v || 0) : sum, 0
        );
        const feedCost = feedTx + Number(srv.feed || 0);
        const share = Math.round((feedCost / d.revenue) * 1000) / 10;
        GT.runInterventions('expense_save', { feed_cost_share_pct: share }, slot);
      }
    },
  };

  const TASK_KIND_LABELS = [
    ['cow', 'Vaches'],
    ['heifer', 'Génisses'],
    ['calf', 'Veaux'],
    ['herd', 'Troupeau / ferme'],
  ];

  P.tasks = {
    title: (d) => {
      const kind = d && d.kind && d.kind !== 'stats' ? d.kind : null;
      if (!kind) return t('Rapport des tâches');
      const row = TASK_KIND_LABELS.find(x => x[0] === kind);
      return `${t('Tâches')} — ${t(row ? row[1] : (kind === 'other' ? 'Autres' : kind))}`;
    },
    async load(kind) {
      const [data, spec] = await Promise.all([call('tasks'), call('form_spec', 'care_tasks')]);
      return Object.assign({}, data, { spec, kind: kind || 'stats' });
    },
    _kindLabel(kind) {
      if (kind === 'herd') return t('Troupeau / ferme');
      const row = TASK_KIND_LABELS.find(x => x[0] === kind);
      if (row) return t(row[1]);
      const sp = ((GT.meta && GT.meta.animal_types) || []).find(s => s && s.code === kind);
      if (sp) return I18N.lang === 'ar' ? (sp.name_ar || sp.name_fr || kind) : (sp.name_fr || sp.name_ar || kind);
      return kind === 'other' ? t('Autres') : kind;
    },
    _taskTarget(kind) {
      if (['cow', 'heifer', 'calf'].includes(kind)) return `#/herd/tasks/${kind}`;
      if (kind === 'herd') return '#/herd/tasks/herd';
      const sp = ((GT.meta && GT.meta.animal_types) || []).find(s => s && s.code === kind);
      return sp ? `#/species/${kind}/tasks` : `#/tasks/${kind}`;
    },
    _stats(d) {
      const counts = {};
      d.tasks.forEach(x => {
        const k = x.source === 'special' ? 'herd' : (x.animal_type || 'other');
        const c = counts[k] = counts[k] || { total: 0, open: 0, overdue: 0, done: 0, workers: 0 };
        c.total++;
        if (x.completed) c.done++;
        else { c.open++; if (fmt.days(x.due_date) < 0) c.overdue++; }
        if (x.source === 'special') c.workers++;
      });
      const zero = () => ({ total: 0, open: 0, overdue: 0, done: 0, workers: 0 });
      /* Ne montrer que les catégories réellement présentes sur la ferme
         (`animal_counts` fourni par l'API) plus celles qui ont des tâches.
         Les types d'animaux configurés mais vides sont ignorés. */
      const countsByKind = (d && d.animal_counts && typeof d.animal_counts === 'object') ? d.animal_counts : null;
      const present = k => countsByKind ? Number(countsByKind[k] || 0) > 0 : false;
      const rows = [];
      const push = (k, c) => { if (!rows.some(x => x[0] === k)) rows.push([k, c]); };
      TASK_KIND_LABELS.forEach(([k]) => {
        if (k === 'herd' || counts[k] || present(k)) push(k, counts[k] || zero());
      });
      ((GT.meta && GT.meta.animal_types) || [])
        .filter(s => s && s.code && s.code !== 'cows')
        .forEach(s => { if (counts[s.code] || present(s.code)) push(s.code, counts[s.code] || zero()); });
      /* Catégories hors catalogue (legacy / « other ») uniquement si des tâches existent. */
      Object.keys(counts).forEach(k => push(k, counts[k]));
      const totals = {
        total: d.tasks.length,
        open: d.tasks.filter(x => !x.completed).length,
        overdue: d.tasks.filter(x => !x.completed && fmt.days(x.due_date) < 0).length,
        done: d.tasks.filter(x => x.completed).length,
        workers: d.tasks.filter(x => x.source === 'special').length,
      };
      return { counts, rows, totals };
    },
    view(d, embedded) {
      return d.kind === 'stats' ? this.statsView(d) : this.listView(d, embedded);
    },
    statsView(d) {
      const st = this._stats(d), t0 = st.totals;
      const allRows = d.tasks.slice().sort((a, b) => (a.completed - b.completed) || String(a.due_date || '').localeCompare(String(b.due_date || '')));
      return html`${head(t('Rapport des tâches'), t('Statistiques de toutes les tâches : animaux, troupeau et tâches worker.'), html`${btn('task', t('Nouvelle tâche'), 'primary', 'plus')}${btn('workertask', t('Tâche worker'), '', 'pin')}<button class="btn" data-go="#/herd/tasks">${t('Tâches des animaux')}</button><button class="btn" data-week>${t('Résumé de la semaine')}</button>`)}
        <dl class="kpi-strip four">
          <div><dt>${t('Total des tâches')}</dt><dd>${fmt.int(t0.total)}</dd></div>
          <div><dt>${t('Tâches ouvertes')}</dt><dd>${fmt.int(t0.open)}</dd></div>
          <div><dt>${t('En retard')}</dt><dd style="color:${t0.overdue ? 'var(--red)' : 'inherit'}">${fmt.int(t0.overdue)}</dd></div>
          <div><dt>${t('Terminées')}</dt><dd>${fmt.int(t0.done)}</dd></div>
        </dl>
        ${section(t('Tâches par animal'), html`
          <div class="table-wrap"><table class="t"><thead><tr>
            <th>${t('Catégorie')}</th><th class="n">${t('Total')}</th><th class="n">${t('À faire')}</th><th class="n">${t('En retard')}</th><th class="n">${t('Terminées')}</th><th class="n">${t('Worker')}</th><th></th>
          </tr></thead><tbody>
            ${st.rows.map(([k, c]) => html`<tr class="static">
              <td><b>${this._kindLabel(k)}</b></td>
              <td class="n">${fmt.int(c.total)}</td>
              <td class="n">${fmt.int(c.open)}</td>
              <td class="n" style="color:${c.overdue ? 'var(--red)' : 'inherit'}">${fmt.int(c.overdue)}</td>
              <td class="n">${fmt.int(c.done)}</td>
              <td class="n">${fmt.int(c.workers)}</td>
              <td class="n"><button class="btn small primary" data-task-target="${this._taskTarget(k)}">${t('Voir les tâches')}</button></td>
            </tr>`)}
          </tbody></table></div>
        `)}
        ${section(t('Toutes les tâches'), allRows.length ? html`
          <div class="table-wrap"><table class="t"><thead><tr><th>${t('Échéance')}</th><th>${t('Animal')}</th><th>${t('Type')}</th><th>${t('Tâche')}</th><th>${t('Statut')}</th><th></th></tr></thead><tbody>
            ${allRows.slice(0, 80).map(x => {
              const k = x.source === 'special' ? 'herd' : (x.animal_type || 'other');
              const days = fmt.days(x.due_date);
              const isHerd = k === 'herd';
              const number = x.animal_number || x.number || '';
              const animal = isHerd
                ? t('Troupeau')
                : (number ? html`<a class="tag sm p-open" style="pointer-events:auto" href="#/animal/${x.animal_type}/${x.animal_id}">${number}</a>` : '—');
              return html`<tr class="static">
                <td class="${days < 0 && !x.completed ? 'n' : ''}" style="${days < 0 && !x.completed ? 'color:var(--red)' : ''}">${fmt.date(x.due_date)}</td>
                <td>${animal}</td>
                <td>${this._kindLabel(k)}</td>
                <td><b>${x.title}</b>${x.details ? html` <span class="muted">· ${x.details}</span>` : ''}</td>
                <td><span class="badge-soft ${x.completed ? 'ok' : days < 0 ? 'bad' : 'warn'}">${x.completed ? t('Terminée') : days < 0 ? t('En retard') : t('À faire')}</span></td>
                <td class="n"><button class="btn small primary" data-task-target="${this._taskTarget(k)}">${t('Voir les tâches')}</button></td>
              </tr>`;
            })}
          </tbody></table></div>
        ` : html`<p class="muted">${t('Aucune tâche')}</p>`)}
        ${section(t('Tâches worker'), d.tasks.some(x => x.source === 'special') ? html`
          <div class="table-wrap"><table class="t"><thead><tr><th>${t('Échéance')}</th><th>${t('Tâche')}</th><th>${t('Statut')}</th><th>${t('Worker')}</th></tr></thead><tbody>
            ${d.tasks.filter(x => x.source === 'special').map(x => html`<tr class="static">
              <td>${fmt.date(x.due_date)}</td>
              <td><b>${x.title}</b>${x.details ? html` <span class="muted">· ${x.details}</span>` : ''}</td>
              <td><span class="badge-soft ${x.completed ? 'ok' : 'warn'}">${x.completed ? t('Terminée') : t('En attente du worker')}</span></td>
              <td>${x.completed_by ? html`<b>${x.completed_by}</b>` : (x.worker ? t('Pour {w}', { w: x.worker }) : t('Envoyée aux tablettes'))}</td>
            </tr>`)}
          </tbody></table></div>` : html`<p class="muted">${t('Aucune tâche worker.')}</p>`)}
      `;
    },
    listView(d, embedded) {
      let rows = d.tasks.filter(x => d.kind === 'herd' ? (x.animal_type === 'herd') : x.animal_type === d.kind);
      const open = rows.filter(x => !x.completed).length;
      const overdue = rows.filter(x => !x.completed && fmt.days(x.due_date) < 0).length;
      const weekEndD = new Date(fmt.parse(GT.today()).getTime() + 7 * 86400000);
      const weekEnd = `${weekEndD.getFullYear()}-${String(weekEndD.getMonth() + 1).padStart(2, '0')}-${String(weekEndD.getDate()).padStart(2, '0')}`;
      const week = rows.filter(x => !x.completed && x.due_date && x.due_date >= GT.today() && x.due_date <= weekEnd).length;
      const title = `${t('Tâches')} — ${this._kindLabel(d.kind)}`;
      const actions = html`${embedded === true ? '' : html`<button class="btn" data-task-back>← ${t('Statistiques des tâches')}</button>`}${btn('task', t('Nouvelle tâche'), 'primary', 'plus')}${btn('workertask', t('Tâche worker'), '', 'pin')}<button class="btn" data-week>${t('Résumé de la semaine')}</button>`;
      return html`${embedded === true ? html`<div class="toolbar">${actions}</div>` : head(title, t('Soins, contrôles et rappels du troupeau.'), actions)}
        <dl class="kpi-strip three"><div><dt>${t('Tâches ouvertes')}</dt><dd>${fmt.int(open)}</dd></div><div><dt>${t('En retard')}</dt><dd style="color:${overdue ? 'var(--red)' : 'inherit'}">${fmt.int(overdue)}</dd></div><div><dt>${t('Cette semaine')}</dt><dd>${fmt.int(week)}</dd></div></dl>
        <div class="toolbar"><input class="field-in" id="tq" type="search" placeholder="${t('Filtrer les tâches')}" aria-label="${t('Filtrer les tâches')}">
          <select class="field-in" id="tf" aria-label="${t('Statut')}"><option value="open">${t('À faire')}</option><option value="all">${t('Toutes')}</option><option value="done">${t('Terminées')}</option><option value="overdue">${t('En retard')}</option></select></div>
        <div class="table-wrap" id="ttable">${this.table(rows)}</div>`;
    },
    table(rows) {
      const num = x => x.number || x.animal_number || '';
      if (!rows.length) return GT.empty(t('Aucune tâche'), t('Ajoutez une tâche avec le bouton ci-dessus.'));
      return html`<table class="t"><thead><tr><th>${t('Échéance')}</th><th>${t('Animal')}</th><th>${t('Tâche')}</th><th>${t('Détails')}</th><th>${t('Statut')}</th><th></th></tr></thead><tbody>
        ${rows.map(x => { const days = fmt.days(x.due_date), spec = x.source === 'special', waiting = spec && !x.completed; return html`<tr class="static"><td class="${days < 0 && !x.completed && !waiting ? 'n' : ''}" style="${days < 0 && !x.completed && !waiting ? 'color:var(--red)' : ''}">${fmt.date(x.due_date)}</td>
          <td>${(spec || x.animal_type === 'herd') ? t('Troupeau') : (num(x) ? html`<a class="tag sm p-open" style="pointer-events:auto" href="#/animal/${x.animal_type}/${x.animal_id}">${num(x)}</a>` : '—')}</td>
          <td><b>${x.title}</b>${spec ? html` <span class="badge-soft ${waiting ? 'warn' : 'ok'}" style="margin-inline-start:6px">${waiting ? t('Worker · en attente') : t('Worker')}</span>` : ''}</td>
          <td>${spec
            ? (x.completed_by
              ? html`<b>${x.completed_by}</b>${x.details ? html` <span class="muted">· ${x.details}</span>` : ''}`
              : html`${x.details ? html`${x.details}<br>` : ''}<span class="muted">${x.worker ? t('Pour {w}', { w: x.worker }) : t('Envoyée aux tablettes')}</span>`)
            : html`${x.details || '—'}${x.completed_by ? html` <span class="muted">· <b>${x.completed_by}</b></span>` : ''}`}</td>
          <td><span class="badge-soft ${x.completed ? 'ok' : days < 0 ? 'bad' : 'warn'}">${waiting ? t('En attente du worker') : x.completed ? t('Terminée') : days < 0 ? t('En retard') : t('À faire')}</span></td>
          <td class="n"><div class="row-actions">${spec ? (waiting ? html`<button class="btn small ghost" data-delspec="${x.id}">${t('Supprimer')}</button>` : '') : html`${x.completed ? '' : html`<button class="btn small" data-done="${x.id}">${t('Terminer')}</button>`}<button class="btn small" data-edit="${x.id}">${t('Modifier')}</button><button class="btn small ghost" data-del="${x.id}">${t('Supprimer')}</button>`}</div></td></tr>`; })}</tbody></table>`;
    },
    bind(root, d) {
      root.querySelectorAll('[data-task-target]').forEach(b => {
        b.onclick = () => { location.hash = b.dataset.taskTarget; };
      });
      root.querySelectorAll('[data-task-kind]').forEach(b => {
        b.onclick = () => { location.hash = '#/tasks/' + b.dataset.taskKind; };
      });
      const back = $('[data-task-back]', root);
      if (back) back.onclick = () => { location.hash = '#/tasks'; };
      const week = $('[data-week]', root);
      if (week) week.onclick = () => {
        const d0 = fmt.parse(GT.today()), d1 = new Date(d0.getFullYear(), d0.getMonth(), d0.getDate() + 7);
        const end = `${d1.getFullYear()}-${String(d1.getMonth() + 1).padStart(2, '0')}-${String(d1.getDate()).padStart(2, '0')}`;
        const rows = d.tasks.filter(x => !x.completed && x.due_date >= GT.today() && x.due_date <= end)
          .filter(x => d.kind === 'stats' || (d.kind === 'herd' ? x.animal_type === 'herd' : x.animal_type === d.kind))
          .sort((a, b) => String(a.due_date).localeCompare(String(b.due_date)))
          .map(x => [fmt.date(x.due_date), x.animal_number || (x.animal_type === 'herd' ? t('Troupeau') : '—'), x.title, x.details || '']);
        GT.printTable(t('Résumé hebdomadaire'), t('{n} tâche(s) cette semaine', { n: rows.length }),
          [t('Date'), t('Animal'), t('Tâche'), t('Détails')], rows, false);
      };
      if (d.kind === 'stats') return;
      const wrap = $('#ttable', root), q = $('#tq', root), f = $('#tf', root);
      const draw = () => {
        const term = (q.value || '').toLowerCase(), mode = f.value;
        let rows = d.tasks.filter(x => d.kind === 'herd' ? (x.animal_type === 'herd') : x.animal_type === d.kind);
        if (term) rows = rows.filter(x => [x.title, x.details, x.animal_number].filter(Boolean).join(' ').toLowerCase().includes(term));
        if (mode === 'open') rows = rows.filter(x => !x.completed);
        else if (mode === 'done') rows = rows.filter(x => x.completed);
        else if (mode === 'overdue') rows = rows.filter(x => !x.completed && fmt.days(x.due_date) < 0);
        rows.sort((a, b) => (a.completed - b.completed) || String(a.due_date || '').localeCompare(String(b.due_date || '')));
        wrap.innerHTML = this.table(rows).s;
      };
      q.addEventListener('input', draw); f.addEventListener('change', draw); draw();
      wrap.addEventListener('click', async e => {
        const done = e.target.closest('[data-done]');
        if (done) { try { await call('complete_task', +done.dataset.done); GT.toast(t('Tâche terminée.'), { undo: true }); GT.refresh(); GT.loadBadge(); } catch (er) { GT.toast(er.message, { error: true }); } return; }
        const delSpec = e.target.closest('[data-delspec]');
        if (delSpec) {
          if (!await GT.confirm(t('Supprimer cette tâche worker ? Elle sera retirée des tablettes.'), { danger: true, ok: t('Supprimer') })) return;
          try { await call('delete_special_task', +delSpec.dataset.delspec); GT.toast(t('Tâche supprimée.'), { undo: true }); GT.refresh(); } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }
        const edit = e.target.closest('[data-edit]');
        if (edit) { const row = d.tasks.find(x => String(x.id) === edit.dataset.edit); if (row) recordForm(d.spec, row); return; }
        const del = e.target.closest('[data-del]');
        if (del) {
          if (!await GT.confirm(t('Supprimer cette tâche ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await call('delete_record', 'care_tasks', +del.dataset.del); GT.toast(t('Tâche supprimée.'), { undo: true }); GT.refresh(); } catch (er) { GT.toast(er.message, { error: true }); }
        }
      });
    },
  };

  P.finance = {
    title: () => t('Coûts et finances'),
    _scope: 'all',
    _dateFrom: '',
    _dateTo: '',
    async load() {
      const df = P.finance._dateFrom || null;
      const dt = P.finance._dateTo || null;
      const sc = P.finance._scope || 'all';
      const [data, txSpec, paySpec, analytics, cat] = await Promise.all([
        call('finance'),
        call('form_spec', 'transactions'),
        call('form_spec', 'milk_center_payments'),
        call('finance_analytics', df, dt, sc).catch(() => null),
        call('catalog_state').catch(() => null),
      ]);
      return Object.assign({}, data, { txSpec, paySpec, analytics, catalog: cat });
    },
    view(d) {
      const t0 = d.totals;
      const an = d.analytics || null;
      const sc = P.finance._scope || 'all';
      const catSp = (d.catalog && d.catalog.animal_types) || [];
      const catCr = (d.catalog && d.catalog.crop_types) || [];
      const spLabel = s => I18N.lang === 'ar' ? (s.name_ar || s.name_fr || s.code) : (s.name_fr || s.name_ar || s.code);
      const rev = an ? an.revenue : t0.revenue;
      const exp = an ? an.expenses : t0.cost;
      const margin = an ? an.profit : t0.margin;
      const buckets = (an && an.by_bucket) || [];
      return html`${head(t('Coûts et finances'), t('Résultat global, analytique par espèce ou culture et opérations.'), html`
        <button class="btn primary" data-add-tx>${icon('plus')}${t('Nouvelle opération')}</button>
        <button class="btn" data-add-pay>${t('Paiement du lait')}</button>
        <button class="btn" data-print>${t('Imprimer')}</button>`)}
        <div class="dash-filter-bar">
          <div class="fld-inline">
            <label for="fin-scope">${t('Périmètre')}</label>
            <select id="fin-scope" class="field-in">
              <option value="all" ${sc === 'all' ? raw('selected') : ''}>${t('Toute la ferme')}</option>
              <option value="species" ${sc === 'species' ? raw('selected') : ''}>${t('Tous les animaux')}</option>
              <option value="crop" ${sc === 'crop' ? raw('selected') : ''}>${t('Toutes les cultures')}</option>
              <option value="overhead" ${sc === 'overhead' ? raw('selected') : ''}>${t('Frais généraux')}</option>
              ${catSp.filter(s => s.enabled).map(s => html`<option value="species:${s.code}" ${sc === ('species:' + s.code) ? raw('selected') : ''}>${spLabel(s)}</option>`)}
              ${catCr.filter(cr => cr.enabled).map(cr => html`<option value="crop:${cr.code}" ${sc === ('crop:' + cr.code) ? raw('selected') : ''}>${spLabel(cr)}</option>`)}
            </select>
          </div>
          <div class="fld-inline"><label for="fin-from">${t('Du')}</label><input id="fin-from" type="date" class="field-in" value="${P.finance._dateFrom || ''}"></div>
          <div class="fld-inline"><label for="fin-to">${t('Au')}</label><input id="fin-to" type="date" class="field-in" value="${P.finance._dateTo || ''}"></div>
          <button type="button" class="btn small" data-fin-apply>${t('Appliquer')}</button>
          ${(P.finance._dateFrom || P.finance._dateTo || sc !== 'all') ? html`<button type="button" class="btn small ghost" data-fin-reset>${t('Réinitialiser')}</button>` : ''}
        </div>
        <div id="finance-intervention-slot"></div>
        <dl class="kpi-strip three"><div><dt>${t('Recettes')}</dt><dd>${fmt.int(rev)}<small>${t('DA')}</small></dd></div><div><dt>${t('Dépenses')}</dt><dd>${fmt.int(exp)}<small>${t('DA')}</small></dd></div><div><dt>${t('Marge nette')}</dt><dd style="color:${margin < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(margin)}<small>${t('DA')}</small></dd></div></dl>
        ${buckets.length ? section(t('Analytique par espèce & culture'), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Périmètre')}</th><th>${t('Branche')}</th><th class="n">${t('Recettes')}</th><th class="n">${t('Dépenses')}</th><th class="n">${t('Marge')}</th></tr></thead><tbody>
          ${buckets.map(b => html`<tr class="static"><td>${t(b.scope === 'crop' ? 'Culture' : b.scope === 'overhead' ? 'Frais généraux' : 'Espèce')}</td><td><b>${t(b.code)}</b></td><td class="n">${fmt.int(b.revenue)}</td><td class="n">${fmt.int(b.expenses)}</td><td class="n" style="color:${b.profit < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(b.profit)}</td></tr>`)}</tbody></table></div>`) : ''}
        ${section(t('Résultat par mois'), d.months.length ? html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Mois')}</th><th class="n">${t('Recettes')}</th><th class="n">${t('Dépenses')}</th><th class="n">${t('Marge')}</th></tr></thead><tbody>
          ${d.months.map(m => html`<tr class="static"><td>${m.month}</td><td class="n">${fmt.int(m.revenue)}</td><td class="n">${fmt.int(m.cost)}</td><td class="n" style="color:${m.margin < 0 ? 'var(--red)' : 'inherit'}">${fmt.int(m.margin)}</td></tr>`)}</tbody></table></div>` : GT.empty(t('Aucune donnée financière'), t('Ajoutez une opération ou un paiement.')))}
        <div class="cols two" style="margin-top:24px">
          ${panel(t('Marge par vache'), d.margins.length ? html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Vache')}</th><th class="n">${t('Litres')}</th><th class="n">${t('Recette')}</th><th class="n">${t('Coût')}</th><th class="n">${t('Marge')}</th></tr></thead><tbody>
            ${d.margins.slice().sort((a, b) => b.margin - a.margin).slice(0, 7).map(m => html`<tr class="static"><td><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${m.id}">${m.number}</a></td><td class="n">${fmt.num(m.liters)}</td><td class="n">${fmt.int(m.revenue)}</td><td class="n">${fmt.int(m.cost)}</td><td class="n" style="color:${m.margin < 0 ? 'var(--red)' : 'inherit'}">${fmt.int(m.margin)}</td></tr>`)}</tbody></table></div>` : html`<p class="muted">${t('Aucun paiement laitier enregistré.')}</p>`,
            { cls: 'fixed-sm', aside: d.margins.length ? `${d.margins.length}` : '', foot: moreBtn('fin-margins', d.margins.length, 7) })}
          ${panel(t('Vaches à surveiller'), d.ranking.length ? html`${d.ranking.slice(0, 6).map(r => html`<div class="row-line"><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${r.id}">${r.number}</a><div class="grow"><b>${r.avg != null ? t('{v} L/j', { v: fmt.num(r.avg) }) : t('Pas de lait')}</b><div class="sub">${t('{n} IA · {m} problème(s)', { n: r.services, m: r.issues })}</div></div><span class="badge-soft ${r.score > 3 ? 'bad' : r.score ? 'warn' : 'ok'}">${t('Score {n}', { n: r.score })}</span></div>`)}` : html`<p class="muted">${t('Aucune vache.')}</p>`,
            { cls: 'fixed-sm', aside: d.ranking.length ? `${d.ranking.length}` : '', foot: moreBtn('fin-watch', d.ranking.length, 6) })}
        </div>
        ${section(t('Transactions'), d.transactions.length ? html`<div class="table-wrap" id="tx-table"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Catégorie')}</th><th>${t('Périmètre')}</th><th>${t('Animal')}</th><th>${t('Description')}</th><th class="n">${t('Montant (DA)')}</th><th></th></tr></thead><tbody>
          ${d.transactions.slice(0, 60).map(x => html`<tr class="static"><td>${fmt.date(x.day)}</td><td>${t(x.category)}</td><td>${x.animal_type_code || x.crop_type_code || t(x.scope || 'species')}</td><td>${x.animal_type === 'herd' || x.animal_number === 'Troupeau' || x.animal_number === 'القطيع' ? t('Troupeau') : (x.animal_number || '—')}</td><td>${x.description || '—'}</td><td class="n">${fmt.int(x.amount)}</td>
            <td class="n"><div class="row-actions"><button class="btn small" data-edit-tx="${x.id}">${t('Modifier')}</button><button class="btn small ghost" data-del-tx="${x.id}">${t('Supprimer')}</button></div></td></tr>`)}</tbody></table></div>` : GT.empty(t('Aucune opération'), t('Ajoutez une dépense ou une recette.')))}
        ${section(t('Paiements du lait'), d.payments.length ? html`<div class="table-wrap" id="pay-table"><table class="t"><thead><tr><th>${t('Date')}</th><th class="n">${t('Litres')}</th><th class="n">${t('Prix/L (DA)')}</th><th class="n">${t('Reçu (DA)')}</th><th>${t('Référence')}</th><th></th></tr></thead><tbody>
          ${d.payments.slice(0, 40).map(x => html`<tr class="static"><td>${fmt.date(x.day)}</td><td class="n">${fmt.num(x.liters)}</td><td class="n">${fmt.num(x.price_per_liter, 2)}</td><td class="n">${fmt.int(x.amount_paid)}</td><td>${x.details || '—'}</td>
            <td class="n"><div class="row-actions"><button class="btn small" data-edit-pay="${x.id}">${t('Modifier')}</button><button class="btn small ghost" data-del-pay="${x.id}">${t('Supprimer')}</button></div></td></tr>`)}</tbody></table></div>` : GT.empty(t('Aucun paiement'), t('Saisissez les livraisons et paiements du centre laitier.')))}`;
    },
    bind(root, d) {
      const finApply = $('[data-fin-apply]', root);
      if (finApply) finApply.onclick = () => {
        P.finance._scope = ($('#fin-scope', root) || {}).value || 'all';
        P.finance._dateFrom = ($('#fin-from', root) || {}).value || '';
        P.finance._dateTo = ($('#fin-to', root) || {}).value || '';
        GT.refresh();
      };
      const finReset = $('[data-fin-reset]', root);
      if (finReset) finReset.onclick = () => {
        P.finance._scope = 'all'; P.finance._dateFrom = ''; P.finance._dateTo = ''; GT.refresh();
      };
      const txById = id => d.transactions.find(x => String(x.id) === id);
      const payById = id => d.payments.find(x => String(x.id) === id);
      $('[data-add-tx]', root).onclick = () => recordForm(d.txSpec, null, { noun: t('opération') });
      $('[data-add-pay]', root).onclick = () => recordForm(d.paySpec, null, { noun: t('paiement du lait') });
      $('[data-print]', root).onclick = () => GT.printTable(t('Coûts et finances'), t('Situation actuelle'), [t('Date'), t('Catégorie'), t('Animal'), t('Montant (DA)')],
        d.transactions.slice(0, 80).map(x => [fmt.date(x.day), t(x.category), x.animal_type === 'herd' || x.animal_number === 'Troupeau' || x.animal_number === 'القطيع' ? t('Troupeau') : (x.animal_number || ''), fmt.int(x.amount)]), true);
      const txWrap = $('#tx-table', root), payWrap = $('#pay-table', root);
      if (txWrap) txWrap.addEventListener('click', async e => {
        const edit = e.target.closest('[data-edit-tx]');
        if (edit) { const row = txById(edit.dataset.editTx); if (row) recordForm(d.txSpec, row); return; }
        const del = e.target.closest('[data-del-tx]');
        if (del) { if (!await GT.confirm(t('Supprimer cette opération ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await call('delete_record', 'transactions', +del.dataset.delTx); GT.toast(t('Opération supprimée.'), { undo: true }); GT.refresh(); } catch (er) { GT.toast(er.message, { error: true }); } }
      });
      if (payWrap) payWrap.addEventListener('click', async e => {
        const edit = e.target.closest('[data-edit-pay]');
        if (edit) { const row = payById(edit.dataset.editPay); if (row) recordForm(d.paySpec, row); return; }
        const del = e.target.closest('[data-del-pay]');
        if (del) { if (!await GT.confirm(t('Supprimer ce paiement ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await call('delete_record', 'milk_center_payments', +del.dataset.delPay); GT.toast(t('Paiement supprimé.'), { undo: true }); GT.refresh(); } catch (er) { GT.toast(er.message, { error: true }); } }
      });
      root.addEventListener('click', e => {
        const more = e.target.closest('[data-more]');
        if (!more) return;
        if (more.dataset.more === 'fin-margins') {
          const sorted = d.margins.slice().sort((a, b) => b.margin - a.margin);
          GT.openListModal(t('Liste complète — {t}', { t: t('Marge par vache') }),
            `<div class="table-wrap"><table class="t"><thead><tr><th>${esc(t('Vache'))}</th><th class="n">${esc(t('Litres'))}</th><th class="n">${esc(t('Recette'))}</th><th class="n">${esc(t('Coût'))}</th><th class="n">${esc(t('Marge'))}</th></tr></thead><tbody>${sorted.map(m => html`<tr class="static"><td><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${m.id}">${m.number}</a></td><td class="n">${fmt.num(m.liters)}</td><td class="n">${fmt.int(m.revenue)}</td><td class="n">${fmt.int(m.cost)}</td><td class="n" style="color:${m.margin < 0 ? 'var(--red)' : 'inherit'}">${fmt.int(m.margin)}</td></tr>`.s).join('')}</tbody></table></div>`, true);
        } else if (more.dataset.more === 'fin-watch') {
          GT.openListModal(t('Liste complète — {t}', { t: t('Vaches à surveiller') }),
            d.ranking.map(r => html`<div class="row-line"><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${r.id}">${r.number}</a><div class="grow"><b>${r.avg != null ? t('{v} L/j', { v: fmt.num(r.avg) }) : t('Pas de lait')}</b><div class="sub">${t('{n} IA · {m} problème(s)', { n: r.services, m: r.issues })}</div></div><span class="badge-soft ${r.score > 3 ? 'bad' : r.score ? 'warn' : 'ok'}">${t('Score {n}', { n: r.score })}</span></div>`.s).join(''), true);
        }
      });
      if (GT.runInterventions && d.totals && d.totals.revenue > 0) {
        const feedCats = (d.transactions || []).filter(x => /alim|feed|concentr|fourr/i.test(String(x.category || '')));
        const feedCost = feedCats.reduce((s, x) => s + Number(x.amount || 0), 0);
        const share = Math.round((feedCost / d.totals.revenue) * 1000) / 10;
        GT.runInterventions('expense_save', { feed_cost_share_pct: share }, $('#finance-intervention-slot', root));
      }
    },
  };

  P.audit = {
    title: () => t('Journal des modifications'),
    load: () => call('audit', 500),
    view(d) {
      return html`${head(t('Journal des modifications'), t('{n} opération(s) récentes, avec possibilité de revenir en arrière.', { n: d.count }), html`<button class="btn" data-print>${t('Imprimer')}</button>`)}
        <div class="toolbar"><input class="field-in" id="aq" type="search" placeholder="${t('Rechercher')}" aria-label="${t('Rechercher')}">
          <select class="field-in" id="at" aria-label="${t('Table')}"><option value="">${t('Toutes les tables')}</option>${Array.from(new Set(d.rows.map(r => r.table))).sort().map(x => html`<option value="${x}">${x}</option>`)}</select>
          <select class="field-in" id="aa" aria-label="${t('Action')}"><option value="">${t('Toutes les actions')}</option>${Array.from(new Set(d.rows.map(r => r.action))).sort().map(x => html`<option value="${x}">${x}</option>`)}</select></div>
        <div class="table-wrap"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Table')}</th><th>${t('Action')}</th><th>${t('Avant')}</th><th>${t('Après')}</th><th>${t('Utilisateur')}</th></tr></thead><tbody id="abody">
          ${d.rows.map((r, i) => html`<tr class="audit-row" data-audit="${i}"><td>${r.created}</td><td>${r.table}${r.row_id !== '—' ? html` <span class="muted">#${r.row_id}</span>` : ''}</td><td>${r.action}</td><td><div class="audit-preview">${r.before}</div></td><td><div class="audit-preview">${r.after}</div></td><td>${r.user || '—'}</td></tr>`)}</tbody></table></div>
        <p class="table-note">${t('Cliquez sur une ligne pour voir le détail complet.')}</p>`;
    },
    bind(root, d) {
      const body = $('#abody', root), q = $('#aq', root), tf = $('#at', root), af = $('#aa', root);
      const draw = () => {
        const term = (q.value || '').toLowerCase(), table = tf.value, action = af.value;
        const rows = d.rows.map((r, i) => ({ r, i })).filter(({ r }) => (!table || r.table === table) && (!action || r.action === action)
          && (!term || [r.table, r.action, r.user, r.before, r.after].filter(Boolean).join(' ').toLowerCase().includes(term)));
        body.innerHTML = rows.map(({ r, i }) => `<tr class="audit-row" data-audit="${i}"><td>${esc(r.created)}</td><td>${esc(r.table)}${r.row_id !== '—' ? ` <span class="muted">#${esc(r.row_id)}</span>` : ''}</td><td>${esc(r.action)}</td><td><div class="audit-preview">${esc(r.before)}</div></td><td><div class="audit-preview">${esc(r.after)}</div></td><td>${esc(r.user || '—')}</td></tr>`).join('');
      };
      q.addEventListener('input', draw); tf.addEventListener('change', draw); af.addEventListener('change', draw);
      const show = i => {
        const r = d.rows[i]; if (!r) return;
        const block = (label, text) => text ? `<h3>${esc(label)}</h3><pre>${esc(text)}</pre>` : '';
        GT.infoDialog(`${r.table} — ${r.action}`,
          `<p class="muted">${esc(r.created)}${r.user ? ' · ' + esc(r.user) : ''}</p>${block(t('Avant'), r.before_full)}${block(t('Après'), r.after_full)}`, { wide: true });
      };
      body.addEventListener('click', e => { const tr = e.target.closest('[data-audit]'); if (tr) show(+tr.dataset.audit); });
      $('[data-print]', root).onclick = () => GT.printTable(t('Journal des modifications'), t('{n} opérations', { n: d.count }), [t('Date'), t('Table'), t('Action'), t('Avant'), t('Après'), t('Utilisateur')],
        d.rows.map(r => [r.created, r.table, r.action, r.before, r.after, r.user || '']), true);
    },
  };

})();
