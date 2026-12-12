/* Navigation latérale & barre de titre (GT.buildNav / GT.buildTitlebar) — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, $$, GT, html, parseRoute, raw, t } = AC;

  /* ------------------------------------------------------------------ navigation */
  /* Menu unifié : toutes les espèces (y compris Vaches) utilisent les
   * entrées résolues par le serveur (resolve_species_menu). Les anciennes
   * routes (#/herd, #/milk, #/fodder, #/pens, #/repro, #/ration, etc.) restent
   * accessibles et sont rattachées à l'onglet actif via currentNavTarget(). */
  const NAV_SECTIONS_KEY = 'gt_nav_sections';
  const NAV_CLOSED_KEY = 'gt_nav_closed';
  function getNavCollapsed() {
    try {
      const rawMap = JSON.parse(localStorage.getItem(NAV_SECTIONS_KEY) || '{}');
      return rawMap && typeof rawMap === 'object' ? rawMap : {};
    } catch (e) { return {}; }
  }
  function saveNavCollapsed(map) {
    try { localStorage.setItem(NAV_SECTIONS_KEY, JSON.stringify(map || {})); } catch (e) { /* stockage indisponible */ }
  }
  function setGroupCollapsed(groupEl, collapsed) {
    if (!groupEl) return;
    groupEl.classList.toggle('is-collapsed', !!collapsed);
    const btn = $('[data-nav-section]', groupEl);
    if (btn) btn.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
  }
  function setSubgroupCollapsed(subEl, collapsed) {
    if (!subEl) return;
    subEl.classList.toggle('is-collapsed', !!collapsed);
    const btn = $('[data-nav-subgroup]', subEl);
    if (btn) btn.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
  }
  GT.isSidebarClosed = function () {
    try {
      const saved = localStorage.getItem(NAV_CLOSED_KEY);
      if (saved === '1') return true;
      if (saved === '0') return false;
    } catch (e) { /* ignoré */ }
    return window.innerWidth <= 960;
  };
  GT.setSidebarClosed = function (closed, opts) {
    const off = !!closed;
    const app = $('#app');
    if (app) app.classList.toggle('nav-closed', off);
    const nav = $('#nav');
    if (nav) {
      nav.removeAttribute('aria-hidden');
      nav.setAttribute('data-mode', off ? 'icons' : 'full');
    }
    if (!(opts && opts.skipSave)) {
      try { localStorage.setItem(NAV_CLOSED_KEY, off ? '1' : '0'); } catch (e) { /* ignoré */ }
    }
    const label = t(off ? 'Ouvrir le menu' : 'Fermer le menu');
    $$('[data-nav-toggle]').forEach(btn => {
      btn.setAttribute('aria-expanded', off ? 'false' : 'true');
      btn.setAttribute('aria-pressed', off ? 'false' : 'true');
      btn.title = label;
      btn.setAttribute('aria-label', label);
    });
    if (!(opts && opts.skipReport) && GT.host) AC.scheduleReport();
  };
  GT.toggleSidebar = function (force) {
    const next = typeof force === 'boolean' ? !force : !GT.isSidebarClosed();
    GT.setSidebarClosed(next);
  };
  GT.toggleNavSection = function (groupName, forceOpen) {
    const groupEl = $(`#nav .nav-group[data-section="${CSS && CSS.escape ? CSS.escape(groupName) : groupName}"]`);
    if (!groupEl) return;
    const nextCollapsed = typeof forceOpen === 'boolean' ? !forceOpen : !groupEl.classList.contains('is-collapsed');
    setGroupCollapsed(groupEl, nextCollapsed);
    const map = getNavCollapsed();
    map[groupName] = nextCollapsed;
    saveNavCollapsed(map);
  };
  GT.toggleNavSubgroup = function (subKey, forceOpen) {
    const subEl = $(`#nav .nav-subgroup[data-subgroup="${CSS && CSS.escape ? CSS.escape(subKey) : subKey}"]`);
    if (!subEl) return;
    const nextCollapsed = typeof forceOpen === 'boolean' ? !forceOpen : !subEl.classList.contains('is-collapsed');
    setSubgroupCollapsed(subEl, nextCollapsed);
    const map = getNavCollapsed();
    map[subKey] = nextCollapsed;
    saveNavCollapsed(map);
  };
  GT.badge = 0;
  GT.host = false;
  GT.maximized = false;
  function currentNavTarget() {
    const r = GT.route || parseRoute();
    const cur = r.name || 'dashboard';
    const args = r.args || [];
    const spTypes = (GT.meta && GT.meta.animal_types) || [];
    const routeSetOf = (code) => {
      const spObj = spTypes.find(s => s && s.code === code);
      return new Set(((spObj && spObj.menu_items) || []).filter(it => it && it.kind !== 'legacy').map(it => it.route));
    };
    if (cur === 'species' && args[0]) {
      const code = args[0];
      const tabAlias = {
        dashboard: 'overview',
        food: 'nutrition',
        incomes_consumption: 'production',
      };
      const rawTab = args[1] || 'overview';
      const tab = tabAlias[rawTab] || rawTab;
      const sub = args[2] ? `/${args[2]}` : '';
      const fullRoute = `species/${code}/${tab}${sub}`;
      const routes = routeSetOf(code);
      if (routes.has(fullRoute)) return fullRoute;
      if (routes.has(`species/${code}/${tab}`)) return `species/${code}/${tab}`;
      if (tab === 'overview' && code === 'cows') {
        return routes.has('species/cows/overview') ? 'species/cows/overview' : 'herd';
      }
      if (tab === 'list' && code === 'cows' && routes.has('herd')) return 'herd';
      if (tab === 'nutrition' && code === 'cows' && routes.has('fodder')) return 'fodder';
      if (tab === 'rations') {
        if (code === 'cows') return routes.has('ration') ? 'ration' : (routes.has('fodder') ? 'fodder' : fullRoute);
        return routes.has(`species/${code}/nutrition`) ? `species/${code}/nutrition` : fullRoute;
      }
      if (tab === 'health' && code === 'cows' && routes.has('health')) return 'health';
      if (tab === 'production') {
        if (sub === '/milk' && code === 'cows' && routes.has('milk')) return 'milk';
        if (routes.has(`species/${code}/production`)) return `species/${code}/production`;
        return code === 'cows' ? (routes.has('milk') ? 'milk' : 'herd') : `species/${code}/tasks`;
      }
      if (tab === 'custom') {
        return routes.has(`species/${code}/overview`)
          ? `species/${code}/overview`
          : (code === 'cows' ? 'herd' : `species/${code}/overview`);
      }
      if (tab === 'habitats') {
        if (code === 'cows' && routes.has('pens')) return 'pens';
        if (routes.has(`species/${code}/groups`)) return `species/${code}/groups`;
        return routes.has(`species/${code}/list`)
          ? `species/${code}/list`
          : (code === 'cows' ? 'herd' : `species/${code}/overview`);
      }
      if (tab === 'resting_place' || tab === 'groups') {
        if (routes.has(`species/${code}/groups`)) return `species/${code}/groups`;
        return routes.has(`species/${code}/list`)
          ? `species/${code}/list`
          : (code === 'cows' ? (routes.has('pens') ? 'pens' : 'herd') : `species/${code}/overview`);
      }
      if (tab === 'genealogy') {
        if (code === 'cows' && routes.has('herd/genealogy')) return 'herd/genealogy';
        return routes.has(`species/${code}/list`)
          ? `species/${code}/list`
          : (code === 'cows' ? 'herd' : `species/${code}/overview`);
      }
      if (tab === 'growth') {
        if (code === 'cows' && routes.has('milk/growth')) return 'milk/growth';
        return routes.has(`species/${code}/production`)
          ? `species/${code}/production`
          : (code === 'cows' ? (routes.has('milk') ? 'milk' : 'herd') : `species/${code}/overview`);
      }
      if (tab === 'tasks' && code === 'cows' && routes.has('herd/tasks')) return 'herd/tasks';
      return fullRoute;
    }
    if (cur === 'crop' && args[0]) return `crop/${args[0]}`;
    if (cur === 'addon' && args[0]) return `addon/${args[0]}`;
    if (cur === 'milk') {
      const cowRoutes = routeSetOf('cows');
      if (args[0] === 'growth' && cowRoutes.has('milk/growth')) return 'milk/growth';
      return cowRoutes.has('milk') ? 'milk' : 'species/cows/production';
    }
    if (cur === 'herd') {
      const cowRoutes = routeSetOf('cows');
      if (args[0] === 'tasks') return cowRoutes.has('herd/tasks') ? 'herd/tasks' : 'herd';
      if (args[0] === 'genealogy') return cowRoutes.has('herd/genealogy') ? 'herd/genealogy' : 'herd';
      return 'herd';
    }
    if (cur === 'pens') {
      const cowRoutes = routeSetOf('cows');
      if (cowRoutes.has('pens')) return 'pens';
      if (cowRoutes.has('species/cows/groups')) return 'species/cows/groups';
      return 'herd';
    }
    if (cur === 'ration') {
      const cowRoutes = routeSetOf('cows');
      return cowRoutes.has('ration') ? 'ration' : (cowRoutes.has('fodder') ? 'fodder' : 'species/cows/nutrition');
    }
    if (cur === 'tasks' && args[0]) return ['cow', 'heifer', 'calf', 'herd'].includes(args[0]) ? 'herd/tasks' : 'tasks';
    if (cur === 'sheep_program') {
      return routeSetOf('sheep').has('sheep_program') ? 'sheep_program' : 'species/sheep/overview';
    }
    if (cur === 'genealogy') {
      return routeSetOf('cows').has('herd/genealogy') ? 'herd/genealogy' : 'herd';
    }
    if (cur === 'growth') {
      const cowRoutes = routeSetOf('cows');
      if (cowRoutes.has('milk/growth')) return 'milk/growth';
      return cowRoutes.has('milk') ? 'milk' : 'herd';
    }
    /* Routes historiques conservées (favoris / liens profonds). */
    const aliases = {
      animal: 'herd',
      repro: 'herd',
      effectif: 'herd',
      finance: 'financial-management',
      costs: 'financial-management',
      'financial-management': 'financial-management',
      financial_management: 'financial-management',
    };
    return aliases[cur] || cur;
  }
  function menuItemLabel(it, lang) {
    if (!it) return '';
    return lang === 'ar' ? (it.label_ar || it.label_fr) : (it.label_fr || it.label_ar);
  }
  /* Menu unifié : toutes les espèces utilisent exactement les entrées résolues
   * par le serveur (sections de base, types de production activés, sections
   * personnalisées et modules optionnels activés). */
  function speciesItems(sp, lang) {
    const menu = Array.isArray(sp.menu_items) ? sp.menu_items.filter(it => it && it.kind !== 'legacy') : [];
    if (menu.length) {
      return menu.map(it => {
        const label = menuItemLabel(it, lang) || t('Section');
        const iconKey = it.icon || 'paw';
        return [it.route, label, iconKey];
      });
    }
    const code = sp.code;
    const items = [
      [`species/${code}/overview`, t('Tableau de bord'), sp.icon || 'paw'],
      [`species/${code}/list`, t('Liste'), 'tag'],
      [`species/${code}/health`, t('Santé'), 'health'],
      [`species/${code}/nutrition`, t('Alimentation'), 'ration'],
    ];
    if (code !== 'cows') {
      items.push([`species/${code}/production`, t('Revenus et consommation'), 'finance']);
    }
    items.push([`species/${code}/settings`, t('Paramètres'), 'settings']);
    return items;
  }
  function buildNavTree() {
    const lang = I18N.lang === 'ar' ? 'ar' : 'fr';
    const spList = ((GT.meta && GT.meta.animal_types) || [{ code: 'cows', name_fr: 'Vaches', name_ar: 'الأبقار', icon: 'cow', habitat_type: 'pen', enabled: 1 }])
      .filter(s => s && Number(s.enabled) !== 0);
    const cropList = ((GT.meta && GT.meta.crop_types) || []).filter(c => c && Number(c.enabled) !== 0);
    const tree = [
      { key: 'Pilotage', label: t('Pilotage'), icon: 'dashboard', items: [['dashboard', t('Tableau de bord'), 'dashboard']] },
    ];
    const animalSubgroups = spList.map(sp => {
      const spName = lang === 'ar' ? (sp.name_ar || sp.name_fr) : sp.name_fr;
      return {
        key: `species:${sp.code}`,
        code: sp.code,
        label: spName,
        icon: sp.icon || 'paw',
        items: speciesItems(sp, lang),
      };
    });
    tree.push({
      key: 'Animaux',
      label: t('Animaux'),
      icon: 'paw',
      subgroups: animalSubgroups,
      items: animalSubgroups.length ? [] : [['settings/animals', t('Configurer les animaux'), 'settings']],
    });
    tree.push({
      key: 'Cultures',
      label: t('Liste des cultures'),
      icon: 'sprout',
      items: [
        ['forage', t('Cultures fourragères'), 'alfalfa'],
        ...cropList.map(c => [`crop/${c.code}`, lang === 'ar' ? (c.name_ar || c.name_fr) : c.name_fr, c.icon || 'sprout']),
      ],
    });
    tree.push({
      key: 'Gestion',
      label: t('Gestion de la ferme'),
      icon: 'management',
      items: [
        ['warehouse', t('Entrepôt & Stocks'), 'warehouse'],
        ['alerts', t('Alertes'), 'alerts'],
        ['tasks', t('Rapport des tâches'), 'tasks'],
        ['financial-management', t('Gestion financière'), 'finance'],
        ['personnel', t('Personnel'), 'personnel'],
        ['soil', t('Analyses du sol'), 'soil'],
        ['agricultural_plan', t('Plan agricole'), 'sprout'],
        ['reports', t('Rapports'), 'reports'],
        ['data', t('Toutes les données'), 'data'],
        ['audit', t('Journal'), 'audit'],
      ],
    });
    const extItems = [
      ['office', t('Bureau IA'), 'office'],
      ['addons', t('Addons & Matériel'), 'addon'],
    ];
    const dynAddons = (GT.addons && GT.addons.list) ? GT.addons.list() : [];
    dynAddons.forEach(a => {
      if (a && a.enabled && a.status !== 'error' && Array.isArray(a.slots) && a.slots.indexOf('nav') >= 0) {
        const label = lang === 'ar' ? (a.name_ar || a.name || a.id) : (a.name || a.name_ar || a.id);
        extItems.push([`addon/${a.id}`, label, a.icon || 'addon']);
      }
    });
    tree.push({ key: 'Extensions', label: t('Extensions & IA'), icon: 'addon', items: extItems });
    const sysItems = [['settings', t('Paramètres'), 'settings'], ['tools', t('Autres outils'), 'tools'], ['about', t('À propos'), 'about']];
    if (GT.meta && GT.meta.dev_unlocked) sysItems.push(['developer', t('Studio Développeur'), 'developer']);
    tree.push({ key: 'Système', label: t('Système'), icon: 'settings', items: sysItems });
    return tree;
  }
  GT.refreshMeta = async function () {
    GT.meta = await Bridge.call('meta');
    GT.buildTitlebar();
    GT.buildNav();
  };
  GT.buildNav = function () {
    const nav = $('#nav');
    const activePage = currentNavTarget();
    const navTree = buildNavTree();
    const startCollapsed = !!GT.navStartCollapsed;
    let collapsed = getNavCollapsed();
    let collapsedDirty = false;
    if (startCollapsed) {
      // Au démarrage de l'application, toutes les sections du menu latéral
      // commencent fermées, quel que soit l'état persisté.
      collapsed = {};
      navTree.forEach(grp => {
        collapsed[grp.key] = true;
        (grp.subgroups || []).forEach(sub => { collapsed[sub.key] = true; });
      });
      collapsedDirty = true; // on persiste l'état fermé pour les reconstructions de session
    }
    const renderItem = ([id, label, icon]) => html`<button class="nav-item" data-nav="${id}" ${id === 'alerts' ? raw('id="nav-alerts"') : ''} title="${label}" aria-label="${label}">${GT.icon(icon)}<span class="nav-label">${label}</span>${id === 'alerts' && GT.badge ? html`<span class="nav-badge">${GT.badge}</span>` : ''}</button>`;
    nav.innerHTML = html`${navTree.map(grp => {
      const subgroups = Array.isArray(grp.subgroups) ? grp.subgroups : [];
      const hasActiveItem = grp.items.some(([id]) => id === activePage);
      const hasActiveSub = subgroups.some(sub => (sub.items || []).some(([id]) => id === activePage));
      const hasActive = hasActiveItem || hasActiveSub;
      const isCollapsed = !!collapsed[grp.key] && (startCollapsed || !hasActive);
      if (!startCollapsed && hasActive && collapsed[grp.key]) {
        collapsed[grp.key] = false;
        collapsedDirty = true;
      }
      return html`<div class="nav-group ${isCollapsed ? 'is-collapsed' : ''}" data-section="${grp.key}">
        <button type="button" class="nav-title" data-nav-section="${grp.key}" aria-expanded="${!isCollapsed}" aria-label="${grp.label}" title="${grp.label}">
          <span class="nav-title-head">${grp.icon ? html`<span class="nav-title-ic">${GT.icon(grp.icon)}</span>` : ''}<span class="nav-title-txt">${grp.label}</span></span>
          <span class="nav-title-chev">${GT.icon('chevron')}</span>
        </button>
        <div class="nav-items">
          ${subgroups.map(sub => {
            const subItems = sub.items || [];
            const subHasActive = subItems.some(([id]) => id === activePage);
            const subCollapsed = !!collapsed[sub.key] && (startCollapsed || !subHasActive);
            if (!startCollapsed && subHasActive && collapsed[sub.key]) {
              collapsed[sub.key] = false;
              collapsedDirty = true;
            }
            return html`<div class="nav-subgroup ${subCollapsed ? 'is-collapsed' : ''}" data-subgroup="${sub.key}">
              <button type="button" class="nav-subhead" data-nav-subgroup="${sub.key}" aria-expanded="${!subCollapsed}" aria-label="${sub.label}" title="${sub.label}">
                <span class="nav-subhead-main">${sub.icon ? html`<span class="nav-subhead-ic">${GT.icon(sub.icon)}</span>` : ''}<span class="nav-subhead-txt">${sub.label}</span></span>
                <span class="nav-subhead-chev">${GT.icon('chevron')}</span>
              </button>
              <div class="nav-subitems">
                ${subItems.map(renderItem)}
              </div>
            </div>`;
          })}
          ${grp.items.map(renderItem)}
        </div>
      </div>`;
    })}`.s;
    if (collapsedDirty) saveNavCollapsed(collapsed);
    GT.setSidebarClosed(GT.isSidebarClosed(), { skipReport: true, skipSave: true });
    GT.updateNav({ skipAutoExpand: true });
    GT.updateThemeButtons();
  };

  /* ------------------------------------------------------- barre de titre HTML */
  GT.buildTitlebar = function () {
    const bar = $('#titlebar');
    if (!bar) return;
    bar.setAttribute('dir', I18N.lang === 'ar' ? 'rtl' : 'ltr');
    const navClosed = GT.isSidebarClosed();
    const navLabel = t(navClosed ? 'Ouvrir le menu' : 'Fermer le menu');
    const brandName = (GT.meta && GT.meta.farm && GT.meta.farm.name) || (GT.meta && GT.meta.app_name) || t('Animals farm');
    bar.innerHTML = html`<div class="tb-left">
        <button class="tb-act tb-menu" data-nav-toggle data-hit title="${navLabel}" aria-label="${navLabel}" aria-controls="nav" aria-expanded="${!navClosed}" aria-pressed="${!navClosed}">${GT.icon('menu')}</button>
        <button class="tb-brand" data-go="#/dashboard" data-hit title="${t('Tableau de bord')}"><img src="assets/images/icon.png" alt=""><span class="tb-name">${brandName}</span></button>
        <span class="tb-sep" aria-hidden="true"></span>
        <button class="tb-act" data-act="undo" data-hit title="${t('Annuler la dernière modification')}" aria-label="${t('Annuler la dernière modification')}">${GT.icon('undo')}</button>
        <button class="tb-act" data-act="backup" data-hit title="${t('Sauvegarder maintenant')}" aria-label="${t('Sauvegarder maintenant')}">${GT.icon('save')}</button>
        <button class="tb-act" data-go="#/settings" data-hit title="${t('Paramètres')}" aria-label="${t('Paramètres')}">${GT.icon('settings')}</button>
      </div>
      <div class="tb-right">
        <button class="tb-act tb-lang" data-lang-toggle title="${I18N.lang === 'ar' ? t('Passer en français') : t('Passer en arabe')}" aria-label="${I18N.lang === 'ar' ? t('Passer en français') : t('Passer en arabe')}">${I18N.lang === 'ar' ? 'ع' : 'FR'}</button>
        <button class="tb-act" data-theme-toggle title="${GT.theme() === 'dark' ? t('Thème clair') : t('Thème sombre')}" aria-label="${GT.theme() === 'dark' ? t('Thème clair') : t('Thème sombre')}" aria-pressed="${GT.theme() === 'dark'}">${GT.icon(GT.theme() === 'dark' ? 'sun' : 'moon')}</button>
        <div class="tb-search" role="search" data-hit>${GT.icon('search')}
          <input id="gsearch" type="search" dir="auto" placeholder="${t('Chercher un numéro')}" aria-label="${t('Chercher un animal par numéro')}" autocomplete="off">
          <div class="results" data-hit hidden></div>
        </div>
        <button class="tb-act" data-scan-qr data-hit title="${t('Scanner une boucle QR')}" aria-label="${t('Scanner une boucle QR')}">${GT.icon('qrcode')}</button>
        <button class="tb-act tb-assistant" id="tb-assistant" data-assistant-toggle data-hit title="${t('Assistant de ferme')}" aria-label="${t('Assistant de ferme')}" ${GT.meta && GT.meta.assistant_enabled === false ? raw('hidden') : ''}>${GT.icon('assistant')}</button>
        <button class="tb-act tb-bell" id="tb-alerts" data-go="#/alerts" data-hit title="${t('Alertes')}" aria-label="${t('Alertes')}">${GT.icon('alerts')}<span class="tb-badge" ${GT.badge ? raw('') : raw('hidden')}>${GT.badge || ''}</span></button>
        <button class="tb-avatar" data-go="#/about" data-hit title="${t('À propos')}" aria-label="${t('À propos')}"><img src="assets/images/icon.png" alt=""></button>
        ${GT.host ? html`<div class="tb-win">
          <button class="win-btn" data-win="min" data-hit title="${t('Réduire')}" aria-label="${t('Réduire')}">${GT.icon('winmin')}</button>
          <button class="win-btn" data-win="max" data-hit title="${t('Agrandir')}" aria-label="${t('Agrandir')}">${GT.icon('winmax')}</button>
          <button class="win-btn close" data-win="close" data-hit title="${t('Fermer')}" aria-label="${t('Fermer')}">${GT.icon('winclose')}</button>
        </div>` : ''}
      </div>`.s;
    AC.bindSearch();
    AC.observeTitlebar();
    GT.applyWindowState(GT.maximized);
  };

  GT.applyWindowState = function (maximized) {
    GT.maximized = !!maximized;
    const button = $('[data-win="max"]');
    if (!button) return;
    button.innerHTML = GT.icon(GT.maximized ? 'winrestore' : 'winmax').s;
    const label = t(GT.maximized ? 'Restaurer' : 'Agrandir');
    button.title = label;
    button.setAttribute('aria-label', label);
  };

  /* Le comportement natif Windows a besoin des zones interactives de la barre. */
  GT.reportTitlebar = function () {
    if (!GT.host) return Promise.resolve();
    const bar = $('#titlebar');
    if (!bar) return Promise.resolve();
    const height = bar.getBoundingClientRect().height;
    const rects = $$('[data-hit]', bar).map(el => {
      const r = el.getBoundingClientRect();
      return [r.left, r.top, r.width, r.height].map(v => Math.round(v * 100) / 100);
    });
    return Bridge.host('titlebar_regions', JSON.stringify({ height: height, rects: rects })).catch(() => {});
  };

  Object.assign(AC, { speciesItems, menuItemLabel, NAV_SECTIONS_KEY, NAV_CLOSED_KEY, getNavCollapsed, saveNavCollapsed, setGroupCollapsed, setSubgroupCollapsed, currentNavTarget, buildNavTree });
})();
