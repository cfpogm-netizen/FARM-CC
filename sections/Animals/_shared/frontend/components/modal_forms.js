/* Sections/Animals/_shared/frontend/components/modal_forms.js — Modales de saisie des espèces animales. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Shared = (Animals.Shared = Animals.Shared || {});

  Shared.createModals = function createModals(d, ctx) {
    const H = Shared.helpers;
    const { GT, I18N, PB, BL, t, fmt, FMC } = H.getEnv();
    const { HABITAT_LABELS, DEFAULT_PROD_CATALOG, SHEEP_LOT_LABELS, call, isCheckedVal } = FMC;
    const { resolveListConfig } = H;

    const {
      sp, isFish, habitats, linkedFeeds, availFeeds, medItems, ss, listMeta,
      activeGroupsCfg, purposeOpts, stageOpts, sexOpts, customDims, optLabel,
    } = ctx;

    const openAnimalModal = (existing) => {
      if (existing && existing.is_legacy_cattle && existing.legacy_kind && existing.legacy_id) {
        location.hash = `#/animal/${existing.legacy_kind}/${existing.legacy_id}`;
        return;
      }
      const listCfg = resolveListConfig(ss.list_config, listMeta);
      const listLabels = listMeta.labels || {};
      const groupingMode = activeGroupsCfg.grouping_mode || 'none';
      const enabledDims = Array.isArray(activeGroupsCfg.enabled_dimensions) ? activeGroupsCfg.enabled_dimensions : [];
      const orgEnabled = !!(listCfg.organization_enabled || groupingMode === 'conditional');
      const showDivisionFields = orgEnabled || !!(existing && (existing.production_purpose || existing.age_stage || existing.batch_cycle));
      const exAttrs = (existing && existing.custom_attrs && typeof existing.custom_attrs === 'object') ? existing.custom_attrs : {};
      const cur = existing ? Object.assign({}, existing, {
        pen_id: existing.pen_id == null ? '' : String(existing.pen_id),
        dam_id: existing.dam_id == null ? '' : String(existing.dam_id),
        sire_id: existing.sire_id == null ? '' : String(existing.sire_id),
        status: String(existing.status || 'active').toLowerCase() === 'dead' ? 'deceased' : (existing.status || 'active'),
        production_purpose: existing.production_purpose || '',
        age_stage: existing.age_stage || '',
        batch_cycle: existing.batch_cycle || '',
      }) : { count: 1, status: 'active', sex: listMeta.default_sex || '', pen_id: '', dam_id: '', sire_id: '', production_purpose: '', age_stage: '', batch_cycle: '' };
      customDims.forEach(cd => {
        if (cd && cd.key) cur[`ca_${cd.key}`] = exAttrs[cd.key] || '';
      });
      const habFieldLabel = t(listMeta.habitat_singular || 'Enclos');
      const fields = [
        { name: 'tag_or_batch', label: t(listLabels.tag_field), required: true },
        { name: 'name', label: t(listLabels.name_field) },
        { name: 'breed', label: t(listLabels.breed_field) },
      ];
      if (showDivisionFields) {
        if (enabledDims.length === 0 || enabledDims.includes('purpose') || (existing && existing.production_purpose)) {
          fields.push(purposeOpts.length
            ? { name: 'production_purpose', type: 'choice', label: t(listLabels.purpose_field), choices: [{ value: '', label: '—' }].concat(purposeOpts.map(it => ({ value: it.key, label: optLabel(it) }))) }
            : { name: 'production_purpose', label: t(listLabels.purpose_field) });
        }
        if (enabledDims.length === 0 || enabledDims.includes('age_stage') || (existing && existing.age_stage)) {
          fields.push(stageOpts.length
            ? { name: 'age_stage', type: 'choice', label: t(listLabels.stage_field), choices: [{ value: '', label: '—' }].concat(stageOpts.map(it => ({ value: it.key, label: optLabel(it) }))) }
            : { name: 'age_stage', label: t(listLabels.stage_field) });
        }
        if (enabledDims.includes('batch_cycle') || (existing && existing.batch_cycle)) {
          fields.push({ name: 'batch_cycle', label: t(listLabels.batch_cycle_field || 'Code bande / Cycle') });
        }
      }
      customDims.forEach(cd => {
        if (!cd || !cd.key) return;
        const showCustom = enabledDims.includes('custom') || !!exAttrs[cd.key];
        if (!showCustom) return;
        const cOpts = Array.isArray(cd.options) ? cd.options : [];
        fields.push(cOpts.length
          ? { name: `ca_${cd.key}`, type: 'choice', label: optLabel(cd), choices: [{ value: '', label: '—' }].concat(cOpts.map(co => ({ value: co.key || co.label_fr, label: optLabel(co) }))) }
          : { name: `ca_${cd.key}`, label: optLabel(cd) });
      });
      fields.push(
        { name: 'sex', type: 'choice', label: t('Sexe'), choices: [{ value: '', label: '—' }].concat(sexOpts.map(it => ({ value: it.key, label: optLabel(it) }))) },
        { name: 'birth_or_stock_date', type: 'date', label: t(listLabels.date_field) },
        { name: 'count', type: 'number', step: '1', label: t('Effectif'), required: true },
        { name: 'avg_weight_kg', type: 'number', step: '0.1', label: t('Poids moyen (kg)') },
        { name: 'pen_id', type: 'choice', label: habFieldLabel, choices: [{ value: '', label: '—' }].concat(habitats.map(h => ({ value: String(h.id), label: `${h.code}${h.name ? ' — ' + h.name : ''}` }))) },
        { name: 'status', type: 'choice', label: t('Statut'), choices: [{ value: 'active', label: t('Actif') }, { value: 'closed', label: t('Clôturé') }, { value: 'sold', label: t('Vendu') }, { value: 'sick', label: t('Malade') }, { value: 'deceased', label: t('Décédé') }] },
        { name: 'color', label: t('Couleur') },
        { name: 'notes', type: 'textarea', label: t('Notes') },
      );
      const mods = ss.modules || {};
      const hasSheepProgram = !!(mods.sheep_program || (ss.sheep_program && ss.sheep_program.cycle_days));
      if (hasSheepProgram || mods.genealogy) {
        if (hasSheepProgram) {
          fields.push({ name: 'lot', type: 'choice', label: t('Lot / Catégorie ovin'), choices: [{ value: '', label: '—' }].concat(Object.entries(SHEEP_LOT_LABELS).map(([k, l]) => ({ value: k, label: t(l) }))) });
        }
        fields.push(
          { name: 'sire_ref', label: t('Père (N° animal)') },
          { name: 'dam_ref', label: t('Mère (N° animal)') },
        );
      }
      if (hasSheepProgram || (mods.growth && !listMeta.suppress_individual_growth)) {
        fields.push(
          { name: 'bw_kg', type: 'number', step: '0.1', label: t('Poids naissance (kg)') },
          { name: 'w30_kg', type: 'number', step: '0.1', label: t('Poids 30 j (kg)') },
          { name: 'w90_kg', type: 'number', step: '0.1', label: t('Poids 90 j (kg)') },
          { name: 'milk_yield', type: 'number', step: '0.1', label: t('Lait de la mère / production (kg/j)') },
        );
      }
      const availGroups = (d.groups_summary && d.groups_summary.groups) || (d.groupsEval && d.groupsEval.groups) || [];
      if (mods.groups || groupingMode === 'unconditional' || groupingMode === 'conditional') {
        if (availGroups.length) {
          fields.push({ name: 'group_name', type: 'choice', label: t('Groupe'), choices: [{ value: '', label: '—' }].concat(availGroups.map(g => ({ value: g.name, label: g.name }))) });
        } else {
          fields.push({ name: 'group_name', label: t('Groupe') });
        }
      }
      if (mods.genealogy) {
        const allAnimals = (d.animals || []).filter(a => !a.is_legacy_cattle && (!existing || a.id !== existing.id));
        const damChoices = [{ value: '', label: '—' }].concat(
          allAnimals.filter(a => !a.sex || a.sex === 'Femelle').map(a => ({ value: String(a.id), label: `${a.tag_or_batch}${a.name ? ' — ' + a.name : ''}` }))
        );
        const sireChoices = [{ value: '', label: '—' }].concat(
          allAnimals.filter(a => !a.sex || a.sex === 'Mâle').map(a => ({ value: String(a.id), label: `${a.tag_or_batch}${a.name ? ' — ' + a.name : ''}` }))
        );
        fields.push(
          { name: 'dam_id', type: 'choice', label: t('Mère (généalogie)'), choices: damChoices },
          { name: 'sire_id', type: 'choice', label: t('Père (généalogie)'), choices: sireChoices },
        );
      }
      GT.form({
        title: existing ? t('Modifier le sujet / lot') : t('Nouveau sujet / lot'),
        wide: true,
        values: cur,
        fields,
        onSubmit: v => {
          const clean = Object.assign({}, v);
          const customAttrs = Object.assign({}, exAttrs);
          customDims.forEach(cd => {
            if (!cd || !cd.key) return;
            const fk = `ca_${cd.key}`;
            if (Object.prototype.hasOwnProperty.call(clean, fk)) {
              const cv = String(clean[fk] || '').trim();
              if (cv) customAttrs[cd.key] = cv;
              else delete customAttrs[cd.key];
              delete clean[fk];
            }
          });
          return call('save_species_animal', {
            ...clean,
            custom_attrs: customAttrs,
            id: existing ? existing.id : undefined,
            animal_type_code: sp.code,
          });
        },
        done: t('Enregistrement sauvegardé.'),
      });
    };

    const openHabitatModal = (existing) => {
      const cur = existing || {
        habitat_type: isFish ? 'pond' : (sp.habitat_type || 'pen'),
        status: 'available',
        capacity: 20,
      };
      const fields = [
        { name: 'code', label: t('Code'), required: true },
        { name: 'name', label: t('Nom') },
        { name: 'capacity', type: 'number', step: '1', label: t('Capacité maximale'), required: true },
        { name: 'length_m', type: 'number', step: '0.1', label: t('Longueur (m)') },
        { name: 'width_m', type: 'number', step: '0.1', label: t('Largeur (m)') },
      ];
      if (isFish) {
        fields.push(
          { name: 'depth_m', type: 'number', step: '0.1', label: t('Profondeur (m)') },
          { name: 'volume_m3', type: 'number', step: '0.1', label: t('Volume d’eau (m³, auto si vide)') },
          { name: 'water_temp_c', type: 'number', step: '0.1', label: t('Température eau (°C)') },
          { name: 'water_ph', type: 'number', step: '0.01', label: 'pH' },
          { name: 'dissolved_oxygen', type: 'number', step: '0.1', label: t('Oxygène dissous (mg/L)') },
        );
      } else {
        const hTypes = ((GT.meta && GT.meta.habitat_types) || ['pen', 'coop', 'loft', 'corral']).filter(h => h !== 'pond');
        fields.push({ name: 'habitat_type', type: 'choice', label: t('Type d’enclos'), choices: hTypes.map(h => ({ value: h, label: t(HABITAT_LABELS[h] || h) })) });
      }
      fields.push({ name: 'notes', type: 'textarea', label: t('Notes') });
      GT.form({
        title: existing ? (isFish ? t('Modifier le bassin') : t('Modifier l’enclos')) : (isFish ? t('Nouveau bassin') : t('Nouvel enclos')),
        wide: true,
        values: cur,
        fields,
        onSubmit: v => call('save_habitat', Object.assign({
          ...v,
          id: existing ? existing.id : undefined,
          animal_type_code: sp.code,
          habitat_type: isFish ? 'pond' : (v.habitat_type || sp.habitat_type || 'pen'),
        }, existing && existing.shape ? { shape: existing.shape } : {})),
        done: isFish ? t('Bassin enregistré.') : t('Enclos enregistré.'),
      });
    };

    const openLinkFeedModal = () => {
      if (!availFeeds.length) {
        GT.alert(t('Aucun aliment disponible'), t('Tous les aliments disponibles de l’entrepôt sont déjà liés, ou ajoutez d’abord un aliment dans Entrepôt & Stocks.'), 'info');
        return;
      }
      GT.form({
        title: t('Lier un aliment de l’entrepôt'),
        values: { warehouse_item_id: availFeeds[0].id, custom_name: '', ration_share_note: '' },
        fields: [
          {
            name: 'warehouse_item_id',
            type: 'choice',
            label: t('Aliment de l’entrepôt central'),
            required: true,
            choices: availFeeds.map(i => ({ value: i.id, label: `${i.name} (${fmt.num(i.quantity, 1)} ${i.unit || 'kg'})` })),
          },
          { name: 'custom_name', label: t('Libellé local pour cette espèce (optionnel)') },
          { name: 'ration_share_note', label: t('Note ration / dosage (optionnel)') },
        ],
        onSubmit: v => call('link_species_feed', sp.code, Number(v.warehouse_item_id), v.custom_name || '', v.ration_share_note || ''),
        done: t('Aliment lié à cette espèce.'),
      });
    };

    const openNutritionModal = (preWhId) => {
      if (!linkedFeeds.length) {
        GT.alert(t('Aucun aliment lié à cette espèce'), t('Ajoutez d’abord un aliment dans Entrepôt & Stocks, puis liez-le à cette espèce (bouton « Lier un aliment de l’entrepôt ») avant de saisir une distribution.'), 'info');
        return;
      }
      const chosen = preWhId ? linkedFeeds.find(i => String(i.warehouse_item_id) === String(preWhId)) : null;
      const first = chosen || linkedFeeds[0];
      GT.form({
        title: t('Nouvelle distribution alimentaire'),
        wide: true,
        values: {
          log_date: GT.today(),
          warehouse_item_id: first.warehouse_item_id,
          unit: first.unit || 'kg',
          deduct_stock: 1,
        },
        fields: [
          { name: 'log_date', type: 'date', label: t('Date'), required: true },
          { name: 'pen_id', type: 'choice', label: isFish ? t('Bassin (optionnel)') : t('Enclos (optionnel)'), choices: [{ value: '', label: t('Tout le groupe') }].concat(habitats.map(h => ({ value: h.id, label: `${h.code}${h.name ? ' — ' + h.name : ''}` }))) },
          { name: 'warehouse_item_id', type: 'choice', label: t('Aliment lié (Entrepôt)'), required: true, choices: linkedFeeds.map(i => ({ value: i.warehouse_item_id, label: `${i.display_name || i.name} (${fmt.num(i.quantity, 1)} ${i.unit})` })) },
          { name: 'quantity', type: 'number', step: '0.1', label: t('Quantité'), required: true },
          { name: 'unit', label: t('Unité') },
          { name: 'cost', type: 'number', step: '1', label: t('Coût total (DA)') },
          { name: 'deduct_stock', type: 'bool', label: t('Déduire automatiquement du stock Entrepôt') },
          { name: 'notes', type: 'textarea', label: t('Notes') },
        ],
        onSubmit: v => call('save_species_nutrition', {
          ...v,
          animal_type_code: sp.code,
          deduct_stock: isCheckedVal(v.deduct_stock),
        }),
        done: t('Distribution enregistrée.'),
      });
    };

    const openHealthModal = () => {
      GT.form({
        title: t('Nouvelle intervention sanitaire'),
        wide: true,
        values: { event_date: GT.today(), event_type: 'treatment', unit: 'dose', deduct_stock: 1 },
        fields: [
          { name: 'event_date', type: 'date', label: t('Date'), required: true },
          { name: 'title', label: t('Libellé du soin'), required: true },
          { name: 'event_type', type: 'choice', label: t('Type'), choices: [
            { value: 'treatment', label: t('Traitement') },
            { value: 'vaccination', label: t('Vaccination') },
            { value: 'vet_visit', label: t('Visite vétérinaire') },
            { value: 'disease', label: t('Maladie') },
            { value: 'water_check', label: t('Contrôle qualité eau') },
          ] },
          { name: 'warehouse_item_id', type: 'choice', label: t('Produit vétérinaire en stock (optionnel)'), choices: [{ value: '', label: '—' }].concat(medItems.map(i => ({ value: i.id, label: `${i.name} (${fmt.num(i.quantity, 1)} ${i.unit})` }))) },
          { name: 'dosage_qty', type: 'number', step: '0.1', label: t('Quantité consommée du stock') },
          { name: 'deduct_stock', type: 'bool', label: t('Déduire du stock Entrepôt') },
          { name: 'treatment', label: t('Traitement / Protocole') },
          { name: 'withdrawal_until', type: 'date', label: t('Délai d’attente jusqu’au') },
          { name: 'cost', type: 'number', step: '1', label: t('Coût (DA)') },
          { name: 'notes', type: 'textarea', label: t('Notes') },
        ],
        onSubmit: v => call('save_species_health', {
          ...v,
          animal_type_code: sp.code,
          deduct_stock: isCheckedVal(v.deduct_stock),
        }),
        done: t('Intervention sanitaire enregistrée.'),
      });
    };

    const openProductionModal = (fixedKey, existing) => {
      const catalog = (d.production_catalog && d.production_catalog.length ? d.production_catalog : null)
        || (GT.meta && GT.meta.production_catalog)
        || DEFAULT_PROD_CATALOG;
      const calcMethods = (d.production_calculation_methods && d.production_calculation_methods.length
        ? d.production_calculation_methods : null)
        || (GT.meta && GT.meta.production_calculation_methods) || [];
      const prodCfg = ss.production || {};
      const enabledKeys = prodCfg.enabled_types || [];
      const customList = prodCfg.custom_types || [];
      const typePrefs = prodCfg.type_prefs || {};
      const choices = [];
      const pushChoice = (value, lbl, unit) => {
        const v = String(value || '').trim();
        if (!v) return;
        if (!choices.some(c => c.value === v)) choices.push({ value: v, label: `${lbl || v} (${unit || 'kg'})` });
      };
      catalog.forEach(pt => {
        if (pt.key !== 'other' && enabledKeys.includes(pt.key)) {
          const pref = typePrefs[pt.key] || {};
          const lbl = I18N.lang === 'ar' ? (pref.label_ar || pt.name_ar || pt.name_fr) : (pref.label_fr || pt.name_fr);
          const canonicalVal = I18N.lang === 'ar'
            ? (pref.label_ar || pt.name_ar || pt.name_fr)
            : (pref.label_fr || pt.name_fr);
          pushChoice(canonicalVal, lbl, pref.unit || pt.default_unit);
        }
      });
      customList.forEach(ct => {
        const lbl = I18N.lang === 'ar' ? (ct.label_ar || ct.label_fr) : (ct.label_fr || ct.label_ar);
        const canonicalVal = I18N.lang === 'ar'
          ? (ct.label_ar || ct.label_fr || ct.key)
          : (ct.label_fr || ct.label_ar || ct.key);
        pushChoice(canonicalVal, lbl, ct.unit);
      });
      if (!choices.length) choices.push({ value: 'Production', label: t('Production') });
      let defType = choices[0].value;
      if (fixedKey) {
        const pt = catalog.find(x => x.key === fixedKey);
        const ct = customList.find(x => x.key === fixedKey);
        const pref = typePrefs[fixedKey] || {};
        const candidates = [
          I18N.lang === 'ar' ? pref.label_ar : pref.label_fr,
          pref.label_fr, pref.label_ar,
          pt && pt.name_fr, pt && pt.name_ar,
          ct && ct.label_fr, ct && ct.label_ar, ct && ct.key,
        ].filter(Boolean);
        const hit = candidates.find(v => choices.some(c => c.value === v));
        if (hit) defType = hit;
      }
      const matchedPt = catalog.find(x => x.key !== 'other' && (
        x.key === fixedKey || x.name_fr === defType || x.name_ar === defType
        || (typePrefs[x.key] && (typePrefs[x.key].label_fr === defType || typePrefs[x.key].label_ar === defType))
      )) || null;
      const matchedCt = customList.find(x => x.label_fr === defType || x.label_ar === defType || x.key === defType)
        || null;
      const src = existing || {};
      const isEdit = !!src.id;
      if (src.metric_type && !choices.some(c => c.value === src.metric_type)) {
        choices.push({ value: src.metric_type, label: src.metric_type });
      }
      const resolveMetricSpec = (valStr) => {
        const vStr = String(valStr || '').trim();
        const pt = catalog.find(x => x.key !== 'other' && (
          x.name_fr === vStr || x.name_ar === vStr || x.key === vStr
          || (typePrefs[x.key] && (typePrefs[x.key].label_fr === vStr || typePrefs[x.key].label_ar === vStr))
        )) || null;
        const ct = !pt ? (customList.find(x => x.label_fr === vStr || x.label_ar === vStr || x.key === vStr) || null) : null;
        return { pt, ct, key: pt ? pt.key : (ct ? ct.key : '') };
      };
      const initSpec = resolveMetricSpec(src.metric_type || defType);
      const pref = typePrefs[fixedKey || (initSpec.pt && initSpec.pt.key) || ''] || {};
      const defPrice = pref.default_price != null ? pref.default_price : ((matchedCt && matchedCt.default_price != null) ? matchedCt.default_price : '');
      const defQuality = pref.quality_standard || (matchedCt && matchedCt.quality_standard) || '';
      const defMethod = pref.calculation_method || (matchedCt && matchedCt.calculation_method)
        || (matchedPt && matchedPt.default_method) || 'manual';
      const defUnitWeight = pref.unit_weight != null ? pref.unit_weight
        : (matchedCt && matchedCt.unit_weight != null ? matchedCt.unit_weight : '');
      const penChoices = [{ value: '', label: t('Aucun') }].concat(
        (d.habitats || []).map(h => ({
          value: String(h.id),
          label: (h.code || '') + (h.name ? ' — ' + h.name : ''),
        }))
      );
      const initValues = {
        log_date: src.log_date || GT.today(),
        metric_type: src.metric_type || defType,
        pen_id: src.pen_id == null ? '' : String(src.pen_id),
        disposition: src.disposition || 'sold',
        lot_or_batch: src.lot_or_batch || '',
        quantity: src.quantity == null ? '' : src.quantity,
        unit: src.unit || pref.unit || (matchedCt && matchedCt.unit) || (matchedPt && (matchedPt.default_unit || matchedPt.unit)) || 'kg',
        unit_price: isEdit ? (src.unit_price == null ? '' : src.unit_price) : (src.unit_price == null ? defPrice : src.unit_price),
        head_count: src.head_count == null ? '' : src.head_count,
        quality_notes: isEdit ? (src.quality_notes || '') : (src.quality_notes || defQuality),
        revenue_amount: src.revenue_amount == null ? '' : src.revenue_amount,
        revenue_pinned: isEdit
          ? (src.revenue_pinned != null
            ? !!Number(src.revenue_pinned)
            : (src.revenue_amount != null && !(Number(src.unit_price || 0) > 0)))
          : false,
        calculation_method: src.calculation_method || defMethod,
        unit_weight: isEdit ? (src.unit_weight == null ? '' : src.unit_weight) : (src.unit_weight == null ? defUnitWeight : src.unit_weight),
        notes: src.notes || '',
      };
      const syncLiveRevenue = (name, val, fctx) => {
        if (!fctx || typeof fctx.collect !== 'function' || typeof fctx.setValue !== 'function') return;
        if (name === 'revenue_amount') {
          const hasManual = String(val == null ? '' : val).trim() !== '';
          fctx.setValue('revenue_pinned', hasManual ? '1' : '0');
          if (!hasManual && typeof PB.computeProductionCalculation === 'function') {
            const cur = fctx.collect();
            const res = PB.computeProductionCalculation(Object.assign({}, cur, { revenue_pinned: false }));
            if (res && res.valid && res.formulaRevenue > 0) fctx.setValue('revenue_amount', res.formulaRevenue);
          }
          return;
        }
        if (name === 'revenue_pinned') {
          if (!isCheckedVal(val) && typeof PB.computeProductionCalculation === 'function') {
            const cur = fctx.collect();
            const res = PB.computeProductionCalculation(Object.assign({}, cur, { revenue_pinned: false }));
            if (res && res.valid) fctx.setValue('revenue_amount', res.formulaRevenue > 0 ? res.formulaRevenue : '');
          }
          return;
        }
        if (['quantity', 'unit_price', 'unit_weight', 'head_count', 'calculation_method', 'disposition'].includes(name)) {
          const cur = fctx.collect();
          if (!isCheckedVal(cur.revenue_pinned) && typeof PB.computeProductionCalculation === 'function') {
            const res = PB.computeProductionCalculation(Object.assign({}, cur, { revenue_pinned: false }));
            if (res && res.valid) {
              fctx.setValue('revenue_amount', res.formulaRevenue > 0 ? res.formulaRevenue : (cur.disposition !== 'sold' ? 0 : ''));
            }
          }
        }
      };
      GT.form({
        title: isEdit ? t('Modifier la production') : t('Nouveau relevé de production'),
        wide: true,
        values: initValues,
        fields: [
          { name: 'log_date', type: 'date', label: t('Date'), required: true },
          { name: 'metric_type', type: 'choice', label: t('Type de production'), required: true, choices },
          { name: 'pen_id', type: 'choice', label: t('Enclos / Habitat'), choices: penChoices },
          { name: 'disposition', type: 'choice', label: t('Destination'), choices: [
            { value: 'sold', label: t('Vendu') },
            { value: 'stored', label: t('Stocké') },
            { value: 'used', label: t('Usage interne') },
          ] },
          { name: 'lot_or_batch', label: t('Lot / Client') },
          { name: 'quantity', type: 'number', step: '0.1', label: t('Quantité'), required: true },
          { name: 'unit', label: t('Unité') },
          { name: 'calculation_method', type: 'choice', label: t('Règle de calcul'), choices: calcMethods.map(m => ({ value: m.key, label: t(m.label_fr) })) },
          { name: 'unit_weight', type: 'number', step: '0.001', label: t('Poids par unité (facultatif — laisser vide pour effacer)') },
          { name: 'unit_price', type: 'number', step: '0.01', label: t('Prix unitaire (DA)') },
          { name: 'head_count', type: 'number', step: '1', label: t('Têtes vendues (optionnel — p. ex. agneaux au poids vif)') },
          { name: 'quality_notes', label: t('Qualité / Calibre') },
          { name: 'revenue_amount', type: 'number', step: '1', label: t('Recette estimée / reçue (DA)') },
          { name: 'revenue_pinned', type: 'checkbox', label: t('Recette manuelle'), checkboxLabel: t('Figer le montant saisi (ne pas recalculer)') },
          { name: 'notes', type: 'textarea', label: t('Notes') },
        ],
        onFieldInput: (name, val, fctx) => {
          syncLiveRevenue(name, val, fctx);
        },
        onFieldChange: (name, val, fctx) => {
          if (!isEdit && name === 'metric_type') {
            const spec = resolveMetricSpec(val);
            const pt = spec.pt;
            const ct = spec.ct;
            const pf = pt ? (typePrefs[pt.key] || {}) : {};
            fctx.setValue('unit', pf.unit || (ct && ct.unit) || (pt && (pt.default_unit || pt.unit)) || 'kg');
            fctx.setValue('unit_weight', pf.unit_weight != null ? pf.unit_weight : (ct && ct.unit_weight != null ? ct.unit_weight : ''));
            fctx.setValue('unit_price', pf.default_price != null ? pf.default_price : (ct && ct.default_price != null ? ct.default_price : ''));
            fctx.setValue('calculation_method', pf.calculation_method || (ct && ct.calculation_method) || (pt && pt.default_method) || 'manual');
            fctx.setValue('quality_notes', pf.quality_standard || (ct && ct.quality_standard) || '');
            syncLiveRevenue('unit_price', '', fctx);
            return;
          }
          syncLiveRevenue(name, val, fctx);
        },
        preview: v => (BL.computeProductionPreviewHtml ? BL.computeProductionPreviewHtml(v, calcMethods) : ''),
        onSubmit: v => {
          const spec = resolveMetricSpec(v.metric_type);
          const payload = {
            ...v,
            metric_key: spec.key || src.metric_key || undefined,
            revenue_pinned: isCheckedVal(v.revenue_pinned),
            animal_type_code: sp.code,
          };
          if (isEdit) payload.id = src.id;
          return call('save_species_production', payload);
        },
        done: t('Production enregistrée.'),
      });
    };

    const openProdSettingsModal = (prodKey) => {
      const catalog = (d.production_catalog && d.production_catalog.length ? d.production_catalog : null)
        || (GT.meta && GT.meta.production_catalog) || DEFAULT_PROD_CATALOG;
      const calcMethods = (d.production_calculation_methods && d.production_calculation_methods.length
        ? d.production_calculation_methods : null)
        || (GT.meta && GT.meta.production_calculation_methods) || [];
      const prodCfg = ss.production || {};
      const prefs = prodCfg.type_prefs || {};
      const cur = prefs[prodKey] || {};
      const pt = catalog.find(x => x.key === prodKey) || null;
      const ct = (prodCfg.custom_types || []).find(x => x.key === prodKey) || null;
      const num = (v) => (v === '' || v == null ? null : +v);
      const pick = (fld) => (cur[fld] != null && cur[fld] !== '' ? cur[fld] : (ct && ct[fld] != null && ct[fld] !== '' ? ct[fld] : ''));
      GT.form({
        title: t('Paramètres du produit'),
        values: {
          calculation_method: pick('calculation_method') || (pt && pt.default_method) || 'manual',
          unit: pick('unit') || (pt && pt.default_unit) || 'kg',
          unit_weight: pick('unit_weight'),
          default_price: pick('default_price'),
          daily_target: pick('daily_target'),
          quality_standard: pick('quality_standard'),
        },
        fields: [
          { name: 'calculation_method', type: 'choice', label: t('Règle de calcul'), choices: calcMethods.map(m => ({ value: m.key, label: t(m.label_fr) })) },
          { name: 'unit', label: t('Unité / poids') },
          { name: 'unit_weight', type: 'number', step: '0.001', label: t('Poids par unité (facultatif)') },
          { name: 'default_price', type: 'number', step: '0.01', label: t('Prix unitaire par défaut (DA)') },
          { name: 'daily_target', type: 'number', step: '0.1', label: t('Objectif journalier') },
          { name: 'quality_standard', label: t('Standard de qualité') },
        ],
        onSubmit: v => {
          const patch = {
            calculation_method: v.calculation_method || 'manual',
            unit: v.unit || 'kg',
            unit_weight: num(v.unit_weight),
            default_price: num(v.default_price),
            daily_target: num(v.daily_target),
            quality_standard: v.quality_standard || '',
          };
          if (ct) {
            const list = (prodCfg.custom_types || []).map(x =>
              (x.key === prodKey ? { ...x, ...patch } : x));
            return call('save_species_settings', sp.code, { production: { custom_types: list } });
          }
          return call('save_species_settings', sp.code, {
            production: { type_prefs: { [prodKey]: patch } },
          });
        },
        done: t('Paramètres du produit enregistrés.'),
      });
    };

    const openTaskModal = (existing) => {
      const cur = existing || { due_date: GT.today(), animal_id: 0, details: '' };
      const animals = (d.animals || []).filter(a => a.status !== 'sold' && a.status !== 'dead' && a.status !== 'deceased');
      const fields = [
        { name: 'title', label: t('Tâche'), required: true, placeholder: t('Parage, contrôle, traitement…') },
        { name: 'due_date', type: 'date', label: t('Échéance'), required: true },
        { name: 'animal_id', type: 'choice', label: t('Sujet / lot'), choices: [{ value: 0, label: t('Toute l’espèce') }].concat(animals.map(a => ({ value: a.id, label: a.tag_or_batch }))) },
        { name: 'details', type: 'textarea', label: t('Détails') },
      ];
      GT.form({
        title: existing ? t('Modifier la tâche') : t('Nouvelle tâche'),
        wide: true,
        values: cur,
        fields,
        onSubmit: v => call('save_species_task', { ...v, animal_type: sp.code, id: existing ? existing.id : undefined }),
        done: t('Tâche enregistrée.'),
      });
    };

    const openCustomLogModal = (existing) => {
      const sections = (ss.menu_config && ss.menu_config.custom_sections) || [];
      const secObj = sections.find(s => s.key === (d.subKey || ''))
        || { key: d.subKey || '', label_fr: d.subKey || '', unit: '', template: 'log' };
      const cur = existing || {
        log_date: GT.today(),
        unit: secObj.unit || '',
        value_num: 0,
      };
      GT.form({
        title: existing ? t('Modifier la fiche') : t('Nouvelle fiche'),
        wide: true,
        values: cur,
        fields: [
          { name: 'log_date', type: 'date', label: t('Date'), required: true },
          { name: 'title', label: t('Libellé') },
          { name: 'value_num', type: 'number', step: '0.01', label: t('Valeur') },
          { name: 'unit', label: t('Unité') },
          { name: 'status', label: t('Statut') },
          { name: 'cost', type: 'number', step: '1', label: t('Coût (DA)') },
          { name: 'revenue', type: 'number', step: '1', label: t('Recette (DA)') },
          { name: 'notes', type: 'textarea', label: t('Notes') },
        ],
        onSubmit: v => call('save_species_custom_log', {
          ...v,
          id: existing ? existing.id : undefined,
          animal_type_code: sp.code,
          section_key: secObj.key || d.subKey || '',
        }),
        done: t('Fiche enregistrée.'),
      });
    };

    return {
      openAnimalModal,
      openHabitatModal,
      openLinkFeedModal,
      openNutritionModal,
      openHealthModal,
      openProductionModal,
      openProdSettingsModal,
      openTaskModal,
      openCustomLogModal,
    };
  };
})();
