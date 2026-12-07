/* Helpers communs des modules multi-espèces — extrait de farm_modules.js (comportement inchangé).
 * Exposé via globalThis.FarmModuleCommon ; GT.renderHabitatShape / GT.openIconPickerModal
 * restent publics ici, comme dans farm_modules.js d'origine.
 */
(function () {
  'use strict';
  const GT = window.GT;
  if (!GT) return;
  const { html, esc, raw, t, fmt, icon, $, $$ } = GT;
  const P = GT.pages;
  const call = (m, ...a) => Bridge.call(m, ...a);

  const SHAPE_LABELS = {
    rectangle: 'Rectangle',
    square: 'Carré',
    l_shape: 'Forme en L',
    circle_oval: 'Cercle / Ovale',
  };
  const HABITAT_LABELS = {
    pen: 'Enclos',
    coop: 'Poulailler',
    loft: 'Pigeonnier',
    corral: 'Parc / Corral',
    pond: 'Bassin (Poissons)',
  };
  const GROWTH_STAGES = [
    ['seeded', 'Semis'],
    ['growing', 'Croissance végétative'],
    ['flowering', 'Floraison'],
    ['ready', 'Prêt à récolter'],
    ['harvested', 'Récoltée'],
    ['archived', 'Archivée'],
  ];
  const STAGE_LABEL = Object.fromEntries(GROWTH_STAGES);
  const WAREHOUSE_CATEGORIES = [
    ['all', 'Toutes'],
    ['feed', 'Aliments'],
    ['supplement', 'Suppléments'],
    ['equipment', 'Équipement'],
    ['harvested_crop', 'Récoltes exportées'],
    ['medicine', 'Médicaments / Véto'],
    ['other', 'Autre'],
  ];
  const DEFAULT_PROD_CATALOG = [
    { key: 'milk', name_fr: 'Lait', name_ar: 'الحليب', default_unit: 'L', icon: 'milk', default_method: 'per_animal' },
    { key: 'meat', name_fr: 'Viande', name_ar: 'اللحم', default_unit: 'kg', icon: 'meat', default_method: 'per_kg_gain' },
    { key: 'live_production', name_fr: 'Animaux vivants (poids vif)', name_ar: 'حيوانات حية (الوزن الحي)', default_unit: 'kg', icon: 'live_production', default_method: 'per_head' },
    { key: 'hides_leather', name_fr: 'Peaux / Cuir', name_ar: 'الجلود', default_unit: 'pièces', icon: 'hides_leather', default_method: 'per_head' },
    { key: 'eggs', name_fr: 'Œufs', name_ar: 'البيض', default_unit: 'unités', icon: 'eggs', default_method: 'per_head' },
    { key: 'organic_waste', name_fr: 'Fumier / Déchets organiques', name_ar: 'السماد العضوي / المخلفات العضوية', default_unit: 'kg', icon: 'organic_waste', default_method: 'per_head' },
    { key: 'fur', name_fr: 'Fourrure / Laine', name_ar: 'الفراء', default_unit: 'kg', icon: 'fur', default_method: 'per_animal' },
    { key: 'honey', name_fr: 'Miel', name_ar: 'العسل', default_unit: 'kg', icon: 'honey', default_method: 'per_cycle' },
    { key: 'other', name_fr: 'Autre', name_ar: 'أخرى', default_unit: 'kg', icon: 'other', default_method: 'manual' },
  ];
  const CARE_LABELS = {
    irrigation: 'Irrigation / Arrosage',
    fertilizer: 'Fertilisation',
    pesticide: 'Traitement phytosanitaire',
    weeding: 'Désherbage / Travail du sol',
    harvest_prep: 'Préparation récolte',
    other: 'Autre',
  };
  const SHEEP_LOT_LABELS = {
    dry: 'Brebis taries',
    nurs: 'Brebis allaitantes',
    flush: 'Brebis à lutter (flushing)',
    ram: 'Béliers',
    lamb: 'Agneaux',
    elamb: 'Agnelles',
  };

  const spName = (item) => {
    if (!item) return '';
    return I18N.lang === 'ar' ? (item.name_ar || item.name_fr || item.code) : (item.name_fr || item.name_ar || item.code);
  };
  const isCheckedVal = (val) => val === true || val === 1 || val === '1' || val === 'on' || val === 'true';

  /* ------------------------------------------------ helper: visual enclosure shape SVG/card */
  GT.renderHabitatShape = function (shape, habitatType, opts) {
    const s = shape || (habitatType === 'pond' ? 'circle_oval' : 'rectangle');
    const isPond = habitatType === 'pond';
    const o = opts || {};
    if (globalThis.PreloadUI && typeof globalThis.PreloadUI.shapeBadge === 'function') {
      return globalThis.PreloadUI.shapeBadge({
        shape: s,
        containerType: habitatType || 'pen',
        label: t(SHAPE_LABELS[s] || s),
        length_m: o.length_m,
        width_m: o.width_m,
        depth_m: o.depth_m,
      });
    }
    const dim = [];
    if (o.length_m) dim.push(`${fmt.num(o.length_m, 1)} m`);
    if (o.width_m) dim.push(`${fmt.num(o.width_m, 1)} m`);
    if (isPond && o.depth_m) dim.push(`${fmt.num(o.depth_m, 1)} m prof.`);
    let svgInner = '';
    if (s === 'square') {
      svgInner = `<rect x="26" y="10" width="48" height="48" rx="4" class="shape-stroke"/>`;
    } else if (s === 'l_shape') {
      svgInner = `<path d="M16 10h34v22h34v26H16z" class="shape-stroke"/>`;
    } else if (s === 'circle_oval') {
      svgInner = `<ellipse cx="50" cy="34" rx="38" ry="24" class="shape-stroke"/>`;
    } else {
      svgInner = `<rect x="12" y="12" width="76" height="44" rx="4" class="shape-stroke"/>`;
    }
    return html`<div class="shape-badge ${isPond ? 'is-pond' : ''} shape-${s}">
      <svg viewBox="0 0 100 68" aria-hidden="true">${raw(svgInner)}</svg>
      <div class="shape-meta">
        <span>${t(SHAPE_LABELS[s] || s)}</span>
        ${dim.length ? html`<small>${dim.join(' × ')}</small>` : ''}
      </div>
    </div>`;
  };

  /* ------------------------------------------------ helper: SVG Icon Picker Modal */
  GT.openIconPickerModal = function (category, current, onPick) {
    const catalog = (GT.meta && GT.meta.icon_catalog) || [];
    const filtered = catalog.filter(ic => {
      const grp = ic.group || ic.category;
      return !category || grp === category || grp === 'all';
    });
    const items = filtered.length ? filtered : catalog;
    const dlg = $('#dlg');
    dlg.className = 'wide';
    dlg.innerHTML = html`
      <div class="dlg-head"><h2>${t('Choisir une icône')}</h2><button class="btn small ghost" type="button" data-close aria-label="${t('Fermer')}">×</button></div>
      <div class="dlg-body">
        <div class="icon-picker-grid">
          ${items.map(ic => {
            const key = ic.id || ic.key || 'paw';
            const lbl = I18N.lang === 'ar' ? (ic.label_ar || ic.label_fr || ic.label || key) : (ic.label_fr || ic.label || key);
            return html`<button type="button" class="icon-pick-btn ${key === current ? 'is-selected' : ''}" data-pick-icon="${key}">
              ${icon(key)}<span>${lbl}</span>
            </button>`;
          })}
        </div>
      </div>`.s;
    dlg.onclick = (e) => {
      if (e.target.closest('[data-close]')) { dlg.close(); return; }
      const b = e.target.closest('[data-pick-icon]');
      if (b) {
        const key = b.dataset.pickIcon;
        dlg.close();
        if (onPick) onPick(key);
      }
    };
    if (dlg.open) dlg.close();
    dlg.showModal();
  };

  /* ------------------------------------------------ Species Page (#/species/<code>/<tab>) */
  const SP_SETTINGS_TABS = [
    ['general', 'Général & reproduction'],
    ['alerts', 'Seuils d’alerte'],
    ['production', 'Production'],
    ['rations', 'Rationnement'],
    ['health_rules', 'Règles de santé par phase'],
  ];

  globalThis.FarmModuleCommon = { GT, html, esc, raw, t, fmt, icon, $, $$, P, call, SHAPE_LABELS, HABITAT_LABELS, GROWTH_STAGES, STAGE_LABEL, WAREHOUSE_CATEGORIES, DEFAULT_PROD_CATALOG, CARE_LABELS, SHEEP_LOT_LABELS, spName, isCheckedVal, SP_SETTINGS_TABS };
})();
