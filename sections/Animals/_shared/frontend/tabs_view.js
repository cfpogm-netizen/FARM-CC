/* Sections/Animals/_shared/frontend/tabs_view.js — Onglets standards d'une espèce animale. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Shared = (Animals.Shared = Animals.Shared || {});

  Shared.renderTab = function renderTab(d, ctx) {
    const H = Shared.helpers;
    const { GT, I18N, PUI, PB, BL, html, esc, raw, t, fmt, icon, FMC } = H.getEnv();
    const { $ } = FMC;
    const { WAREHOUSE_CATEGORIES, DEFAULT_PROD_CATALOG, SHEEP_LOT_LABELS, P } = FMC;
    const { ageLabel, statusPill, renderSubjectAction } = H;

    const {
      sp, spSet, name, tab, subKey, s, animals, habitats, nutrition, health, production,
      linkedFeeds, tasks, customLogs, listMeta, listLabels, habTitle, iaThreshold,
      groupsMeta, groupsCfg, groupingMode, enabledDims, displayMode, hasStructuredDivisions,
      showGroupView, showPurposeCol, showStageCol, showBatchCycleCol,
      purposeOpts, stageOpts, sexOpts, customDims, purposeMap, stageMap, sexMap, optLabel,
      prodViewCfg,
    } = ctx;

    const taskSubjectLabel = (id) => {
      const a = animals.find(x => String(x.id) === String(id));
      return a ? a.tag_or_batch : '—';
    };

    if (tab === 'groups' || tab === 'resting_place' || tab === 'habitats') {
      return BL.renderGroupsTab ? BL.renderGroupsTab(d) : '';
    }
    if (tab === 'genealogy') {
      return BL.renderGenealogyTab ? BL.renderGenealogyTab(d) : '';
    }
    if (tab === 'growth') {
      d._growthAnimalId = P.species._growthAnimalId || '';
      return BL.renderGrowthTab ? BL.renderGrowthTab(d) : '';
    }
    if (tab === 'list') {
      const lf = P.species._listFilter || (P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} });
      if (!lf.custom || typeof lf.custom !== 'object') lf.custom = {};
      const listPenOptions = habitats.map(h => [String(h.id), `${h.code}${h.name ? ' — ' + h.name : ''}`]);
      const habitatLabelMap = Object.fromEntries(listPenOptions);
      const listGroupNames = Array.from(new Set(animals.map(a => String(a.group_name || '').trim()).filter(Boolean))).sort();
      const batchCycles = Array.from(new Set(animals.map(a => String(a.batch_cycle || a.lot || '').trim()).filter(Boolean))).sort();
      const filterAnimals = (rows) => {
        let filtered = typeof PB.filterListRows === 'function' ? PB.filterListRows(rows, lf) : rows;
        if (P.species._activeRuleMemberIds && P.species._activeRuleMemberIds.size) {
          const ids = P.species._activeRuleMemberIds;
          filtered = filtered.filter(a => ids.has(String(a.id)));
        }
        return filtered;
      };

      const useTagIcon = listMeta.use_tag_icon != null ? !!listMeta.use_tag_icon : true;
      const rowPhase = (a) => {
        if (a.phase) return a.phase;
        if (a.ia_pregnant) return 'pregnant';
        if (Number(a.ia_count || 0) > 0) return 'inseminated';
        if (String(a.status || 'active').toLowerCase() !== 'active') return 'dry';
        return 'open';
      };
      const rowRoute = (a) => (a.is_legacy_cattle && a.legacy_kind && a.legacy_id)
        ? `#/animal/${a.legacy_kind}/${a.legacy_id}`
        : `#/animal/${sp.code}/${a.id}`;
      const renderTagCell = (a) => {
        const route = rowRoute(a);
        if (!useTagIcon) {
          return html`<a href="${route}" data-go="${route}"><b>${a.tag_or_batch}</b></a>`;
        }
        const ph = rowPhase(a);
        const lbl = a.tag_or_batch || `#${a.id}`;
        if (typeof PUI.subjectTag === 'function') {
          return PUI.subjectTag({
            number: lbl,
            href: route,
            dataGo: route,
            phase: ph,
            size: 'sm',
            plain: 1,
            tip: `${lbl}${a.name ? ' — ' + a.name : ''}`,
            ariaLabel: `${name} ${lbl}`,
          });
        }
        return GT.tag({ id: a.id, kind: sp.code, kindLabel: name, number: lbl, phase: ph, alerts: [] }, { size: 'sm', plain: 1, attrs: `data-go="${route}"` });
      };

      const activeCustomDims = enabledDims.includes('custom') ? customDims.filter(cd => cd && cd.key) : [];
      const listRowsHtml = (rows) => {
        if (hasStructuredDivisions) {
          const span = 6 + (showPurposeCol ? 1 : 0) + (showStageCol ? 1 : 0) + (showBatchCycleCol ? 1 : 0) + activeCustomDims.length;
          return rows.length ? rows.map(a => {
            const ca = (a.custom_attrs && typeof a.custom_attrs === 'object') ? a.custom_attrs : {};
            const route = rowRoute(a);
            return html`<tr data-go="${route}">
              <td>${renderTagCell(a)}</td>
              <td>${a.name || '—'}</td>
              ${showPurposeCol ? html`<td>${a.production_purpose ? t(purposeMap[a.production_purpose] || a.production_purpose) : '—'}</td>` : ''}
              ${showStageCol ? html`<td>${a.age_stage ? t(stageMap[a.age_stage] || a.age_stage) : '—'}</td>` : ''}
              ${showBatchCycleCol ? html`<td>${a.batch_cycle || a.lot || '—'}</td>` : ''}
              ${activeCustomDims.map(cd => html`<td>${ca[cd.key] || '—'}</td>`)}
              <td>${a.habitat_label || '—'}</td>
              <td>${a.birth_or_stock_date ? fmt.date(a.birth_or_stock_date) : '—'}</td>
              <td class="n">${fmt.int(a.count || 0)}</td>
              <td>${statusPill(a.status)}${a.ia_alert_repeat ? html` <span class="pill red" title="${esc(iaThreshold === 4 ? t('4+ IA sans gestation : véto ou changer la paillette') : t('{k}+ IA sans gestation : véto ou changer la paillette', { k: iaThreshold }))}">${t('{n} IA · véto / paillette', { n: a.ia_count || iaThreshold })}</span>` : ''}</td>
              <td class="n">${renderSubjectAction(a, true)}</td>
            </tr>`;
          }).map(x => x.s).join('') : html`<tr class="static"><td colspan="${span}">${GT.empty(t(listLabels.org_empty_title), t(listLabels.org_empty_text))}</td></tr>`.s;
        }
        return rows.length ? rows.map(a => html`<tr data-go="${rowRoute(a)}">
          <td>${renderTagCell(a)}</td>
          <td>${a.name || '—'}</td>
          <td>${a.breed || '—'}</td>
          <td>${a.sex ? (sexMap[a.sex] || t(a.sex)) : '—'}</td>
          <td>${a.group_name || (a.lot ? t(SHEEP_LOT_LABELS[a.lot] || a.lot) : '—')}</td>
          <td>${ageLabel(a.birth_or_stock_date)}</td>
          <td>${a.habitat_label || '—'}</td>
          <td class="n">${fmt.int(a.count || 1)}</td>
          <td class="n">${a.avg_weight_kg != null ? fmt.num(a.avg_weight_kg, 1) : '—'}</td>
          <td>${statusPill(a.status)}${a.ia_alert_repeat ? html` <span class="pill red" title="${esc(iaThreshold === 4 ? t('4+ IA sans gestation : véto ou changer la paillette') : t('{k}+ IA sans gestation : véto ou changer la paillette', { k: iaThreshold }))}">${t('{n} IA · véto / paillette', { n: a.ia_count || iaThreshold })}</span>` : ''}</td>
          <td class="n">${renderSubjectAction(a)}</td>
        </tr>`).map(x => x.s).join('') : html`<tr class="static"><td colspan="11">${GT.empty(t(listLabels.empty_title), t(listLabels.empty_text))}</td></tr>`.s;
      };
      const visibleAnimals = filterAnimals(animals);
      P.species._listRedraw = () => {
        const filtered = filterAnimals(animals);
        const tb = $('[data-list-tbody]');
        if (tb) tb.innerHTML = listRowsHtml(filtered);
        const cntEl = $('[data-list-count]');
        if (cntEl) cntEl.textContent = t('{n} lot(s) ou sujet(s) affiché(s)', { n: filtered.length });
      };

      const tableTitleKey = displayMode === 'groups'
        ? (listLabels.groups_list_title || listLabels.org_list_title)
        : (hasStructuredDivisions ? listLabels.org_list_title : listLabels.list_title);
      const tableSectionHtml = GT.section(t(tableTitleKey, { name }), html`
        <div class="toolbar" style="margin-bottom:8px">
          <input class="field-in in-md" type="search" data-list-q placeholder="${t('Rechercher (lot, nom, race…)')}" value="${esc(lf.q)}">
          <select class="field-in in-sm" data-list-status>
            <option value="all" ${lf.status === 'all' ? raw('selected') : ''}>${t('Tous statuts')}</option>
            <option value="active" ${lf.status === 'active' ? raw('selected') : ''}>${t('Actif')}</option>
            <option value="closed" ${lf.status === 'closed' ? raw('selected') : ''}>${t('Clôturé')}</option>
            <option value="sold" ${lf.status === 'sold' ? raw('selected') : ''}>${t('Vendu')}</option>
            <option value="sick" ${lf.status === 'sick' ? raw('selected') : ''}>${t('Malade')}</option>
            <option value="deceased" ${lf.status === 'deceased' || lf.status === 'dead' ? raw('selected') : ''}>${t('Décédé')}</option>
          </select>
          ${hasStructuredDivisions ? html`
            ${showPurposeCol && purposeOpts.length ? html`<select class="field-in in-sm" data-list-purpose>
              <option value="">${t(listLabels.purpose_filter_all)}</option>
              ${purposeOpts.map(it => html`<option value="${esc(it.key)}" ${lf.purpose === it.key ? raw('selected') : ''}>${esc(optLabel(it))}</option>`)}
            </select>` : ''}
            ${showStageCol && stageOpts.length ? html`<select class="field-in in-sm" data-list-stage>
              <option value="">${t(listLabels.stage_filter_all)}</option>
              ${stageOpts.map(it => html`<option value="${esc(it.key)}" ${lf.stage === it.key ? raw('selected') : ''}>${esc(optLabel(it))}</option>`)}
            </select>` : ''}
            ${enabledDims.includes('sex') ? html`<select class="field-in in-sm" data-list-sex>
              <option value="">${t('Tous sexes')}</option>
              ${sexOpts.map(it => html`<option value="${esc(it.key)}" ${lf.sex === it.key ? raw('selected') : ''}>${esc(optLabel(it))}</option>`)}
            </select>` : ''}
            ${showBatchCycleCol && batchCycles.length ? html`<select class="field-in in-sm" data-list-batch-cycle>
              <option value="">${t('Tous cycles')}</option>
              ${batchCycles.map(bc => html`<option value="${esc(bc)}" ${lf.batch_cycle === bc ? raw('selected') : ''}>${esc(bc)}</option>`)}
            </select>` : ''}
            ${activeCustomDims.map(cd => {
              const cOpts = Array.isArray(cd.options) ? cd.options : [];
              if (!cOpts.length) return '';
              const curV = (lf.custom && lf.custom[cd.key]) || '';
              return html`<select class="field-in in-sm" data-list-custom="${esc(cd.key)}">
                <option value="">${esc(optLabel(cd))}</option>
                ${cOpts.map(co => html`<option value="${esc(co.key || co.label_fr)}" ${curV === (co.key || co.label_fr) ? raw('selected') : ''}>${esc(optLabel(co))}</option>`)}
              </select>`;
            })}
          ` : html`
            <select class="field-in in-sm" data-list-sex>
              <option value="">${t('Tous sexes')}</option>
              ${sexOpts.map(it => html`<option value="${esc(it.key)}" ${lf.sex === it.key ? raw('selected') : ''}>${esc(optLabel(it))}</option>`)}
            </select>
          `}
          <select class="field-in in-sm" data-list-pen>
            <option value="">${t('Tous les habitats')}</option>
            ${listPenOptions.map(([id, lbl]) => html`<option value="${id}" ${String(lf.pen) === String(id) ? raw('selected') : ''}>${esc(lbl)}</option>`)}
          </select>
          ${listGroupNames.length ? html`<select class="field-in in-sm" data-list-group>
            <option value="">${t('Tous groupes')}</option>
            ${listGroupNames.map(gn => html`<option value="${esc(gn)}" ${lf.group === gn ? raw('selected') : ''}>${esc(gn)}</option>`)}
          </select>` : ''}
          <button type="button" class="btn small ghost" data-list-reset>${t('Réinitialiser')}</button>
        </div>
        <div class="toolbar">
          <span class="muted grow" data-list-count>${t('{n} lot(s) ou sujet(s) affiché(s)', { n: visibleAnimals.length })}</span>
          <button type="button" class="btn primary" data-add-animal>${icon('plus')}${hasStructuredDivisions ? t(listLabels.org_add_item) : t(listLabels.add_item)}</button>
        </div>
        <div class="table-wrap"><table class="t">
          ${hasStructuredDivisions
            ? html`<thead><tr><th>${t(listLabels.org_tag_column || listLabels.tag_column)}</th><th>${t('Nom')}</th>${showPurposeCol ? html`<th>${t(listLabels.purpose_column)}</th>` : ''}${showStageCol ? html`<th>${t(listLabels.stage_column)}</th>` : ''}${showBatchCycleCol ? html`<th>${t(listLabels.batch_cycle_column || 'Lot / Cycle')}</th>` : ''}${activeCustomDims.map(cd => html`<th>${esc(optLabel(cd))}</th>`)}<th>${habTitle}</th><th>${t(listLabels.org_date_column)}</th><th class="n">${t('Effectif')}</th><th>${t('Statut')}</th><th></th></tr></thead>`
            : html`<thead><tr><th>${t(listLabels.tag_column)}</th><th>${t('Nom')}</th><th>${t(listLabels.breed_column)}</th><th>${t('Sexe')}</th><th>${t('Groupe / Lot')}</th><th>${t(listLabels.date_column)}</th><th>${habTitle}</th><th class="n">${t('Effectif')}</th><th class="n">${t('Poids moyen (kg)')}</th><th>${t('Statut')}</th><th></th></tr></thead>`}
          <tbody data-list-tbody>${raw(listRowsHtml(visibleAnimals))}</tbody>
        </table></div>
      `);

      let groupSectionHtml = '';
      if (showGroupView && typeof PUI.groupPartitionView === 'function') {
        const dimLabelsMap = { purpose: purposeMap, age_stage: stageMap, sex: sexMap };
        const serverPartitions = d.groups_summary && d.groups_summary.partitions;
        const partData = (serverPartitions && serverPartitions.grouping_mode === groupingMode)
          ? serverPartitions
          : (typeof PB.partitionListByGroups === 'function'
            ? PB.partitionListByGroups(animals, groupsCfg, {
              groups: (d.groups_summary && d.groups_summary.groups) || [],
              dimensionLabels: dimLabelsMap,
              habitatLabels: habitatLabelMap,
            })
            : { grouping_mode: groupingMode, buckets: [] });
        P.species._lastPartitions = partData;
        const buckets = Array.isArray(partData.buckets) ? partData.buckets : [];
        const dimMetaByKey = Object.fromEntries((groupsMeta.dimension_catalog || []).map(x => [x.key, optLabel(x)]));
        const partModeLbl = groupingMode === 'conditional'
          ? t('Répartition conditionnelle')
          : (groupingMode === 'unconditional' ? t('Groupes simples') : t('Sans groupement'));
        const gvBody = PUI.groupPartitionView({
          buckets,
          groupingMode,
          modeLabel: partModeLbl,
          activeBucketId: P.species._activeGroupBucketId || '',
          unit: sp.unit_label || t('têtes'),
          batchLabel: t('lot(s)'),
          summaryText: t('{n} groupe(s) · cliquez sur une carte pour filtrer la liste', { n: buckets.length }),
          emptyTitle: groupingMode === 'unconditional' ? t('Aucun groupe simple actif') : t('Aucune partition disponible'),
          emptyText: groupingMode === 'unconditional'
            ? t('Créez un groupe ou renseignez le champ Groupe sur un sujet/lot.')
            : t('Ajoutez des lots ou activez des critères de répartition dans Paramètres.'),
          clearLabel: t('Tout afficher'),
          createLabel: t('Nouveau groupe'),
          settingsRoute: `species/${sp.code}/settings`,
          settingsLabel: t('Critères & groupes'),
          criteriaFormatter: (item) => {
            if (item.dimension === 'group') return [item.kind === 'unconditional' ? t('Manuel') : t('Règle')];
            if (item.custom_key) {
              const cDim = customDims.find(x => x.key === item.custom_key);
              return [cDim ? optLabel(cDim) : item.custom_key];
            }
            return [dimMetaByKey[item.dimension] || item.dimension];
          },
        });
        groupSectionHtml = GT.section(t('Groupes & répartition'), gvBody);
      }

      if (displayMode === 'number') {
        const unitLbl = sp.unit_label || t('têtes');
        const activeTotal = Number(
          s.total_count != null
            ? s.total_count
            : animals.filter(a => a.status === 'active').reduce((acc, a) => acc + Number(a.count || 0), 0)
        );
        const headcountBody = (typeof PUI.headcountCard === 'function')
          ? PUI.headcountCard({
            label: t('Effectif actif actuel'),
            formattedCount: fmt.int(activeTotal),
            count: activeTotal,
            unit: unitLbl,
            note: (!hasStructuredDivisions && groupingMode === 'none' && animals.length > 0)
              ? t('{n} lot(s) enregistré(s) — toutes les données existantes sont conservées.', { n: animals.length })
              : '',
            deltas: [-10, -1, 1, 10],
            displayAttr: 'data-hc-display',
            deltaAttr: 'data-hc-delta',
            inputAttr: 'data-hc-input',
            inputValue: activeTotal,
            inputLabel: t('Nouvel effectif'),
            applyAttr: 'data-hc-apply',
            applyLabel: t('Mettre à jour'),
            settingsRoute: `species/${sp.code}/settings`,
            settingsLabel: t('Mode d’affichage'),
          })
          : '';
        const headcountCard = GT.section(t('{name} — effectif', { name }), headcountBody);
        return (hasStructuredDivisions || showGroupView)
          ? html`${headcountCard}${groupSectionHtml}${tableSectionHtml}`
          : headcountCard;
      }
      return showGroupView ? html`${groupSectionHtml}${tableSectionHtml}` : tableSectionHtml;
    }

    if (tab === 'nutrition') {
      return html`
        ${GT.section(t('Aliments liés depuis l’Entrepôt central'), html`
          <div class="toolbar">
            <span class="muted grow">${t('Seuls les aliments liés à cette espèce apparaissent ici. Les déductions mettent à jour l’entrepôt central en temps réel.')}</span>
            <button type="button" class="btn primary" data-link-wh-feed>${icon('plus')}${t('Lier un aliment de l’entrepôt')}</button>
          </div>
          <div class="table-wrap"><table class="t">
            <thead><tr><th>${t('Aliment')}</th><th>${t('Catégorie')}</th><th class="n">${t('Stock disponible')}</th><th class="n">${t('Seuil min')}</th><th class="n">${t('Coût unit. (DA)')}</th><th>${t('Emplacement')}</th><th></th></tr></thead>
            <tbody>
              ${linkedFeeds.length ? linkedFeeds.map(lf => html`<tr class="static">
                <td><b>${lf.display_name || lf.name}</b>${lf.batch_id ? html` <small class="muted">(${lf.batch_id})</small>` : ''}${lf.is_low ? html` <span class="pill red">${t('Stock bas')}</span>` : ''}</td>
                <td>${t(Object.fromEntries(WAREHOUSE_CATEGORIES)[lf.category] || lf.category)}</td>
                <td class="n"><b>${fmt.num(lf.quantity, 1)}</b> ${lf.unit || 'kg'}</td>
                <td class="n">${fmt.num(lf.min_stock_threshold || 0, 1)}</td>
                <td class="n">${fmt.num(lf.unit_cost || 0, 2)}</td>
                <td>${lf.location || '—'}</td>
                <td class="n"><div class="row-actions">
                  <button type="button" class="btn small primary" data-feed-from-link="${lf.warehouse_item_id}">${t('Distribuer')}</button>
                  <button type="button" class="btn small ghost" data-unlink-wh-feed="${lf.link_id}">${t('Délier')}</button>
                </div></td>
              </tr>`) : html`<tr class="static"><td colspan="7">${GT.empty(t('Aucun aliment lié pour cette espèce'), t('Cliquez sur « Lier un aliment de l’entrepôt » pour assigner un aliment du stock central.'))}</td></tr>`}
            </tbody>
          </table></div>
        `)}
        ${GT.section(t('Historique des distributions alimentaires'), html`
          <div class="toolbar">
            <span class="muted grow">${t('Distributions alimentaires (avec déduction automatique du stock Entrepôt lié).')}</span>
            <button type="button" class="btn primary" data-add-nutrition>${icon('plus')}${t('Nouvelle distribution')}</button>
          </div>
          <div class="table-wrap"><table class="t">
            <thead><tr><th>${t('Date')}</th><th>${t('Aliment')}</th><th class="n">${t('Quantité')}</th><th class="n">${t('Coût (DA)')}</th><th>${t('Entrepôt')}</th><th>${t('Notes')}</th><th></th></tr></thead>
            <tbody>
              ${nutrition.length ? nutrition.map(n => html`<tr class="static">
                <td>${fmt.date(n.log_date)}</td>
                <td><b>${n.feed_name}</b></td>
                <td class="n">${fmt.num(n.quantity, 2)} ${n.unit || 'kg'}</td>
                <td class="n">${fmt.int(n.cost || 0)}</td>
                <td>${n.deduct_stock ? html`<span class="pill green">${n.warehouse_item_name || t('Stock déduit')}</span>` : '—'}</td>
                <td>${n.notes || '—'}</td>
                <td class="n"><button type="button" class="btn small ghost" data-del-nutrition="${n.id}">${t('Supprimer')}</button></td>
              </tr>`) : html`<tr class="static"><td colspan="7">${GT.empty(t('Aucune distribution saisie'), '')}</td></tr>`}
            </tbody>
          </table></div>
        `)}
      `;
    }

    if (tab === 'health') {
      return html`
        <div class="toolbar">
          <span class="muted grow">${t('Soins, vaccins, mortalité ou contrôles sanitaires.')}</span>
          <button type="button" class="btn primary" data-add-health>${icon('plus')}${t('Nouvelle intervention')}</button>
        </div>
        <div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Date')}</th><th>${t('Libellé')}</th><th>${t('Type')}</th><th>${t('Traitement')}</th><th>${t('Délai d’attente')}</th><th class="n">${t('Coût (DA)')}</th><th></th></tr></thead>
          <tbody>
            ${health.length ? health.map(h => html`<tr class="static">
              <td>${fmt.date(h.event_date)}</td>
              <td><b>${h.title || '—'}</b></td>
              <td>${t(h.event_type)}</td>
              <td>${h.treatment || h.warehouse_item_name || '—'}</td>
              <td>${h.withdrawal_until ? html`<span class="pill red">${fmt.date(h.withdrawal_until)}</span>` : '—'}</td>
              <td class="n">${fmt.int(h.cost || 0)}</td>
              <td class="n"><button type="button" class="btn small ghost" data-del-health="${h.id}">${t('Supprimer')}</button></td>
            </tr>`) : html`<tr class="static"><td colspan="7">${GT.empty(t('Aucune intervention enregistrée'), '')}</td></tr>`}
          </tbody>
        </table></div>
      `;
    }

    if (tab === 'production') {
      const catalog = (d.production_catalog && d.production_catalog.length ? d.production_catalog : null)
        || (GT.meta && GT.meta.production_catalog)
        || DEFAULT_PROD_CATALOG;
      const prodKey = subKey;
      const typePrefs = prodViewCfg.type_prefs || {};
      const matchedPt = prodKey ? catalog.find(x => x.key === prodKey) : null;
      const matchedCt = prodKey ? (prodViewCfg.custom_types || []).find(x => x.key === prodKey) : null;
      const prefFor = prodKey ? (typePrefs[prodKey] || {}) : {};
      const prodLabel = prodKey
        ? (matchedCt ? matchedCt.label_fr : (matchedPt ? matchedPt.name_fr : prodKey))
        : '';
      const prodUnit = matchedCt ? (matchedCt.unit || 'kg') : (matchedPt ? matchedPt.default_unit : 'kg');
      const prodIconKey = prefFor.icon || (matchedCt ? matchedCt.icon : (matchedPt ? matchedPt.icon : 'other'));
      const prodDisplayName = I18N.lang === 'ar'
        ? (prefFor.label_ar || (matchedCt ? matchedCt.label_ar : (matchedPt ? matchedPt.name_ar : prodLabel)))
        : (prefFor.label_fr || prodLabel);
      const labelsToMatch = prodKey
        ? [prodKey, prodLabel, prodDisplayName, prefFor.label_fr, prefFor.label_ar,
           matchedPt && matchedPt.name_fr, matchedPt && matchedPt.name_ar,
           matchedCt && matchedCt.label_fr, matchedCt && matchedCt.label_ar,
           matchedCt && matchedCt.key].filter(Boolean)
        : [];
      const baseList = prodKey
        ? production.filter(p => (p.metric_key && p.metric_key === prodKey) || labelsToMatch.includes(p.metric_type))
        : production;
      const metricLabel = (mt, mk) => {
        const key = String(mk == null || mk === '' ? (mt == null ? '' : mt) : mk);
        const lblFallback = String(mt == null ? '' : mt);
        const pt = catalog.find(x => x.key === key || x.name_fr === lblFallback || x.name_ar === lblFallback);
        const ct = (prodViewCfg.custom_types || []).find(x => x.key === key || x.label_fr === lblFallback || x.label_ar === lblFallback);
        const pf = typePrefs[pt ? pt.key : key] || {};
        if (I18N.lang === 'ar') {
          return pf.label_ar || (ct && ct.label_ar) || (pt && pt.name_ar) || t(lblFallback || key);
        }
        return pf.label_fr || (ct && ct.label_fr) || (pt && pt.name_fr) || t(lblFallback || key);
      };
      const filter = P.species._prodFilter
        || (P.species._prodFilter = { q: '', disp: 'all', pen: '', from: '', to: '' });
      const matches = (p) => {
        if (filter.disp !== 'all' && String(p.disposition || 'sold') !== filter.disp) return false;
        if (filter.pen && String(p.pen_id == null ? '' : p.pen_id) !== String(filter.pen)) return false;
        const day = String(p.log_date || '');
        if (filter.from && day < filter.from) return false;
        if (filter.to && day > filter.to) return false;
        const q = String(filter.q || '').trim().toLowerCase();
        if (q) {
          const hay = [p.notes, p.quality_notes, p.lot_or_batch, p.metric_type, p.metric_key,
            metricLabel(p.metric_type, p.metric_key)].join(' ').toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      };
      const rowsOf = (list) => list.filter(matches);
      const visibleProduction = rowsOf(baseList);
      const sumQty = (list, disp) => list
        .filter(p => String(p.disposition || 'sold') === disp)
        .reduce((acc, p) => acc + Number(p.quantity || 0), 0);
      const dailyTarget = Number(prefFor.daily_target || (matchedCt && matchedCt.daily_target) || 0) || 0;
      const todayQty = baseList
        .filter(p => String(p.log_date || '') === GT.today())
        .reduce((acc, p) => acc + Number(p.quantity || 0), 0);
      const targetPct = dailyTarget > 0 ? Math.round((todayQty / dailyTarget) * 100) : null;

      const dispCls = { sold: 'green', stored: 'calf', used: 'dry' };
      const dispLbl = { sold: t('Vendu'), stored: t('Stocké'), used: t('Usage interne') };
      const habLabel = (pid) => {
        const h = (d.habitats || []).find(x => String(x.id) === String(pid));
        if (!h) return '—';
        return (h.code || '') + (h.name ? ' — ' + h.name : '');
      };
      const calcMethods = (d.production_calculation_methods && d.production_calculation_methods.length
        ? d.production_calculation_methods : null)
        || (GT.meta && GT.meta.production_calculation_methods) || [];
      const calcMethodLabel = (mk) => {
        const m = calcMethods.find(x => x.key === mk);
        return m ? t(m.label_fr) : t(mk || 'Manuel');
      };
      const prodRowsHtml = (list) => (list.length
        ? list.map(p => {
          const disp = String(p.disposition || 'sold');
          return html`<tr class="static">
            <td>${fmt.date(p.log_date)}</td>
            ${!prodKey ? html`<td><b>${metricLabel(p.metric_type, p.metric_key)}</b></td>` : ''}
            <td>${p.pen_id ? habLabel(p.pen_id) : '—'}</td>
            <td>${p.lot_or_batch ? p.lot_or_batch : (p.head_count ? t('{n} têtes', { n: p.head_count }) : '—')}</td>
            <td><span class="pill ${dispCls[disp] || ''}">${dispLbl[disp] || t('Vendu')}</span></td>
            <td class="n">${fmt.num(p.quantity, 2)}</td>
            <td>${p.unit || 'kg'}</td>
            <td><span class="pill dry">${calcMethodLabel(p.calculation_method || 'manual')}</span></td>
            <td class="n">${p.computed_value != null ? fmt.num(p.computed_value, 2) : '—'}</td>
            <td class="n">${p.unit_price ? fmt.num(p.unit_price, 2) : '—'}</td>
            <td>${p.quality_notes || '—'}</td>
            <td class="n">${fmt.int(p.revenue_amount || 0)}</td>
            <td class="n">
              <button type="button" class="btn small ghost" data-edit-production="${p.id}">${t('Modifier')}</button>
              ${disp === 'stored' && !p.warehouse_item_id ? html`<button type="button" class="btn small ghost" data-export-prod-wh="${p.id}">${t('→ Entrepôt')}</button>` : ''}
              <button type="button" class="btn small ghost" data-del-production="${p.id}">${t('Supprimer')}</button>
            </td>
          </tr>`;
        }).map(x => x.s).join('')
        : html`<tr class="static"><td colspan="${!prodKey ? 13 : 12}">${GT.empty(t('Aucun relevé de production'), '')}</td></tr>`.s);

      const costsTotal = (s.feed_cost || 0) + (s.health_cost || 0);
      const kpiHtmlFor = (list) => {
        const rev = list.reduce((acc, p) => acc + Number(p.revenue_amount || 0), 0);
        if (!prodKey) {
          const net = rev - costsTotal;
          return html`<dl class="kpi-strip" id="prod-kpi">
            <div><dt>${t('Relevés')}</dt><dd>${fmt.int(list.length)}<small>${t('sur {n}', { n: baseList.length })}</small></dd></div>
            <div><dt>${t('Recettes production')}</dt><dd style="color:var(--green)">${fmt.int(rev)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Coût alimentaire & soins')}</dt><dd>${fmt.int(costsTotal)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Solde net')}</dt><dd style="color:${net < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(net)}<small>${t('DA')}</small></dd></div>
          </dl>`;
        }
        const q = list.reduce((acc, p) => acc + Number(p.quantity || 0), 0);
        const sld = sumQty(list, 'sold');
        const st = sumQty(list, 'stored');
        return html`<dl class="kpi-strip" id="prod-kpi">
          <div><dt>${t('Type de production')}</dt><dd>${icon(prodIconKey || 'other')} ${prodDisplayName}</dd></div>
          <div><dt>${t('Quantité totale')}</dt><dd>${fmt.num(q, 2)}<small>${prodUnit}</small>
            ${st > 0 ? html`<small>${t('Vendu {a} · Stocké {b}', { a: fmt.num(sld, 2), b: fmt.num(st, 2) })}</small>` : ''}
            ${targetPct != null ? html`<small>${t('Objectif {v} {u} — {p} %', { v: fmt.num(dailyTarget, 2), u: prodUnit, p: targetPct })}</small>` : ''}
          </dd></div>
          <div><dt>${t('Recettes production')}</dt><dd style="color:var(--green)">${fmt.int(rev)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Relevés')}</dt><dd>${fmt.int(list.length)}<small>${t('sur {n}', { n: baseList.length })}</small></dd></div>
        </dl>`;
      };
      const kpiHtml = kpiHtmlFor(visibleProduction);
      const prodLinks = [];
      catalog.forEach(pt => {
        if (pt.key === 'other' || !(prodViewCfg.enabled_types || []).includes(pt.key)) return;
        const pref = typePrefs[pt.key] || {};
        const lbl = I18N.lang === 'ar'
          ? (pref.label_ar || pt.name_ar || pt.name_fr)
          : (pref.label_fr || pt.name_fr);
        const route = sp.code === 'cows' && pt.key === 'milk' ? 'milk' : `species/${sp.code}/production/${pt.key}`;
        prodLinks.push({ route, label: lbl, icon: pref.icon || pt.icon || 'other' });
      });
      (prodViewCfg.custom_types || []).forEach(ct => {
        if (!ct.key) return;
        const lbl = I18N.lang === 'ar' ? (ct.label_ar || ct.label_fr) : (ct.label_fr || ct.label_ar);
        prodLinks.push({ route: `species/${sp.code}/production/${ct.key}`, label: lbl || ct.key, icon: ct.icon || 'other' });
      });
      P.species._prodAll = baseList;
      P.species._prodMetricLabel = metricLabel;
      P.species._prodRedraw = () => {
        const list = rowsOf(baseList);
        const tb = $('[data-prod-tbody]');
        if (tb) tb.innerHTML = prodRowsHtml(list);
        const kpi = $('#prod-kpi');
        if (kpi) kpi.outerHTML = kpiHtmlFor(list).s;
      };

      const penOptions = (d.habitats || []).map(h => [h.id,
        (h.code || '') + (h.name ? ' — ' + h.name : '')]);
      return html`
        ${prodLinks.length ? html`<div class="toolbar" style="margin-bottom:10px">
          <button type="button" class="btn small ${!prodKey ? 'primary' : ''}" data-go="#/species/${sp.code}/production">${t('Tous')}</button>
          ${prodLinks.map(pl => html`<button type="button" class="btn small ${prodKey && pl.route.endsWith('/' + prodKey) ? 'primary' : ''}" data-go="#/${pl.route}">${icon(pl.icon)}${pl.label}</button>`)}
        </div>` : ''}
        ${kpiHtml}
        <div class="toolbar" style="margin-bottom:8px">
          <input class="field-in in-md" type="search" data-prod-q placeholder="${t('Rechercher (notes, qualité, lot…)')}" value="${esc(filter.q)}">
          <select class="field-in in-sm" data-prod-disp>
            <option value="all" ${filter.disp === 'all' ? raw('selected') : ''}>${t('Toutes destinations')}</option>
            <option value="sold" ${filter.disp === 'sold' ? raw('selected') : ''}>${t('Vendu')}</option>
            <option value="stored" ${filter.disp === 'stored' ? raw('selected') : ''}>${t('Stocké')}</option>
            <option value="used" ${filter.disp === 'used' ? raw('selected') : ''}>${t('Usage interne')}</option>
          </select>
          <select class="field-in in-sm" data-prod-pen>
            <option value="">${t('Tous les enclos')}</option>
            ${penOptions.map(([id, lbl]) => html`<option value="${id}" ${String(filter.pen) === String(id) ? raw('selected') : ''}>${esc(lbl)}</option>`)}
          </select>
          <input class="field-in in-sm" type="date" data-prod-from value="${esc(filter.from)}" aria-label="${t('Du')}" title="${t('Du')}">
          <input class="field-in in-sm" type="date" data-prod-to value="${esc(filter.to)}" aria-label="${t('Au')}" title="${t('Au')}">
          <button type="button" class="btn small ghost" data-prod-reset>${t('Réinitialiser')}</button>
        </div>
        <div class="toolbar">
          <span class="muted grow">${prodKey ? t('Relevés de production : {name}', { name: prodDisplayName }) : t('Suivi de la production et des recettes selon les types configurés dans Paramètres de l’animal.')}</span>
          ${prodKey ? html`<button type="button" class="btn small" data-prod-settings data-prod-settings-key="${prodKey}">${icon('settings')}${t('Paramètres du produit')}</button>` : ''}
          <button type="button" class="btn small" data-prod-print>${icon('print')}${t('Imprimer / Export')}</button>
          <button type="button" class="btn primary" data-add-production ${prodKey ? raw(`data-prod-key="${prodKey}"`) : ''}>${icon('plus')}${t('Nouvelle production')}</button>
        </div>
        <div class="table-wrap"><table class="t">
          <thead><tr>
            <th>${t('Date')}</th>${!prodKey ? html`<th>${t('Type de produit')}</th>` : ''}<th>${t('Enclos / Habitat')}</th><th>${t('Lot / Client')}</th>
            <th>${t('Destination')}</th><th class="n">${t('Quantité')}</th><th>${t('Unité')}</th>
            <th>${t('Méthode')}</th><th class="n">${t('Volume calculé')}</th>
            <th class="n">${t('Prix unitaire (DA)')}</th><th>${t('Qualité')}</th>
            <th class="n">${t('Recette (DA)')}</th><th></th>
          </tr></thead>
          <tbody data-prod-tbody>${raw(prodRowsHtml(visibleProduction))}</tbody>
        </table></div>
      `;
    }

    if (tab === 'tasks') {
      return html`
        <div class="toolbar">
          <span class="muted grow">${t('Tâches de suivi de l’espèce : soins, contrôles et échéances.')}</span>
          <button type="button" class="btn primary" data-add-task>${icon('plus')}${t('Nouvelle tâche')}</button>
        </div>
        <div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Échéance')}</th><th>${t('Sujet / lot')}</th><th>${t('Tâche')}</th><th>${t('Détails')}</th><th>${t('Statut')}</th><th></th></tr></thead>
          <tbody>
            ${tasks.length ? tasks.map(task => html`<tr class="static">
              <td>${fmt.date(task.due_date)}${(!task.completed && fmt.days(task.due_date) < 0) ? html` <span class="pill red">${t('En retard')}</span>` : ''}</td>
              <td>${task.animal_id ? taskSubjectLabel(task.animal_id) : html`<span class="muted">${t('Toute l’espèce')}</span>`}</td>
              <td><b>${task.title}</b></td>
              <td>${task.details || '—'}</td>
              <td><span class="pill ${task.completed ? 'green' : ''}">${t(task.completed ? 'Terminée' : 'À faire')}</span></td>
              <td class="n"><div class="row-actions">
                <button type="button" class="btn small" data-toggle-task="${task.id}" data-task-done="${task.completed ? '1' : '0'}">${t(task.completed ? 'Rouvrir' : 'Terminer')}</button>
                <button type="button" class="btn small" data-edit-task="${task.id}">${t('Modifier')}</button>
                <button type="button" class="btn small ghost" data-del-task="${task.id}">${t('Supprimer')}</button>
              </div></td>
            </tr>`) : html`<tr class="static"><td colspan="6">${GT.empty(t('Aucune tâche enregistrée'), t('Ajoutez une tâche pour suivre les soins et échéances de cette espèce.'))}</td></tr>`}
          </tbody>
        </table></div>
      `;
    }

    if (tab === 'custom') {
      const sections = (spSet.menu_config && spSet.menu_config.custom_sections) || [];
      const secObj = sections.find(sec => sec.key === subKey)
        || { key: subKey, label_fr: subKey, label_ar: subKey, icon: 'tag', unit: '' };
      const secLabel = I18N.lang === 'ar' ? (secObj.label_ar || secObj.label_fr) : (secObj.label_fr || secObj.label_ar);
      const secUnit = secObj.unit || '';
      const totalValue = customLogs.reduce((sum, cl) => sum + Number(cl.value_num || 0), 0);
      const totalCost = customLogs.reduce((sum, cl) => sum + Number(cl.cost || 0), 0);
      const totalRevenue = customLogs.reduce((sum, cl) => sum + Number(cl.revenue || 0), 0);
      return html`
        <dl class="kpi-strip five">
          <div><dt>${t('Section de suivi')}</dt><dd>${icon(secObj.icon || 'tag')} ${secLabel}</dd></div>
          <div><dt>${t('Fiches')}</dt><dd>${fmt.int(customLogs.length)}</dd></div>
          <div><dt>${t('Valeur totale')}</dt><dd>${fmt.num(totalValue, 2)}${secUnit ? html`<small>${secUnit}</small>` : ''}</dd></div>
          <div><dt>${t('Coût (DA)')}</dt><dd>${fmt.int(totalCost)}</dd></div>
          <div><dt>${t('Recette (DA)')}</dt><dd style="color:var(--green)">${fmt.int(totalRevenue)}</dd></div>
        </dl>
        <div class="toolbar">
          <span class="muted grow">${icon(secObj.icon || 'tag')} ${secLabel}${secUnit ? ` (${secUnit})` : ''}</span>
          <button type="button" class="btn primary" data-add-custom-log>${icon('plus')}${t('Nouvelle fiche')}</button>
        </div>
        <div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Date')}</th><th>${t('Libellé')}</th><th class="n">${t('Valeur')}</th><th>${t('Unité')}</th><th>${t('Statut')}</th><th class="n">${t('Coût (DA)')}</th><th class="n">${t('Recette (DA)')}</th><th>${t('Notes')}</th><th></th></tr></thead>
          <tbody>
            ${customLogs.length ? customLogs.map(cl => html`<tr class="static">
              <td>${fmt.date(cl.log_date)}</td>
              <td><b>${cl.title || '—'}</b></td>
              <td class="n">${cl.value_num != null ? fmt.num(cl.value_num, 3) : '—'}</td>
              <td>${cl.unit || secObj.unit || '—'}</td>
              <td>${cl.status || '—'}</td>
              <td class="n">${fmt.int(cl.cost || 0)}</td>
              <td class="n">${fmt.int(cl.revenue || 0)}</td>
              <td>${cl.notes || '—'}</td>
              <td class="n"><div class="row-actions">
                <button type="button" class="btn small" data-edit-custom-log="${cl.id}">${t('Modifier')}</button>
                <button type="button" class="btn small ghost" data-del-custom-log="${cl.id}">${t('Supprimer')}</button>
              </div></td>
            </tr>`) : html`<tr class="static"><td colspan="9">${GT.empty(t('Aucune fiche enregistrée'), t('Ajoutez une fiche pour cette section de suivi.'))}</td></tr>`}
          </tbody>
        </table></div>
      `;
    }

    return '';
  };
})();
