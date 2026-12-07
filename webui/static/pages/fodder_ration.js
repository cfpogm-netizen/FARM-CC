/* Pages Ration & Parcs — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, $$, tag, icon, P, call, num, head, btn, section, panel, moreBtn, recordForm, rationKpisHtml, rationProposalHtml, rationReportSectionHtml, fdUnit } = PageCommon;

  P.ration = {
    title: () => t('Rationnement'),
    _showAll: false,
    _proposal: null,
    _liveReport: null,
    async load(groupId) {
      P.ration._proposal = null;
      P.ration._liveReport = null;
      let data = await call('ration', groupId || null);
      if (!data.selected && data.groups && data.groups.length) data = await call('ration', data.groups[0].id);
      const [feedSpec, groupSpec] = await Promise.all([call('form_spec', 'feeds'), call('form_spec', 'cow_groups')]);
      return Object.assign({}, data, { feedSpec, groupSpec });
    },
    view(d) {
      const s = d.summary || {}, g = d.selected, r = P.ration._liveReport || d.report, gn = d.group_needs || {};
      const isNursrie = !!(g && (g.is_nursrie || String(g.id).toUpperCase() === 'NURSRIE'));
      const recommended = {};
      ((r && r.per_feed) || []).forEach(f => { recommended[f.id] = f.kg_brut; });

      const allEligibleFeeds = isNursrie ? (d.feeds || []) : (d.feeds || []).filter(f => f.for_cows !== false);
      const stockedFeeds = allEligibleFeeds.filter(f => !!f.in_stock);
      const shownFeeds = P.ration._showAll ? allEligibleFeeds : stockedFeeds;
      const dryMandatory = !!(g && (g.dry_mandatory_active || (r && r.dry_mandatory_vl14)));

      return html`${head(t('Rationnement'), t('Besoins du groupe, mélange optimal et coût alimentaire.'), html`
        <button class="btn primary" data-save-ration>${t('Enregistrer la ration')}</button><button class="btn" data-recalc-mix>${t('Recalculer le mélange')}</button><button class="btn" data-apply>${t('Appliquer les quantités')}</button>
        <button class="btn" data-suggest-adj>${t('Proposer un ajustement')}</button>
        <button class="btn" data-feed-cost>${t('Calculer le coût')}</button><button class="btn" data-go="#/fodder">${t('Stock des fourrages')}</button><button class="btn" data-import-feeds>${t('Importer des analyses')}</button><button class="btn" data-print>${t('Imprimer')}</button>`)}
        ${(globalThis.FarmLegoBlocks && globalThis.FarmLegoBlocks.renderCowsSectionBar) ? globalThis.FarmLegoBlocks.renderCowsSectionBar('nutrition') : ''}
        <div class="toolbar">
          <label for="rgroup"><b>${t('Groupe')}</b></label>
          <select class="field-in" id="rgroup">${d.groups.map(x => html`<option value="${x.id}" ${g && String(x.id) === String(g.id) ? raw('selected') : ''}>${x.is_nursrie ? 'NURSRIE — ' + (x.physio_state_label || t('Veaux')) : x.name}${!x.is_nursrie && x.milk_target != null ? ' — ' + x.milk_target + ' ' + t('L/j') : ''}</option>`)}</select>
          ${g ? html`<span class="muted">${t('Poids {w} kg', { w: fmt.num(g.weight || 600, 0) })}${!isNursrie ? html` · ${t('Cible {n} L/j', { n: fmt.num(g.milk_target || 0, 1) })}` : ''}${g.intake_min && g.intake_max ? ' · ' + t('ingestion {a}–{b} kg MS', { a: fmt.num(g.intake_min, 1), b: fmt.num(g.intake_max, 1) }) : ''}${g.physio_state_label ? ' · ' + GT.labelText(g.physio_state_label) : ''}${g.phase_days && g.phase_days !== '—' ? ' (' + g.phase_days + ')' : ''}</span>${r && r.phase != null ? html`<span class="pill" title="${t('Règles de ration par phase appliquées au calcul. Modifiables dans Paramètres.')}" style="vertical-align:middle">${t('Règle de phase {n}', { n: r.phase })}</span>` : ''}${dryMandatory ? html`<span class="pill green" title="${t('Règle active dans Paramètres > Rationnement')}">${t('VL14 obligatoire (taries −60 j)')}</span>` : ''}${!isNursrie ? html`<button class="btn small" data-edit-group>${t('Modifier le groupe')}</button>` : html`<span class="pill">${t('{n} veau(x) dans NURSRIE', { n: fmt.int(g.occupied || 0) })}</span>`}` : ''}
          <button class="btn small" data-add-group>+ ${t('Ajouter un groupe')}</button>
        </div>
        ${g && gn.ufl != null ? html`
          <div class="note" style="margin-bottom:12px">
            <b>${isNursrie ? t('Besoins de croissance NURSRIE (C1)') : t('Besoins du groupe sélectionné')}</b> —
            <span>UFL : <b>${fmt.num(gn.ufl, 2)}</b></span> ·
            <span>PDIN : <b>${fmt.num(gn.pdin, 0)}</b></span> ·
            <span>PDIE : <b>${fmt.num(gn.pdie, 0)}</b></span> ·
            <span>Ca : <b>${fmt.num(gn.ca, 1)}</b></span> ·
            <span>P : <b>${fmt.num(gn.p, 1)}</b></span>
          </div>` : ''}
        <div id="ration-kpis">${rationKpisHtml(r, s)}</div>
        <div id="ration-intervention-slot"></div>
        ${section(t('Aliments disponibles'), html`
          <div class="toolbar" style="margin-bottom:10px">
            <span class="pill ${stockedFeeds.length >= 2 ? 'green' : 'warn'}">${t('{a} / {b} aliment(s) disponible(s) en stock (Stock > 0)', { a: fmt.int(stockedFeeds.length), b: fmt.int(allEligibleFeeds.length) })}</span>
            <label class="grow" style="display:inline-flex;align-items:center;cursor:pointer;font-size:13.5px">
              <input type="checkbox" style="margin-inline-end:6px" data-toggle-all-feeds ${P.ration._showAll ? raw('checked') : ''}>
              <span>${t('Afficher aussi les aliments sans stock (0)')}</span>
            </label>
            <button type="button" class="btn small" data-go="#/warehouse">${t('Ouvrir l’Entrepôt central')}</button>
          </div>
          ${shownFeeds.length ? html`
            <div class="table-wrap"><table class="t"><thead><tr>
              <th>${t('Aliment')}</th><th class="n">${t('Stock (unités)')}</th><th class="n">${t('Stock total (kg)')}</th><th class="n">${t('% MS')}</th><th class="n">${t('UFL')}</th><th class="n">${t('PDIN')}</th><th class="n">${t('PDIE')}</th><th class="n">${t('Prix / kg')}</th><th class="n">${t('Max / j (kg)')}</th><th>${t('Quantité (kg brut)')}</th><th></th>
            </tr></thead><tbody>
              ${shownFeeds.map(f => {
                const inStk = !!f.in_stock;
                const stkBadge = f.stock_units != null
                  ? html`${fmt.num(f.stock_units, 1)} <small class="muted">${fdUnit(f.unit)}</small>${!inStk ? html` <span class="pill red">${t('Rupture')}</span>` : ''}`
                  : '—';
                const qtyVal = inStk && recommended[f.id] != null
                  ? Math.round(recommended[f.id] * 100) / 100
                  : (inStk && f.qty != null ? f.qty : 0);
                return html`<tr class="static" style="${!inStk ? 'opacity:.58' : ''}">
                  <td><b>${f.display_name || f.name}</b></td>
                  <td class="n">${stkBadge}</td>
                  <td class="n">${f.stock_kg != null ? fmt.num(f.stock_kg, 0) : '—'}</td>
                  <td class="n">${fmt.num(f.ms, 0)}</td>
                  <td class="n">${fmt.num(f.ufl, 2)}</td>
                  <td class="n">${fmt.num(f.pdin, 0)}</td>
                  <td class="n">${fmt.num(f.pdie, 0)}</td>
                  <td class="n">${fmt.num(f.price, 1)}</td>
                  <td class="n">${f.max_qty != null ? fmt.num(f.max_qty, 2) : '—'}</td>
                  <td><input class="field-in" style="width:105px" data-feed="${f.id}" type="number" step="0.01" min="0" ${f.max_qty != null ? raw(`max="${f.max_qty}"`) : ''} value="${qtyVal}"></td>
                  <td class="n"><div class="row-actions"><button class="btn small" data-edit-feed="${f.id}">${t('Modifier')}</button></div></td>
                </tr>`;
              })}
            </tbody></table></div>`
            : html`<div class="empty-state">
                <b>${t('Aucun aliment en stock (Stock > 0) dans l’Entrepôt central.')}</b>
                <p class="muted">${t('Ajoutez vos aliments et leur stock dans l’Entrepôt central pour calculer automatiquement la meilleure ration.')}</p>
                <button type="button" class="btn primary" data-go="#/warehouse">${t('Ouvrir l’Entrepôt central')}</button>
              </div>`}
          <div class="form-foot"><span class="grow muted">${t('Les quantités sont en kg brut par animal et par jour. Toute modification recalcule la couverture en direct.')}</span><button class="btn" data-add-feed>${t('Ajouter un aliment')}</button></div>`)}
        <div id="ration-adj-panel">${rationProposalHtml(P.ration._proposal)}</div>
        <div id="ration-report-box">${rationReportSectionHtml(r, isNursrie)}</div>
        ${d.rations.length ? section(t('Rations enregistrées'), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Groupe')}</th><th>${t('Notes')}</th></tr></thead><tbody>${d.rations.map(x => html`<tr class="static"><td>${fmt.date(x.date)}</td><td>${x.group_name || '—'}</td><td>${x.notes ? t(x.notes) : '—'}</td></tr>`)}</tbody></table></div>`) : ''}`;
    },
    bind(root, d) {
      const g = d.selected;
      const isNursrie = !!(g && (g.is_nursrie || String(g.id).toUpperCase() === 'NURSRIE'));
      const quantities = () => {
        const out = {};
        $$('[data-feed]', root).forEach(el => {
          const val = Number(el.value);
          if (el.value !== '' && Number.isFinite(val) && val > 0) out[el.dataset.feed] = el.value;
        });
        return out;
      };
      const feedById = {};
      (d.feeds || []).forEach(f => { feedById[String(f.id)] = f; });

      const updateLivePanels = (liveRep) => {
        P.ration._liveReport = liveRep;
        const kpiBox = $('#ration-kpis', root);
        const repBox = $('#ration-report-box', root);
        if (kpiBox) kpiBox.innerHTML = rationKpisHtml(liveRep, d.summary).s;
        if (repBox) repBox.innerHTML = rationReportSectionHtml(liveRep, isNursrie).s;
        evalRationIntv(liveRep, quantities());
      };
      const renderProposal = (prop) => {
        P.ration._proposal = prop;
        const adjBox = $('#ration-adj-panel', root);
        if (adjBox) adjBox.innerHTML = rationProposalHtml(prop).s;
      };

      let liveTimer = null;
      const runLiveEvaluate = () => {
        if (!g) return;
        for (const el of $$('[data-feed]', root)) {
          if (el.value !== '' && Number(el.value) < 0) {
            el.style.borderColor = 'var(--red)';
            return;
          }
          const f = feedById[el.dataset.feed];
          if (f && f.max_qty != null && Number(el.value) > Number(f.max_qty)) {
            el.style.borderColor = 'var(--red)';
          } else {
            el.style.borderColor = '';
          }
        }
        clearTimeout(liveTimer);
        liveTimer = setTimeout(async () => {
          try {
            const res = await call('evaluate_ration', g.id, quantities());
            updateLivePanels(res);
          } catch (er) {
            GT.toast(er.message, { error: true });
          }
        }, 120);
      };

      $$('[data-feed]', root).forEach(el => el.addEventListener('input', runLiveEvaluate));

      const requestSuggestion = async () => {
        if (!g) { GT.alert(t('Vérification requise'), t('Sélectionnez un groupe.'), 'warning'); return; }
        try {
          const prop = await call('suggest_ration_adjustment', g.id, quantities());
          renderProposal(prop);
          const panel = $('#ration-adj-panel', root);
          if (panel) panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        } catch (er) {
          GT.toast(er.message, { error: true });
        }
      };

      root.addEventListener('click', async e => {
        if (e.target.closest('[data-suggest-adj]')) {
          await requestSuggestion();
          return;
        }
        if (e.target.closest('[data-confirm-adj]')) {
          const prop = P.ration._proposal;
          if (!prop || !prop.quantities) return;
          $$('[data-feed]', root).forEach(el => {
            const v = prop.quantities[String(el.dataset.feed)];
            el.value = v != null ? String(Math.round(Number(v) * 100) / 100) : '0';
            el.style.borderColor = '';
          });
          renderProposal(null);
          try {
            const res = await call('evaluate_ration', g.id, quantities());
            updateLivePanels(res);
            GT.toast(t('Proposition appliquée à la grille. Enregistrez ou appliquez si souhaité.'));
          } catch (er) {
            GT.toast(er.message, { error: true });
          }
          return;
        }
        if (e.target.closest('[data-dismiss-adj]')) {
          renderProposal(null);
        }
      });

      $('#rgroup', root).addEventListener('change', e => { location.hash = '#/ration/' + e.target.value; });
      const recalc = $('[data-recalc-mix]', root);
      if (recalc) recalc.onclick = async e => {
        const btnEl = e.currentTarget;
        await GT.withSaving(btnEl, async () => {
          P.ration._liveReport = null;
          P.ration._proposal = null;
          GT.rerender();
          GT.toast(t('Mélange recalculé.'));
        }, { label: t('Calcul du mélange…'), savedLabel: t('Recalculé') });
      };
      const togAll = $('[data-toggle-all-feeds]', root);
      if (togAll) togAll.onchange = () => { P.ration._showAll = !!togAll.checked; GT.rerender(); };
      $('[data-save-ration]', root).onclick = async e => {
        const btnEl = e.currentTarget;
        if (!d.selected) { GT.alert(t('Vérification requise'), t('Sélectionnez un groupe.'), 'warning'); return; }
        const ids = Object.keys(quantities());
        if (!ids.length) { GT.alert(t('Vérification requise'), t('Aucune quantité à enregistrer.'), 'warning'); return; }
        const curRep = P.ration._liveReport || d.report || {};
        const conflicts = (curRep.phase_conflicts || []).filter(Boolean);
        if (conflicts.length
          && !await GT.confirm(t('Des règles de phase ne sont pas respectées par ce mélange. Enregistrer la ration quand même ? Votre choix sera consigné dans l’historique.'), { danger: true })) return;
        await GT.withSaving(btnEl, async () => {
          await call('save_ration', d.selected.id, quantities(), GT.today(), '', conflicts.length ? conflicts : undefined);
          GT.toast(t('Ration enregistrée.'));
          if (GT.pollHeartbeat) setTimeout(() => GT.pollHeartbeat(false), 150);
          GT.rerender();
        }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
      };
      $('[data-apply]', root).onclick = async e => {
        const btnEl = e.currentTarget;
        const allQ = {}; $$('[data-feed]', root).forEach(el => { if (el.value !== '') allQ[el.dataset.feed] = el.value; });
        if (!Object.keys(allQ).length) { GT.alert(t('Vérification requise'), t('Aucune quantité à enregistrer.'), 'warning'); return; }
        if (!await GT.confirm(t('Appliquer ces quantités aux aliments du troupeau ?'))) return;
        await GT.withSaving(btnEl, async () => {
          await call('apply_ration', allQ);
          GT.toast(t('Quantités appliquées.'), { undo: true });
          if (GT.pollHeartbeat) setTimeout(() => GT.pollHeartbeat(false), 150);
          GT.rerender();
        }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
      };
      $('[data-feed-cost]', root).onclick = () => {
        if (!d.selected) { GT.alert(t('Vérification requise'), t('Sélectionnez un groupe.'), 'warning'); return; }
        if (!Object.keys(quantities()).length) { GT.alert(t('Vérification requise'), t('Aucune quantité à enregistrer.'), 'warning'); return; }
        GT.form({ title: t('Calculer le coût alimentaire'), values: { heads: '', days: 1, date_value: GT.today() }, fields: [
          { name: 'heads', type: 'number', label: t('Nombre de têtes'), required: true },
          { name: 'days', type: 'number', label: t('Nombre de jours'), required: true, step: '1' },
          { name: 'date_value', type: 'date', label: t('Date') }],
          onSubmit: async v => { await call('record_feed_cost', d.selected.id, quantities(), v.heads, v.days, v.date_value); },
          done: t('Coût alimentaire enregistré.') });
      };
      $('[data-add-feed]', root).onclick = () => recordForm(d.feedSpec, null, { noun: t('aliment') });
      const addGroup = $('[data-add-group]', root); if (addGroup) addGroup.onclick = () => recordForm(d.groupSpec, null, { noun: t('groupe') });
      const editGroup = $('[data-edit-group]', root); if (editGroup) editGroup.onclick = () => recordForm(d.groupSpec, d.selected, { noun: t('groupe') });
      const feedTable = root.querySelector('[data-feed]');
      if (feedTable) feedTable.closest('.table-wrap').addEventListener('click', e => {
        const edit = e.target.closest('[data-edit-feed]'); if (!edit) return;
        const row = d.feeds.find(f => String(f.id) === edit.dataset.editFeed); if (row) recordForm(d.feedSpec, row, { noun: t('aliment') });
      });
      $('[data-print]', root).onclick = () => {
        const rep = P.ration._liveReport || d.report;
        const rows = (rep && rep.per_feed && rep.per_feed.length)
          ? rep.per_feed.filter(f => Number(f.kg_brut || 0) > 0.005).map(f => [f.name, fmt.num(f.kg_brut, 2), fmt.num(f.kg_ms, 2), fmt.num(f.cost, 1)])
          : d.feeds.filter(f => f.in_stock).map(f => [f.display_name || f.name, fmt.num(f.qty, 2), fmt.num(f.ms_kg, 2), fmt.num(f.price, 2)]);
        GT.printTable(t('Rationnement'), d.selected ? d.selected.name : '', [t('Aliment'), t('kg brut / animal / jour'), t('kg MS'), t('Coût (DA)')], rows, false);
      };
      $('[data-import-feeds]', root).onclick = e => importCsv('feeds', e.currentTarget);

      function evalRationIntv(liveRep, qtyMap) {
        if (!GT.runInterventions || !g) return;
        const intvSlot = $('#ration-intervention-slot', root);
        let concKg = 0;
        let hasVl14 = false;
        Object.keys(qtyMap || {}).forEach(fid => {
          const val = Number(qtyMap[fid] || 0);
          if (val <= 0) return;
          const f = feedById[String(fid)];
          if (!f) return;
          const nm = String(f.name || f.display_name || '').toLowerCase();
          if (/vl|concentr|orge|ma[iï]s|soja|tourteau|son\b/i.test(nm) || String(f.category || '').toLowerCase() === 'concentrate') {
            concKg += val;
          }
          if (/vl\s*14/i.test(nm)) hasVl14 = true;
        });
        if (!Object.keys(qtyMap || {}).length && liveRep && Array.isArray(liveRep.per_feed)) {
          liveRep.per_feed.forEach(item => {
            const val = Number(item.kg_brut || 0);
            if (val <= 0) return;
            const nm = String(item.name || '').toLowerCase();
            if (/vl|concentr|orge|ma[iï]s|soja|tourteau|son\b/i.test(nm)) concKg += val;
            if (/vl\s*14/i.test(nm)) hasVl14 = true;
          });
        }
        const milkTarget = Number(g.milk_target || 0);
        const concRatio = (!isNursrie && milkTarget > 0) ? Math.round((concKg / milkTarget) * 100) / 100 : 0;
        const dryMand = !!(g.dry_mandatory_active || (liveRep && liveRep.dry_mandatory_vl14));
        const dryMissing = (dryMand && !hasVl14) ? 1 : 0;
        GT.runInterventions('ration_edit', {
          concentrate_milk_ratio: concRatio,
          dry_vl14_missing: dryMissing,
        }, intvSlot);
      }
      evalRationIntv(d.report || {}, quantities());
    },
  };

  P.pens = {
    title: () => t('Parcs'),
    async load() {
      const [data, groupSpec] = await Promise.all([call('pens'), call('form_spec', 'cow_groups')]);
      return Object.assign({}, data, { groupSpec });
    },
    view(d) {
      const pens = d.pens || [], groups = d.groups || [], occupied = pens.reduce((s, p) => s + (p.occupied || 0), 0);
      const byPen = {};
      d.animals.forEach(a => { const key = a.pen_id == null ? 'none' : String(a.pen_id); (byPen[key] = byPen[key] || []).push(a); });
      return html`${head(t('Parcs'), t('Un parc par groupe : chaque parc porte le nom de son groupe et contient ses vaches.'), html`
        <button class="btn primary" data-add-pen>${icon('plus')}${t('Nouveau groupe')}</button><button class="btn" data-move>${t('Déplacer une vache')}</button><button class="btn" data-print>${t('Imprimer')}</button>`)}
        ${(globalThis.FarmLegoBlocks && globalThis.FarmLegoBlocks.renderCowsSectionBar) ? globalThis.FarmLegoBlocks.renderCowsSectionBar('habitats') : ''}
        <dl class="kpi-strip three"><div><dt>${t('Parcs')}</dt><dd>${fmt.int(pens.length)}</dd></div><div><dt>${t('Groupes')}</dt><dd>${fmt.int(groups.length)}</dd></div><div><dt>${t('Animaux placés')}</dt><dd>${fmt.int(occupied)}</dd></div></dl>
        ${section(t('Groupes et parcs'), html`<div class="table-wrap" id="pen-table"><table class="t"><thead><tr><th>${t('Code')}</th><th>${t('Nom')}</th><th>${t('Période')}</th><th>${t('Jours (période)')}</th><th class="n">${t('Effectif')}</th><th></th></tr></thead><tbody>
          ${pens.length ? pens.map(p => html`<tr class="static"><td><b>${p.code}</b></td><td>${p.name || '—'}</td><td>${t(p.physio_state_label || '—')}</td><td>${p.phase_days || '—'}</td><td class="n">${fmt.int(p.occupied)}</td>
            <td class="n">${(p.is_nursrie || p.group_id == null) ? html`<span class="pill green">${t('Parc intégré · {n} j max', { n: fmt.int(p.nursrie_max_age_days || 90) })}</span>` : html`<div class="row-actions"><button class="btn small" data-edit-pen="${p.group_id}">${t('Modifier')}</button><button class="btn small ghost" data-del-pen="${p.group_id}">${t('Supprimer')}</button></div>`}</td></tr>`)
            : html`<tr class="static"><td colspan="6"><div class="empty-state">${t('Aucun groupe enregistré.')}</div></td></tr>`}</tbody></table></div>`)}
        ${pens.length ? section(t('Vaches par parc'), html`<div class="shed-grid">${pens.map(p => {
          const list = byPen[String(p.id)] || [];
          const SHED_LIMIT = 8;
          const penTitle = `${p.code}${p.name ? ' — ' + p.name : ''}`;
          return html`<article class="shed-bay">
            <div class="shed-roof" aria-hidden="true">
              <svg class="shed-roof-svg" viewBox="0 0 400 20" preserveAspectRatio="none">
                <polygon class="shed-gable" points="0,20 200,2 400,20"></polygon>
                <polyline class="shed-eaves" points="0,20 200,2 400,20"></polyline>
              </svg>
            </div>
            <div class="shed-head">
              <h3 title="${penTitle}">${penTitle}</h3>
              <span class="shed-count">${fmt.int(list.length)}</span>
            </div>
            ${GT.renderHabitatShape ? GT.renderHabitatShape(p.shape || 'rectangle', p.habitat_type || 'pen', p) : ''}
            <div class="shed-yard">
              ${list.length
                ? html`<div class="tag-row tight shed-tags">${list.slice(0, SHED_LIMIT).map(a => tag({ id: a.id, kind: a.kind || 'cow', number: a.number, phase: 'open' }, { size: 'sm', plain: 1 }))}</div>`
                : html`<p class="shed-empty">${t('Parc vide.')}</p>`}
            </div>
            <div class="shed-gate">
              <span class="shed-period">${t(p.physio_state_label || '—')}</span>
              <button type="button" class="btn small" data-edit-shape="${p.id}">${t('Forme / Dim.')}</button>
              ${list.length > SHED_LIMIT
                ? html`<button type="button" class="btn small shed-all-btn" data-more="pen-list:${p.id}">${t('Voir tout ({n})', { n: list.length })}</button>`
                : ''}
            </div>
          </article>`;
        })}</div>`) : ''}
        ${(byPen.none || []).length ? section(t('Vaches sans groupe'), panel('', html`<div class="tag-row tight">${byPen.none.slice(0, 14).map(a => tag({ id: a.id, kind: a.kind || 'cow', number: a.number, phase: 'open' }, { size: 'sm', plain: 1 }))}</div>`, { foot: moreBtn('pen-none', byPen.none.length, 14) }), byPen.none.length) : ''}`;
    },
    bind(root, d) {
      const byPen = {};
      d.animals.forEach(a => { const key = a.pen_id == null ? 'none' : String(a.pen_id); (byPen[key] = byPen[key] || []).push(a); });
      $('[data-add-pen]', root).onclick = () => recordForm(d.groupSpec, null, { noun: t('groupe') });
      $('[data-move]', root).onclick = () => GT.form({ title: t('Déplacer une vache'), wide: true, values: { animal_type: 'cow' }, fields: [
        { name: 'animal', type: 'animal', kinds: ['cow'], required: true },
        { name: 'group_id', type: 'choice', label: t('Groupe de destination'), required: true, choices: d.groups.map(g => ({ value: g.id, label: g.name })) }],
        onSubmit: v => call('assign_cow_group', +v.animal_id, +v.group_id), done: t('Vache déplacée.') });
      $('[data-print]', root).onclick = () => GT.printTable(t('Parcs'), t('Groupes et périodes'), [t('Code'), t('Nom'), t('Période'), t('Jours (période)'), t('Effectif')],
        d.pens.map(p => [p.code, p.name || '', p.physio_state_label || '', p.phase_days || '', p.occupied || 0]), false);
      $('#pen-table', root).addEventListener('click', async e => {
        const edit = e.target.closest('[data-edit-pen]');
        if (edit) { const group = d.groups.find(x => String(x.id) === edit.dataset.editPen); if (group) recordForm(d.groupSpec, group, { noun: t('groupe') }); return; }
        const del = e.target.closest('[data-del-pen]');
        if (del) { if (!await GT.confirm(t('Supprimer ce groupe ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await call('delete_record', 'cow_groups', +del.dataset.delPen); GT.toast(t('Groupe supprimé.'), { undo: true }); GT.refresh(); } catch (er) { GT.toast(er.message, { error: true }); } }
      });
      root.addEventListener('click', e => {
        const edSh = e.target.closest('[data-edit-shape]');
        if (edSh) {
          const p = d.pens.find(x => String(x.id) === edSh.dataset.editShape);
          if (!p) return;
          GT.form({
            title: `${p.code} — ${t("Forme & Dimensions de l'enclos")}`,
            values: Object.assign({ shape: 'rectangle', habitat_type: 'pen', capacity: p.capacity || 20 }, p),
            fields: [
              { name: 'shape', type: 'choice', label: t('Forme'), choices: [
                { value: 'rectangle', label: t('Rectangle') },
                { value: 'square', label: t('Carré') },
                { value: 'l_shape', label: t('Forme en L') },
                { value: 'circle_oval', label: t('Cercle / Ovale') },
              ] },
              { name: 'capacity', type: 'number', step: '1', label: t('Capacité') },
              { name: 'length_m', type: 'number', step: '0.1', label: t('Longueur (m)') },
              { name: 'width_m', type: 'number', step: '0.1', label: t('Largeur (m)') },
            ],
            onSubmit: v => call('save_habitat', Object.assign({}, p, v, { id: p.id, animal_type_code: 'cows', habitat_type: 'pen' })),
            done: t('Dimensions enregistrées.'),
          });
          return;
        }
        const more = e.target.closest('[data-more]');
        if (!more) return;
        const [kind, arg] = more.dataset.more.split(':');
        if (kind === 'pen-list') {
          const p = d.pens.find(x => String(x.id) === arg), list = byPen[arg] || [];
          const penLabel = p ? `${p.code}${p.name ? ' — ' + p.name : ''}` : t('Parc');
          const periodMeta = p && p.physio_state_label ? `<p class="muted" style="margin:0 0 8px">${esc(t(p.physio_state_label))}${p.phase_days ? ' · ' + esc(p.phase_days) : ''}</p>` : '';
          GT.openListModal(`${penLabel} (${fmt.int(list.length)})`,
            `${periodMeta}<div class="shed-modal-yard"><div class="tag-row tight">${list.map(a => tag({ id: a.id, kind: a.kind || 'cow', number: a.number, phase: 'open' }, { size: 'sm', plain: 1 }).s).join('')}</div></div>`, true);
        } else if (kind === 'pen-none') {
          const list = byPen.none || [];
          GT.openListModal(`${t('Vaches sans groupe')} (${list.length})`,
            `<div class="tag-row">${list.map(a => tag({ id: a.id, kind: a.kind || 'cow', number: a.number, phase: 'open' }, { size: 'sm', plain: 1 }).s).join('')}</div>`, true);
        }
      });
    },
  };

})();
