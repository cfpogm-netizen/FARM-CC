/* Blocs Lego réutilisables (webui/static/modules/blocks.js).
 * Doit être chargé après modules/_shared.js et avant modules/species.js.
 * Aucun nom d'espèce codé en dur : tout est piloté par species_settings et animal_groups.
 */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return;
  const { GT, html, esc, raw, t, fmt, icon, call, spName, HABITAT_LABELS } = FMC;

  function renderCharacteristicsBanner(summary, sp, _ss) {
    const s = summary || {};
    const badges = Array.isArray(s.badges) ? s.badges : [];
    const traits = Array.isArray(s.traits) ? s.traits : [];
    const notes = String(s.notes || '').trim();
    if (!badges.length && !traits.length && !notes) return '';
    const lang = (typeof I18N !== 'undefined' && I18N.lang === 'ar') ? 'ar' : 'fr';
    const curM = s.current_month ? t('Mois {n}', { n: s.current_month }) : '';
    return GT.section(t('Caractéristiques & saisonnalité'), html`
      <div class="toolbar">
        <div class="grow gt-chip-row">
          ${badges.map(b => html`<span class="pill ${b.active_now ? 'green' : 'dry'}">${lang === 'ar' ? (b.label_ar || b.label_fr) : (b.label_fr || b.label_ar)}${curM ? ` · ${curM}` : ''}</span>`)}
          ${traits.map(tr => {
            const lbl = lang === 'ar' ? (tr.label_ar || tr.label_fr) : (tr.label_fr || tr.label_ar);
            if (!lbl) return '';
            return html`<span class="pill blue">${lbl}${tr.value ? `: ${tr.value}` : ''}</span>`;
          })}
        </div>
        ${sp && sp.code ? html`<button type="button" class="btn small" data-go="#/species/${sp.code}/settings">${icon('settings')}${t('Paramètres')}</button>` : ''}
      </div>
      ${notes ? html`<p class="muted" style="margin:6px 0 0">${notes}</p>` : ''}
    `);
  }

  function _buildSectionChips(sp, ss) {
    if (!sp || !sp.code) return [];
    const c = sp.code;
    const isCows = c === 'cows';
    const lang = I18N.lang === 'ar' ? 'ar' : 'fr';
    const mods = (ss && ss.modules) || (sp && sp.modules) || {};
    const menuItems = Array.isArray(sp.menu_items) ? sp.menu_items.filter(it => it && it.kind !== 'legacy') : [];

    if (menuItems.length) {
      const seen = new Set();
      return menuItems.map(it => {
        const key = it.tab === 'dashboard' ? 'overview'
          : (it.tab === 'food' ? 'nutrition'
            : (it.tab === 'incomes_consumption' && it.kind === 'base' ? 'production'
              : (it.module_key || (it.prod_key ? `prod:${it.prod_key}` : (it.section_key ? `custom:${it.section_key}` : it.tab)))));
        const label = (lang === 'ar' ? (it.label_ar || it.label_fr) : (it.label_fr || it.label_ar)) || t('Section');
        return [key, it.route, label, it.icon || 'paw'];
      }).filter(([, route]) => {
        if (!route || seen.has(route)) return false;
        seen.add(route);
        return true;
      });
    }

    const chips = [
      ['overview', `species/${c}/overview`, t('Tableau de bord'), sp.icon || 'paw'],
      ['list', isCows ? 'herd' : `species/${c}/list`, t('Liste'), 'tag'],
      ['health', isCows ? 'health' : `species/${c}/health`, t('Santé'), 'health'],
      ['nutrition', isCows ? 'fodder' : `species/${c}/nutrition`, t('Alimentation'), 'ration'],
      ['production', `species/${c}/production`, t('Revenus et consommation'), 'finance'],
    ];
    if (mods.groups || mods.resting_place || mods.habitats) chips.push(['groups', `species/${c}/groups`, t('Groupes & lieux de repos'), 'pens']);
    if (mods.genealogy) chips.push(['genealogy', isCows ? 'herd/genealogy' : `species/${c}/genealogy`, t('Généalogie'), 'tag']);
    if (mods.growth) chips.push(['growth', isCows ? 'milk/growth' : `species/${c}/growth`, t('Croissance & GMQ'), 'scale']);
    if (isCows && mods.habitats) chips.push(['habitats', 'pens', t('Parcs'), 'pens']);
    if (mods.tasks) chips.push(['tasks', isCows ? 'herd/tasks' : `species/${c}/tasks`, t('Tâches'), 'tasks']);
    if (mods.sheep_program) chips.push(['sheep_program', 'sheep_program', t('Programme agnelage'), 'calendar']);
    chips.push(['settings', `species/${c}/settings`, t('Paramètres'), 'settings']);
    return chips;
  }

  function renderModuleQuickBar(sp, ss, activeKey) {
    const chips = _buildSectionChips(sp, ss);
    if (chips.length <= 1) return '';
    return html`<div class="toolbar sp-quick-bar" role="navigation" aria-label="${spName(sp)}">
      ${chips.map(([tabKey, route, label, ic]) => html`<button type="button" class="btn small ${activeKey === tabKey ? 'primary' : ''}" data-go="#/${route}">${icon(ic)}${label}</button>`)}
    </div>`;
  }

  const COWS_LEGACY_KEY_MAP = {
    herd: 'list',
    repro: 'list',
    fodder: 'nutrition',
    ration: 'nutrition',
    milk: 'prod:milk',
    pens: 'groups',
  };

  function renderCowsSectionBar(activeKey) {
    const cows = ((GT.meta && GT.meta.animal_types) || []).find(s => s && s.code === 'cows');
    if (!cows) return '';
    const normKey = COWS_LEGACY_KEY_MAP[activeKey] || activeKey;
    return renderModuleQuickBar(cows, { modules: cows.modules || {} }, normKey);
  }

  function _criteriaPills(crit, habitats, spSet) {
    const c = crit || {};
    const ss = spSet || {};
    const gc = (ss.groups_config && typeof ss.groups_config === 'object') ? ss.groups_config : {};
    const dimOpts = (gc.dimension_options && typeof gc.dimension_options === 'object') ? gc.dimension_options : {};
    const divs = (ss.list_meta && ss.list_meta.divisions) || {};
    const customDims = Array.isArray(gc.custom_dimensions) ? gc.custom_dimensions : [];
    const lang = (typeof I18N !== 'undefined' && I18N.lang === 'ar') ? 'ar' : 'fr';
    const optLbl = (it) => (lang === 'ar' ? (it.label_ar || it.label_fr || it.key || '') : (it.label_fr || it.label_ar || it.key || ''));
    const pickLbl = (list, val) => {
      const s = String(val == null ? '' : val);
      const found = (Array.isArray(list) ? list : []).find(it => it && String(it.key || '') === s);
      return found ? optLbl(found) : null;
    };
    const pills = [];
    if (c.production_purpose) {
      pills.push(`${t('Type / Objectif')}: ${pickLbl(dimOpts.purpose || divs.purpose, c.production_purpose) || c.production_purpose}`);
    }
    if (c.age_stage) {
      pills.push(`${t('Stade / Âge')}: ${pickLbl(dimOpts.age_stage || divs.stage, c.age_stage) || c.age_stage}`);
    }
    if (c.batch_cycle) pills.push(`${t('Lot / Cycle')}: ${c.batch_cycle}`);
    if (c.sex) pills.push(`${t('Sexe')}: ${pickLbl(dimOpts.sex || divs.sex, c.sex) || t(c.sex)}`);
    if (c.breed) pills.push(`${t('Race')}: ${c.breed}`);
    if (c.lot) pills.push(`${t('Lot')}: ${c.lot}`);
    if (c.min_age_days != null || c.max_age_days != null) {
      pills.push(`${t('Âge')}: ${c.min_age_days != null ? c.min_age_days : 0}–${c.max_age_days != null ? c.max_age_days : '∞'} ${t('j')}`);
    }
    if (c.min_weight_kg != null || c.max_weight_kg != null) {
      pills.push(`${t('Poids')}: ${c.min_weight_kg != null ? c.min_weight_kg : 0}–${c.max_weight_kg != null ? c.max_weight_kg : '∞'} kg`);
    }
    if (c.pen_id != null && c.pen_id !== '') {
      const h = (habitats || []).find(x => String(x.id) === String(c.pen_id));
      pills.push(`${t('Enclos')}: ${h ? h.code : '#' + c.pen_id}`);
    }
    if (c.custom_criteria && typeof c.custom_criteria === 'object') {
      Object.entries(c.custom_criteria).forEach(([ck, cv]) => {
        if (cv == null || cv === '') return;
        const cd = customDims.find(x => x && x.key === ck);
        const dimLbl = cd ? optLbl(cd) : ck;
        const valLbl = cd ? (pickLbl(cd.options, cv) || cv) : cv;
        pills.push(`${dimLbl}: ${valLbl}`);
      });
    }
    if (c.status) pills.push(`${t('Statut')}: ${t(c.status)}`);
    return pills;
  }

  function renderGroupsTab(d) {
    const sp = d.species || {};
    const isFish = sp.code === 'fish' || sp.habitat_type === 'pond';
    const spSet = d.spSettings || d.species_settings || {};
    const ev = d.groupsEval || d.groups_summary || { groups: [], ungrouped_animals: [], legacy_cow_groups: [] };
    const groups = ev.groups || [];
    const ungrouped = ev.ungrouped_animals || [];
    const legacy = ev.legacy_cow_groups || [];
    const habitats = d.habitats || [];
    const condCount = groups.filter(g => !g.is_manual).length;
    const groupedHeads = groups.reduce((s, g) => s + Number(g.headcount || 0), 0);

    const animals = (d.animals || []).filter(a => a.status === 'active');
    const byPen = {};
    animals.forEach(a => {
      const k = a.pen_id == null ? 'none' : String(a.pen_id);
      (byPen[k] = byPen[k] || []).push(a);
    });
    const placedHeads = animals.filter(a => a.pen_id != null).reduce((s, a) => s + Number(a.count || 1), 0);
    const totalCap = habitats.reduce((s, h) => s + Number(h.capacity || 0), 0);

    return html`
      <dl class="kpi-strip five">
        <div><dt>${t('Groupes configurés')}</dt><dd>${fmt.int(groups.length)}<small>${fmt.int(condCount)} ${t('Conditionnel')}</small></dd></div>
        <div><dt>${isFish ? t('Bassins') : t('Lieux de repos / Enclos')}</dt><dd>${fmt.int(habitats.length)}</dd></div>
        <div><dt>${t('Capacité totale')}</dt><dd>${fmt.int(totalCap)}</dd></div>
        <div><dt>${t('Effectif classé')}</dt><dd>${fmt.int(groupedHeads)}</dd></div>
        <div><dt>${t('Sujets placés')}</dt><dd>${fmt.int(placedHeads)}</dd></div>
      </dl>
      ${GT.section(t('Partitionnement & groupes de l’espèce'), html`
        <div class="toolbar">
          <span class="muted grow">${t('Créez des groupes manuels ou conditionnels (par sexe, race, âge, poids, enclos ou lot).')}</span>
          <button type="button" class="btn small" data-eval-groups>${icon('refresh')}${t('Réévaluer les règles')}</button>
          <button type="button" class="btn primary" data-add-group>${icon('plus')}${t('Nouveau groupe')}</button>
        </div>
        ${groups.length ? html`<div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Nom du groupe')}</th><th>${t('Mode')}</th><th>${t('Critères / Description')}</th><th class="n">${t('Sujets')}</th><th class="n">${t('Effectif')}</th><th>${t('Membres')}</th><th></th></tr></thead>
          <tbody>
            ${groups.map(g => {
              const crits = _criteriaPills(g.criteria, habitats, spSet);
              const members = g.members || [];
              return html`<tr class="static">
                <td><b>${g.name}</b>${g.description ? html`<div class="muted" style="font-size:12px">${g.description}</div>` : ''}</td>
                <td><span class="pill ${g.is_manual ? 'dry' : 'green'}">${t(g.is_manual ? 'Manuel' : 'Conditionnel')}</span>${!g.is_manual && g.priority != null && Number(g.priority) !== 100 ? html` <span class="pill">${t('Priorité')} ${fmt.int(g.priority)}</span>` : ''}</td>
                <td>${crits.length ? html`<div class="gt-chip-row">${crits.map(p => html`<span class="pill blue">${p}</span>`)}</div>` : html`<span class="muted">${t('Affectation manuelle')}</span>`}</td>
                <td class="n">${fmt.int(g.members_count || 0)}</td>
                <td class="n"><b>${fmt.int(g.headcount || 0)}</b></td>
                <td>${members.length ? html`<div class="gt-chip-row">${members.slice(0, 5).map(m => html`<span class="pill">${m.tag_or_batch}</span>`)}${members.length > 5 ? html`<span class="muted">+${members.length - 5}</span>` : ''}</div>` : html`<span class="muted">—</span>`}</td>
                <td class="n"><div class="row-actions">
                  <button type="button" class="btn small" data-edit-group="${g.id}">${t('Modifier')}</button>
                  <button type="button" class="btn small ghost" data-del-group="${g.id}">${t('Supprimer')}</button>
                </div></td>
              </tr>`;
            })}
          </tbody>
        </table></div>` : GT.empty(t('Aucun groupe enregistré'), t('Ajoutez un groupe manuel ou conditionnel pour segmenter ce troupeau.'))}
      `)}
      ${ungrouped.length ? GT.section(t('Sujets actifs sans groupe ({n})', { n: ungrouped.length }), html`
        <div class="tag-row tight">
          ${ungrouped.slice(0, 24).map(a => html`<span class="pill dry">${a.tag_or_batch}${a.avg_weight_kg != null ? ` (${fmt.num(a.avg_weight_kg, 1)} kg)` : ''}</span>`)}
          ${ungrouped.length > 24 ? html`<span class="muted">+${ungrouped.length - 24}</span>` : ''}
        </div>
      `) : ''}
      ${GT.section(isFish ? t('Bassins & répartition') : t('Lieux de repos & répartition par enclos'), html`
        <div class="toolbar">
          <span class="muted grow">${isFish ? t('Gestion des bassins aquacoles : volume d’eau, profondeur, température, pH et oxygène dissous.') : t('Vue bâtiment et couchage : répartition des sujets/lots, capacités et dimensions des enclos.')}</span>
          ${sp.code === 'cows' ? html`<button type="button" class="btn small" data-go="#/pens">${t('Ouvrir Parcs')}</button>` : ''}
          <button type="button" class="btn small" data-add-animal>${icon('plus')}${t('Sujet / Lot')}</button>
          <button type="button" class="btn primary" data-add-habitat>${icon('plus')}${isFish ? t('Nouveau bassin') : t('Nouvel enclos')}</button>
        </div>
        ${habitats.length ? html`<div class="shed-grid">
          ${habitats.map(h => {
            const occList = byPen[String(h.id)] || [];
            const SHED_LIMIT = 8;
            const title = `${h.code}${h.name ? ' — ' + h.name : ''}`;
            const dimsLabel = (h.length_m && h.width_m) ? ` · ${fmt.num(h.length_m, 1)}×${fmt.num(h.width_m, 1)} m (${fmt.num(h.length_m * h.width_m, 1)} m²)` : '';
            const occPct = h.capacity ? `${fmt.num(h.occupancy_pct || Math.round(((h.occupied || 0) / h.capacity) * 100), 0)}%` : '';
            return html`<article class="shed-bay">
              <div class="shed-roof" aria-hidden="true">
                <svg class="shed-roof-svg" viewBox="0 0 400 20" preserveAspectRatio="none">
                  <polygon class="shed-gable" points="0,20 200,2 400,20"></polygon>
                  <polyline class="shed-eaves" points="0,20 200,2 400,20"></polyline>
                </svg>
              </div>
              <div class="shed-head">
                <h3 title="${title}">${title}</h3>
                <span class="shed-count">${fmt.int(h.occupied || 0)}${h.capacity ? ` / ${fmt.int(h.capacity)}` : ''}${occPct ? ` (${occPct})` : ''}</span>
              </div>
              ${isFish ? html`<div class="pond-metrics" style="margin-bottom:8px">
                <span>${t('Volume')}: <b>${fmt.num(h.volume_m3 || 0, 1)} m³</b></span>
                <span>${t('Profondeur')}: <b>${h.depth_m != null ? fmt.num(h.depth_m, 2) + ' m' : '—'}</b></span>
                <span>${t('Temp. eau')}: <b>${h.water_temp_c != null ? fmt.num(h.water_temp_c, 1) + ' °C' : '—'}</b></span>
                <span>pH: <b>${h.water_ph != null ? fmt.num(h.water_ph, 2) : '—'}</b></span>
                <span>O₂: <b>${h.dissolved_oxygen != null ? fmt.num(h.dissolved_oxygen, 1) + ' mg/L' : '—'}</b></span>
              </div>` : ''}
              <div class="shed-yard">
                ${occList.length
                  ? html`<div class="tag-row tight shed-tags">${occList.slice(0, SHED_LIMIT).map(a => a.is_legacy_cattle && a.legacy_kind && a.legacy_id
                    ? html`<button type="button" class="tag sm p-open" data-go="#/animal/${a.legacy_kind}/${a.legacy_id}">${a.tag_or_batch}</button>`
                    : html`<button type="button" class="tag sm p-open" data-edit-animal="${a.id}">${a.tag_or_batch}${Number(a.count || 1) > 1 ? ` ×${a.count}` : ''}</button>`)}</div>`
                  : html`<p class="shed-empty">${t('Espace vide.')}</p>`}
              </div>
              ${h.notes ? html`<p class="muted" style="margin:6px 0 4px;font-size:12px">${h.notes}</p>` : ''}
              <div class="shed-gate">
                <span class="shed-period">${t(HABITAT_LABELS[h.habitat_type] || h.habitat_type || 'Enclos')}${dimsLabel}</span>
                <div class="row-actions">
                  <button type="button" class="btn small" data-edit-habitat="${h.id}">${t('Modifier')}</button>
                  <button type="button" class="btn small ghost" data-del-habitat="${h.id}">${t('Supprimer')}</button>
                  ${occList.length > SHED_LIMIT ? html`<button type="button" class="btn small shed-all-btn" data-more-resting="${h.id}">${t('Voir tout ({n})', { n: occList.length })}</button>` : ''}
                </div>
              </div>
            </article>`;
          })}
        </div>` : GT.empty(isFish ? t('Aucun bassin enregistré') : t('Aucun enclos enregistré'), t('Créez un enclos ou un abri pour répartir les sujets.'))}
        ${(byPen.none || []).length ? html`<div style="margin-top:12px">
          <div class="muted" style="margin-bottom:6px">${t('Sujets / lots sans emplacement ({n})', { n: byPen.none.length })}</div>
          <div class="tag-row">
            ${byPen.none.map(a => a.is_legacy_cattle && a.legacy_kind && a.legacy_id
              ? html`<button type="button" class="tag sm p-open" data-go="#/animal/${a.legacy_kind}/${a.legacy_id}">${a.tag_or_batch}</button>`
              : html`<button type="button" class="tag sm p-open" data-edit-animal="${a.id}">${a.tag_or_batch}${Number(a.count || 1) > 1 ? ` ×${a.count}` : ''}</button>`)}
          </div>
        </div>` : ''}
      `)}
      ${sp.code === 'cows' && legacy.length ? GT.section(t('Groupes physiologiques bovins (hérités)'), html`
        <div class="toolbar">
          <span class="muted grow">${t('{n} groupe(s) bovins gérés dans Parcs & Enclos.', { n: legacy.length })}</span>
          <button type="button" class="btn small" data-go="#/pens">${t('Ouvrir Parcs')}</button>
        </div>
      `) : ''}
    `;
  }

  function openGroupModal(d, existing) {
    const sp = d.species || {};
    const ss = d.spSettings || d.species_settings || {};
    const lm = ss.list_meta || {};
    const gm = ss.groups_meta || {};
    const gc = (ss.groups_config && typeof ss.groups_config === 'object') ? ss.groups_config : (gm.default_groups_config || {});
    const dimOpts = (gc.dimension_options && typeof gc.dimension_options === 'object') ? gc.dimension_options : {};
    const divs = lm.divisions || {};
    const lang = (typeof I18N !== 'undefined' && I18N.lang === 'ar') ? 'ar' : 'fr';
    const optLbl = (it) => (lang === 'ar' ? (it.label_ar || it.label_fr || it.key || '') : (it.label_fr || it.label_ar || it.key || ''));
    const purposeOpts = Array.isArray(dimOpts.purpose) ? dimOpts.purpose : (Array.isArray(divs.purpose) ? divs.purpose : []);
    const stageOpts = Array.isArray(dimOpts.age_stage) ? dimOpts.age_stage : (Array.isArray(divs.stage) ? divs.stage : []);
    const sexOpts = Array.isArray(dimOpts.sex) && dimOpts.sex.length
      ? dimOpts.sex
      : (Array.isArray(divs.sex) && divs.sex.length
        ? divs.sex
        : [
          { key: 'Femelle', label_fr: 'Femelle', label_ar: 'أنثى' },
          { key: 'Mâle', label_fr: 'Mâle', label_ar: 'ذكر' },
          { key: 'Mixte', label_fr: 'Mixte', label_ar: 'مختلط' },
        ]);
    const customDims = Array.isArray(gc.custom_dimensions) ? gc.custom_dimensions : [];
    const exCrit = (existing && existing.criteria && typeof existing.criteria === 'object') ? existing.criteria : {};
    const exCustom = (exCrit.custom_criteria && typeof exCrit.custom_criteria === 'object') ? exCrit.custom_criteria : {};
    const cur = existing ? Object.assign({}, existing, exCrit, {
      is_manual: existing.is_manual ? '1' : '0',
      status: String(exCrit.status || existing.status || 'active').toLowerCase() === 'dead' ? 'deceased' : (exCrit.status || existing.status || ''),
      production_purpose: exCrit.production_purpose || '',
      age_stage: exCrit.age_stage || '',
      batch_cycle: exCrit.batch_cycle || '',
      priority: existing.priority != null ? existing.priority : 100,
    }) : { is_manual: '0', status: 'active', production_purpose: '', age_stage: '', batch_cycle: '', priority: 100 };
    customDims.forEach(cd => {
      if (cd && cd.key) cur[`cc_${cd.key}`] = exCustom[cd.key] || '';
    });
    const penChoices = [{ value: '', label: t('Tous les enclos') }].concat(
      (d.habitats || []).map(h => ({ value: String(h.id), label: `${h.code}${h.name ? ' — ' + h.name : ''}` }))
    );
    const isCond = v => String(v.is_manual) !== '1';
    const fields = [
      { name: 'name', label: t('Nom du groupe'), required: true, placeholder: t('Ex : Sevrés < 90j') },
      { name: 'description', label: t('Description') },
      { name: 'is_manual', type: 'choice', label: t('Mode d’affectation'), choices: [
        { value: '0', label: t('Conditionnel (critères automatiques)') },
        { value: '1', label: t('Manuel (choix sur la fiche animal)') },
      ] },
      { name: 'priority', type: 'number', step: '1', label: t('Priorité (plus petit = prioritaire)'), show: isCond },
      purposeOpts.length
        ? { name: 'production_purpose', type: 'choice', label: t('Type de production / Objectif'), show: isCond, choices: [{ value: '', label: t('Tous') }].concat(purposeOpts.map(it => ({ value: it.key, label: optLbl(it) }))) }
        : { name: 'production_purpose', label: t('Type de production / Objectif'), show: isCond },
      stageOpts.length
        ? { name: 'age_stage', type: 'choice', label: t('Âge / Stade'), show: isCond, choices: [{ value: '', label: t('Tous') }].concat(stageOpts.map(it => ({ value: it.key, label: optLbl(it) }))) }
        : { name: 'age_stage', label: t('Âge / Stade'), show: isCond },
      { name: 'batch_cycle', label: t('Lot / Cycle'), show: isCond },
      { name: 'sex', type: 'choice', label: t('Sexe'), show: isCond, choices: [{ value: '', label: t('Tous') }].concat(sexOpts.map(it => ({ value: it.key, label: optLbl(it) }))) },
      { name: 'breed', label: t('Race / Souche (contient)'), show: isCond },
      { name: 'lot', label: t('Lot'), show: isCond },
      { name: 'min_age_days', type: 'number', step: '1', label: t('Âge minimum (jours)'), show: isCond },
      { name: 'max_age_days', type: 'number', step: '1', label: t('Âge maximum (jours)'), show: isCond },
      { name: 'min_weight_kg', type: 'number', step: '0.1', label: t('Poids minimum (kg)'), show: isCond },
      { name: 'max_weight_kg', type: 'number', step: '0.1', label: t('Poids maximum (kg)'), show: isCond },
      { name: 'pen_id', type: 'choice', label: t('Enclos / Habitat'), show: isCond, choices: penChoices },
      { name: 'status', type: 'choice', label: t('Statut'), show: isCond, choices: [
        { value: 'active', label: t('Actif') },
        { value: 'closed', label: t('Clôturé') },
        { value: 'sold', label: t('Vendu') },
        { value: 'sick', label: t('Malade') },
        { value: 'deceased', label: t('Décédé') },
      ] },
    ];
    customDims.forEach(cd => {
      if (!cd || !cd.key) return;
      const cOpts = Array.isArray(cd.options) ? cd.options : [];
      fields.push(cOpts.length
        ? { name: `cc_${cd.key}`, type: 'choice', label: optLbl(cd), show: isCond, choices: [{ value: '', label: t('Tous') }].concat(cOpts.map(co => ({ value: co.key || co.label_fr, label: optLbl(co) }))) }
        : { name: `cc_${cd.key}`, label: optLbl(cd), show: isCond });
    });
    GT.form({
      title: existing ? t('Modifier le groupe') : t('Nouveau groupe'),
      wide: true,
      values: cur,
      fields,
      onSubmit: async (v) => {
        const manual = String(v.is_manual) === '1';
        const customCriteria = Object.assign({}, exCustom);
        customDims.forEach(cd => {
          if (!cd || !cd.key) return;
          const cv = String(v[`cc_${cd.key}`] || '').trim();
          if (cv) customCriteria[cd.key] = cv;
          else delete customCriteria[cd.key];
        });
        const criteria = manual ? {} : {
          production_purpose: v.production_purpose || undefined,
          age_stage: v.age_stage || undefined,
          batch_cycle: v.batch_cycle || undefined,
          sex: v.sex || undefined,
          breed: v.breed || undefined,
          lot: v.lot || undefined,
          min_age_days: v.min_age_days,
          max_age_days: v.max_age_days,
          min_weight_kg: v.min_weight_kg,
          max_weight_kg: v.max_weight_kg,
          pen_id: v.pen_id,
          status: v.status || undefined,
          custom_criteria: Object.keys(customCriteria).length ? customCriteria : undefined,
        };
        const saved = await call('save_animal_group', sp.code, {
          id: existing ? existing.id : undefined,
          name: v.name,
          description: v.description,
          is_manual: manual,
          priority: v.priority !== '' && v.priority != null ? Number(v.priority) : 100,
          criteria,
        });
        if (!saved.is_manual) {
          await call('evaluate_animal_groups', sp.code, true);
        }
        return saved;
      },
      done: t('Groupe enregistré.'),
    });
  }

  function renderRestingPlaceTab(d) {
    return renderGroupsTab(d);
  }

  function renderGenealogyTab(d) {
    const gen = d.genealogy || {};
    const animals = gen.animals || [];
    const sel = gen.selected || null;
    const ped = gen.pedigree || null;
    const inb = gen.inbreeding || { detected: false, shared_ancestors: [] };
    const off = gen.offspring || [];

    const renderNode = (node) => {
      if (!node) return '';
      return html`<ul class="pedigree"><li>
        <span class="ped-card">
          <b>${node.tag_or_batch || ('#' + node.id)}</b>
          ${node.name ? html` · ${node.name}` : ''}
          ${node.birth_or_stock_date ? html` <span class="muted">(${fmt.date(node.birth_or_stock_date)})</span>` : ''}
        </span>
        ${(node.dam || node.sire) ? html`<ul>
          ${node.dam ? html`<li class="rel"><span>${t('Mère')}</span>${renderNode(node.dam)}</li>` : ''}
          ${node.sire ? html`<li class="rel"><span>${t('Père')}</span>${renderNode(node.sire)}</li>` : ''}
        </ul>` : ''}
      </li></ul>`;
    };

    return html`
      ${inb.detected ? html`<div class="alert-band" role="alert">${icon('warn')}<div>
        <b>${t('Consanguinité détectée')}</b>
        <div>${t('Ancêtre(s) commun(s) dans les lignées paternelle et maternelle :')} ${(inb.shared_ancestors || []).map(x => x.tag_or_batch).join(', ')}</div>
      </div></div>` : ''}
      <div class="toolbar">
        <label for="sp-gen-select"><b>${t('Sujet')}</b></label>
        <select class="field-in" id="sp-gen-select" data-gen-animal-select>
          ${animals.length ? animals.map(a => html`<option value="${a.id}" ${sel && a.id === sel.id ? raw('selected') : ''}>${a.tag_or_batch}${a.name ? ' — ' + a.name : ''}</option>`) : html`<option value="">${t('Aucun sujet')}</option>`}
        </select>
        <button type="button" class="btn small" data-add-animal>${icon('plus')}${t('Sujet / Lot')}</button>
      </div>
      ${GT.section(t('Arbre généalogique (3 générations)'), ped && ped.animal ? renderNode({
        ...ped.animal,
        dam: ped.dam,
        sire: ped.sire,
      }) : GT.empty(t('Aucune généalogie disponible'), t('Renseignez les parents (père/mère) sur la fiche des sujets.')))}
      ${GT.section(t('Descendance directe ({n})', { n: off.length }), off.length ? html`<div class="table-wrap"><table class="t">
        <thead><tr><th>${t('Boucle / Lot')}</th><th>${t('Nom')}</th><th>${t('Sexe')}</th><th>${t('Race')}</th><th>${t('Naissance / Entrée')}</th></tr></thead>
        <tbody>${off.map(c => html`<tr class="static">
          <td><b>${c.tag_or_batch}</b></td>
          <td>${c.name || '—'}</td>
          <td>${c.sex ? t(c.sex) : '—'}</td>
          <td>${c.breed || '—'}</td>
          <td>${c.birth_or_stock_date ? fmt.date(c.birth_or_stock_date) : '—'}</td>
        </tr>`)}</tbody>
      </table></div>` : html`<p class="muted">${t('Aucune descendance enregistrée pour ce sujet.')}</p>`)}
    `;
  }

  function renderGrowthTab(d) {
    const sp = d.species || {};
    const gr = d.growthSummary || {};
    const rows = gr.animals || [];
    const weights = gr.weights || [];
    const sum = gr.summary || {};
    const selectedAid = String(d._growthAnimalId || '');

    const subjectChoices = [];
    const seenSub = new Set();
    rows.forEach(r => {
      if (r && r.id != null && !seenSub.has(String(r.id))) {
        seenSub.add(String(r.id));
        subjectChoices.push({ id: String(r.id), label: `${r.tag_or_batch}${r.name ? ' — ' + r.name : ''}` });
      }
    });
    weights.forEach(w => {
      if (w && w.animal_id != null && !seenSub.has(String(w.animal_id))) {
        seenSub.add(String(w.animal_id));
        subjectChoices.push({ id: String(w.animal_id), label: w.tag_or_batch || `#${w.animal_id}` });
      }
    });

    const filteredWeights = selectedAid
      ? weights.filter(w => String(w.animal_id) === selectedAid)
      : weights;

    let curveHtml = '';
    if (typeof Charts !== 'undefined' && Charts.line && filteredWeights.length) {
      const sortedW = filteredWeights
        .map(w => ({
          ...w,
          iso: String(w.day || '').slice(0, 10),
          x: Date.parse(String(w.day || '').slice(0, 10) + 'T00:00:00'),
          y: Number(w.weight),
        }))
        .filter(w => w.iso && Number.isFinite(w.x) && Number.isFinite(w.y))
        .sort((a, b) => a.x - b.x || Number(a.id || 0) - Number(b.id || 0));

      if (sortedW.length) {
        const colors = ['#2c74a7', '#4c9a3a', '#d98a1e', '#8b5cf6'];
        const xDates = Array.from(new Set(sortedW.map(w => w.iso))).sort();
        const xLabels = [];
        if (xDates.length === 1) {
          xLabels.push({ x: Date.parse(xDates[0] + 'T00:00:00'), label: fmt.dayMonth(xDates[0]) });
        } else {
          const step = Math.max(1, Math.floor((xDates.length - 1) / 4));
          for (let i = 0; i < xDates.length; i += step) {
            xLabels.push({ x: Date.parse(xDates[i] + 'T00:00:00'), label: fmt.dayMonth(xDates[i]) });
          }
          const lastIso = xDates[xDates.length - 1];
          if (xLabels[xLabels.length - 1].label !== fmt.dayMonth(lastIso)) {
            xLabels.push({ x: Date.parse(lastIso + 'T00:00:00'), label: fmt.dayMonth(lastIso) });
          }
        }
        if (selectedAid) {
          curveHtml = raw(Charts.line({
            points: sortedW.map(w => ({
              x: w.x,
              y: w.y,
              tip: `<b>${esc(w.tag_or_batch || '')}</b> · ${esc(fmt.num(w.y, 2))} kg · ${esc(fmt.date(w.iso))}`,
            })),
            color: colors[0],
            area: true,
            smooth: true,
            markers: true,
            height: 210,
            xLabels,
            yFmt: v => fmt.num(v, 1),
            label: t('Courbe d’évolution du poids'),
          }));
        } else {
          const byAid = new Map();
          sortedW.forEach(w => {
            const k = String(w.animal_id || w.tag_or_batch || '0');
            if (!byAid.has(k)) byAid.set(k, { label: w.tag_or_batch || `#${k}`, points: [] });
            byAid.get(k).points.push({
              x: w.x,
              y: w.y,
              tip: `${esc(fmt.num(w.y, 2))} kg (${esc(fmt.date(w.iso))})`,
            });
          });
          const seriesList = Array.from(byAid.values());
          if (seriesList.length <= 4) {
            curveHtml = raw(Charts.line({
              series: seriesList.map((sr, idx) => ({
                label: sr.label,
                color: colors[idx % colors.length],
                points: sr.points,
              })),
              smooth: true,
              markers: true,
              height: 210,
              xLabels,
              yFmt: v => fmt.num(v, 1),
              label: t('Courbe d’évolution du poids'),
            }));
          } else {
            const byDay = new Map();
            sortedW.forEach(w => {
              const b = byDay.get(w.iso) || { x: w.x, iso: w.iso, sum: 0, count: 0 };
              b.sum += w.y;
              b.count += 1;
              byDay.set(w.iso, b);
            });
            const avgPts = Array.from(byDay.values()).sort((a, b) => a.x - b.x).map(b => {
              const avg = b.sum / b.count;
              return { x: b.x, y: avg, tip: `<b>${esc(fmt.num(avg, 2))} kg</b> (${fmt.int(b.count)}) · ${esc(fmt.date(b.iso))}` };
            });
            curveHtml = raw(Charts.line({
              points: avgPts,
              color: colors[0],
              area: true,
              smooth: true,
              markers: true,
              height: 210,
              xLabels,
              yFmt: v => fmt.num(v, 1),
              label: t('Courbe d’évolution du poids'),
            }));
          }
        }
      }
    }

    return html`
      <dl class="kpi-strip">
        <div><dt>${t('Sujets pesés')}</dt><dd>${fmt.int(sum.weighed_count || 0)}</dd></div>
        <div><dt>${t('GMQ 0–30 j moyen')}</dt><dd>${sum.avg_gmq_0_30_g != null ? fmt.num(sum.avg_gmq_0_30_g, 1) : '—'}<small>${t('g/j')}</small></dd></div>
        <div><dt>${t('GMQ 30–90 j moyen')}</dt><dd>${sum.avg_gmq_30_90_g != null ? fmt.num(sum.avg_gmq_30_90_g, 1) : '—'}<small>${t('g/j')}</small></dd></div>
        <div><dt>${t('Pesées enregistrées')}</dt><dd>${fmt.int(sum.weights_logged || 0)}</dd></div>
      </dl>
      ${GT.section(t('Courbe d’évolution du poids'), html`
        <div class="toolbar">
          <label for="sp-growth-curve-sel"><b>${t('Sujet / Lot')}</b></label>
          <select class="field-in in-md" id="sp-growth-curve-sel" data-growth-animal-select>
            <option value="">${t('Tous les sujets')}</option>
            ${subjectChoices.map(c => html`<option value="${esc(c.id)}" ${selectedAid === c.id ? raw('selected') : ''}>${c.label}</option>`)}
          </select>
        </div>
        ${curveHtml || GT.empty(t('Aucune pesée pour tracer la courbe'), t('Ajoutez au moins une pesée pour visualiser l’évolution du poids.'))}
      `)}
      ${GT.section(t('Croissance & GMQ par sujet'), html`
        <div class="toolbar">
          <span class="muted grow">${t('Suivi du gain moyen quotidien (GMQ) et des pesées périodiques.')}</span>
          <button type="button" class="btn primary" data-add-weight>${icon('plus')}${t('Nouvelle pesée')}</button>
        </div>
        <div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Boucle / Lot')}</th><th class="n">${t('Naissance (kg)')}</th><th class="n">${t('30 j (kg)')}</th><th class="n">${t('90 j (kg)')}</th><th class="n">${t('Dernier poids (kg)')}</th><th class="n">${t('GMQ 0–30 (g/j)')}</th><th class="n">${t('GMQ 30–90 (g/j)')}</th></tr></thead>
          <tbody>${rows.length ? rows.map(r => html`<tr class="static">
            <td><b>${r.tag_or_batch}</b>${r.name ? html` <span class="muted">${r.name}</span>` : ''}</td>
            <td class="n">${r.bw_kg != null ? fmt.num(r.bw_kg, 2) : '—'}</td>
            <td class="n">${r.w30_kg != null ? fmt.num(r.w30_kg, 2) : '—'}</td>
            <td class="n">${r.w90_kg != null ? fmt.num(r.w90_kg, 2) : '—'}</td>
            <td class="n"><b>${r.avg_weight_kg != null ? fmt.num(r.avg_weight_kg, 2) : '—'}</b></td>
            <td class="n">${r.gmq_0_30_g != null ? fmt.num(r.gmq_0_30_g, 1) : '—'}</td>
            <td class="n">${r.gmq_30_90_g != null ? fmt.num(r.gmq_30_90_g, 1) : '—'}</td>
          </tr>`) : html`<tr class="static"><td colspan="7">${GT.empty(t('Aucun sujet enregistré'), '')}</td></tr>`}</tbody>
        </table></div>
      `)}
      ${GT.section(t('Historique des pesées'), html`
        <div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Date')}</th><th>${t('Sujet / Lot')}</th><th class="n">${t('Poids (kg)')}</th><th>${t('Notes')}</th><th></th></tr></thead>
          <tbody>${filteredWeights.length ? filteredWeights.map(w => {
            const canEdit = w.id != null && String(w.animal_type || sp.code) === String(sp.code);
            return html`<tr class="static">
              <td>${fmt.date(w.day)}</td>
              <td><b>${w.tag_or_batch}</b></td>
              <td class="n">${fmt.num(w.weight, 2)}</td>
              <td>${w.notes || '—'}</td>
              <td class="n">${canEdit ? html`<div class="row-actions">
                <button type="button" class="btn small" data-edit-weight="${w.id}">${t('Modifier')}</button>
                <button type="button" class="btn small ghost" data-del-weight="${w.id}">${t('Supprimer')}</button>
              </div>` : ''}</td>
            </tr>`;
          }) : html`<tr class="static"><td colspan="5">${GT.empty(t('Aucune pesée enregistrée'), t('Enregistrez une première pesée avec le bouton ci-dessus.'))}</td></tr>`}</tbody>
        </table></div>
      `)}
    `;
  }

  function openWeightModal(d, existing) {
    const sp = d.species || {};
    const targetAid = existing && existing.animal_id != null ? String(existing.animal_id) : '';
    const animals = (d.animals || []).filter(
      a => (targetAid && String(a.id) === targetAid) || (a.status !== 'sold' && a.status !== 'dead' && a.status !== 'deceased')
    );
    if (!animals.length) {
      GT.alert(t('Aucun sujet'), t('Ajoutez d’abord un sujet ou un lot actif avant d’enregistrer une pesée.'), 'info');
      return;
    }
    const defaultAid = (d._growthAnimalId && animals.some(a => String(a.id) === String(d._growthAnimalId)))
      ? d._growthAnimalId
      : animals[0].id;
    const values = existing
      ? {
        id: existing.id,
        animal_id: existing.animal_id,
        day: String(existing.day || GT.today()).slice(0, 10),
        weight: existing.weight != null ? existing.weight : '',
        notes: existing.notes || existing.details || '',
      }
      : { day: GT.today(), animal_id: defaultAid, weight: '', notes: '' };
    GT.form({
      title: existing ? t('Modifier la pesée') : t('Nouvelle pesée'),
      values,
      fields: [
        { name: 'animal_id', type: 'choice', label: t('Sujet / Lot'), required: true, choices: animals.map(a => ({ value: a.id, label: `${a.tag_or_batch}${a.name ? ' — ' + a.name : ''}` })) },
        { name: 'day', type: 'date', label: t('Date de pesée'), required: true },
        { name: 'weight', type: 'number', step: '0.1', label: t('Poids (kg)'), required: true },
        { name: 'notes', label: t('Notes') },
      ],
      onSubmit: v => call('save_species_weight', sp.code, existing ? Object.assign({}, v, { id: existing.id }) : v),
      done: t('Pesée enregistrée.'),
    });
  }

  function computeProductionPreviewHtml(values, calcMethods) {
    const pb = globalThis.PreloadBackend;
    let method = String((values && values.calculation_method) || 'manual');
    let computedVal = null;
    let rev = 0;
    if (pb && typeof pb.computeProductionCalculation === 'function') {
      const calc = pb.computeProductionCalculation(values);
      if (!calc || !calc.valid) return '';
      method = calc.method;
      computedVal = calc.computedValue;
      rev = calc.revenue;
    } else {
      const qty = parseFloat(values.quantity);
      if (Number.isNaN(qty) || qty <= 0) return '';
      const uw = values.unit_weight !== '' && values.unit_weight != null ? parseFloat(values.unit_weight) : null;
      const hc = values.head_count !== '' && values.head_count != null ? parseInt(values.head_count, 10) : null;
      const up = values.unit_price !== '' && values.unit_price != null ? parseFloat(values.unit_price) : 0;
      const expRev = values.revenue_amount !== '' && values.revenue_amount != null ? parseFloat(values.revenue_amount) : null;
      const disp = String(values.disposition || 'sold');
      let effective = qty;
      if (method === 'per_head' || method === 'per_animal') {
        const heads = (hc && hc > 0) ? hc : 1;
        effective = Math.round(qty * heads * 1000) / 1000;
        if (uw != null && !Number.isNaN(uw) && uw !== 0) computedVal = Math.round(effective * uw * 1000) / 1000;
        else if (hc && hc > 0) computedVal = effective;
      } else if (method === 'fixed') {
        effective = 1;
        computedVal = Math.round(((uw != null && !Number.isNaN(uw) && uw !== 0) ? uw : qty) * 1000) / 1000;
      } else if (uw != null && !Number.isNaN(uw) && uw !== 0) {
        computedVal = Math.round(qty * uw * 1000) / 1000;
      }
      if (expRev != null && !Number.isNaN(expRev)) {
        rev = Math.round(expRev * 100) / 100;
      } else if (disp === 'sold' && !Number.isNaN(up) && up > 0) {
        let billable = qty;
        if ((method === 'per_head' || method === 'per_animal') && (hc || (uw != null && uw !== 0))) {
          billable = computedVal != null ? computedVal : effective;
        } else if (method === 'fixed') {
          billable = computedVal != null ? computedVal : qty;
        } else if (uw != null && !Number.isNaN(uw) && uw !== 0) {
          billable = computedVal;
        }
        rev = Math.round(billable * up * 100) / 100;
      }
    }
    const mInfo = (calcMethods || []).find(m => m.key === method);
    const mLbl = mInfo ? t(mInfo.label_fr) : method;
    return html`<b>${t('Aperçu calcul')}</b> · ${t('Méthode')} : <b>${mLbl}</b>${computedVal != null ? html` · ${t('Volume calculé')} : <b>${fmt.num(computedVal, 3)} kg/u</b>` : ''} · ${t('Recette estimée')} : <b>${fmt.int(rev)} ${t('DA')}</b>`;
  }

  globalThis.FarmLegoBlocks = {
    renderCharacteristicsBanner,
    renderModuleQuickBar,
    renderCowsSectionBar,
    renderGroupsTab,
    openGroupModal,
    renderRestingPlaceTab,
    renderGenealogyTab,
    renderGrowthTab,
    openWeightModal,
    computeProductionPreviewHtml,
  };
})();
