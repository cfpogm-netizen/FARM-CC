/* Icônes SVG + GT.icon — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, GT, raw } = AC;

  const ICONS = {
    dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
    herd: '<path d="M4 9c-1.5-.5-2-2.5-1-4M20 9c1.5-.5 2-2.5 1-4"/><path d="M5 8c1-2 3-3 7-3s6 1 7 3l-1 6c-.3 3-2 5-6 5s-5.700-2-6-5z"/><circle cx="9.500" cy="12" r=".6" fill="currentColor"/><circle cx="14.500" cy="12" r=".6" fill="currentColor"/><path d="M9.500 16.500h5"/>',
    repro: '<path d="M12 20s-7-4.300-7-10a4 4 0 0 1 7-2.500A4 4 0 0 1 19 10c0 5.700-7 10-7 10z"/>',
    milk: '<path d="M9 3h6v3l2 3v11a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V9l2-3z"/><path d="M7 12h10"/>',
    health: '<path d="M10 3h4v7h7v4h-7v7h-4v-7H3v-4h7z"/>',
    alerts: '<path d="M6 17V11a6 6 0 0 1 12 0v6l2 2H4z"/><path d="M10 21a2 2 0 0 0 4 0"/>',
    costs: '<circle cx="12" cy="12" r="9"/><path d="M14.500 9a3 3 0 0 0-2.500-1.200c-1.700 0-2.800 1-2.800 2.200 0 3 5.600 1.500 5.600 4.400 0 1.300-1.200 2.300-3 2.300a3.400 3.400 0 0 1-3-1.500M12 6v2M12 16v2"/>',
    tools: '<path d="M14.500 6.500a4 4 0 0 0 5 5L21 13l-8 8-5-5 8-8z" /><path d="M3 21l4-4"/>',
    plus: '<path d="M12 5v14M5 12h14"/>', warn: '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18v.01"/>',
    undo: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>', save: '<path d="M5 3h12l3 3v15H5z"/><path d="M8 3v6h8V3M8 21v-7h8v7"/>',
    tasks: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 12l3 3 5-6"/>',
    pens: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    genealogy: '<path d="M12 3v6M6 21v-5a3 3 0 0 1 3-3h6a3 3 0 0 1 3 3v5"/><circle cx="12" cy="3" r="0"/><circle cx="6" cy="18" r="2"/><circle cx="12" cy="9" r="2"/><circle cx="18" cy="18" r="2"/>',
    ration: '<path d="M5 21c0-8 2-14 7-18 5 4 7 10 7 18z"/><path d="M12 21V9"/>',
    effectif: '<circle cx="9" cy="8" r="3"/><path d="M3 20a6 6 0 0 1 12 0"/><circle cx="17" cy="9" r="2.5"/><path d="M15 20a5 5 0 0 1 6-4.5"/>',
    finance: '<circle cx="12" cy="12" r="9"/><path d="M8 12h8M12 8v8"/>',
    growth: '<path d="M3 20h18"/><path d="M5 16l4-5 4 3 6-8"/><path d="M15 6h4v4"/>',
    audit: '<path d="M8 6h13M8 12h13M8 18h13"/><path d="M3 6h.01M3 12h.01M3 18h.01"/>',
    data: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    reports: '<path d="M6 3h9l5 5v13H6z"/><path d="M15 3v5h5"/><path d="M9 13h7M9 17h7"/>',
    about: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 8h.01"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    winmin: '<path d="M6 12h12"/>', winmax: '<rect x="6" y="6" width="12" height="12"/>',
    winrestore: '<path d="M9 9V6h9v9h-3"/><rect x="6" y="9" width="9" height="9"/>',
    winclose: '<path d="M6 6l12 12M18 6L6 18"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5z"/>',
    qrcode: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM18 14h3v3M14 18h3v3M19 19h2v2"/>',
    pdf: '<path d="M6 2h9l5 5v15H6z"/><path d="M14 2v6h6"/><path d="M12 11v6M9.5 14.5L12 17l2.5-2.5"/>',
    print: '<path d="M6 9V3h12v6"/><rect x="4" y="9" width="16" height="8" rx="1.5"/><path d="M8 14h8v7H8z"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    chevron: '<path d="M6 9l6 6 6-6"/>',
    assistant: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8A2.5 2.5 0 0 1 17.5 16H10l-4.5 4v-4H6.5A2.5 2.5 0 0 1 4 13.5z"/><circle cx="9" cy="9.5" r="1" fill="currentColor"/><circle cx="12" cy="9.5" r="1" fill="currentColor"/><circle cx="15" cy="9.5" r="1" fill="currentColor"/>',
    history: '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1L3 9"/><path d="M3 3v6h6"/><path d="M12 7.5V12l3 2"/>',
    refresh: '<path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/>',
    pin: '<path d="M9 4h6l-1 5 3 3v2h-5v6l-1 1-1-1v-6H5v-2l3-3z"/>',
    edit: '<path d="M4 20h4l10-10-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
    trash: '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    expand: '<path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/>',
    compress: '<path d="M4 14h6v6M20 10h-6V4M14 10l7-7M10 14l-7 7"/>',
    developer: '<path d="M8 7l-5 5 5 5M16 7l5 5-5 5M14 4l-4 16"/>',
    cow: '<path d="M4 9c-1.5-.5-2-2.5-1-4M20 9c1.5-.5 2-2.5 1-4"/><path d="M5 8c1-2 3-3 7-3s6 1 7 3l-1 6c-.3 3-2 5-6 5s-5.7-2-6-5z"/><circle cx="9.5" cy="12" r=".6" fill="currentColor"/><circle cx="14.5" cy="12" r=".6" fill="currentColor"/><path d="M9.5 16.5h5"/>',
    chicken: '<path d="M12 4c1.5-1 3.5-1 4.5.5"/><path d="M7 13a5 5 0 0 1 10 0v2a5 5 0 0 1-10 0z"/><path d="M17 11l3 1-3 1.5"/><path d="M10 19v2M14 19v2"/>',
    sheep: '<path d="M7 10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 11a3.5 3.5 0 0 1-1 6.8H7A3.5 3.5 0 0 1 7 10z"/><circle cx="9" cy="13" r=".6" fill="currentColor"/><path d="M9 18v3M15 18v3"/>',
    camel: '<path d="M4 17V9a2 2 0 0 1 4 0v1c1-2 3-2 4 0s3 2 4-1l2-3 2 1-1 4v6"/><path d="M6 17v4M10 17v4M15 17v4"/>',
    turkey: '<path d="M4 12a8 8 0 0 1 16 0"/><path d="M7 12c0 3 2.2 6 5 6s5-3 5-6"/><path d="M12 6v2M9 7l1 2M15 7l-1 2M10 18v3M14 18v3"/>',
    pigeon: '<path d="M4 16c2-5 6-8 11-8 2.5 0 4.5 1.5 5 3.5l-2 1.5c0 3-2.5 5-6.5 5H4z"/><path d="M10 18v3M14 18l1 3"/>',
    fish: '<path d="M2 12s4-5 10-5 8 5 8 5-2 5-8 5-10-5-10-5z"/><path d="M20 12l2-3v6l-2-3z"/><circle cx="7.5" cy="11.5" r=".7" fill="currentColor"/>',
    goat: '<path d="M6 6L4 3M18 6l2-3"/><path d="M6 9c0-2 2.5-3.5 6-3.5S18 7 18 9l-1 6c-.5 2.5-2.2 4-5 4s-4.5-1.5-5-4z"/><path d="M11 19l1 2 1-2"/>',
    rabbit: '<path d="M9 9V4a1.5 1.5 0 0 1 3 0v5"/><path d="M12 9V4a1.5 1.5 0 0 1 3 0v5"/><circle cx="12" cy="14" r="5"/><circle cx="10.5" cy="13.5" r=".6" fill="currentColor"/><circle cx="13.5" cy="13.5" r=".6" fill="currentColor"/>',
    horse: '<path d="M5 19l2-7 3-6 4-2 2 3-1 3 4 2v7"/><path d="M7 12l-3 2v5"/>',
    bee: '<ellipse cx="12" cy="13" rx="5" ry="6"/><path d="M7 11h10M7 14h10M9 6l-2-2M15 6l2-2"/><path d="M8 9c-3-1-4-4-1-5s4 3 4 3M16 9c3-1 4-4 1-5s-4 3-4 3"/>',
    duck: '<path d="M4 15c2 3 6 4 11 4 3 0 5-2 5-4.5 0-2-2-3.5-4-3.5l2-3-2-1-3 3c-2-1-4-1-6 0z"/>',
    paw: '<circle cx="7" cy="9" r="1.5"/><circle cx="12" cy="7" r="1.5"/><circle cx="17" cy="9" r="1.5"/><path d="M8 16c0-2.5 2-4 4-4s4 1.5 4 4a2 2 0 0 1-2 2h-4a2 2 0 0 1-2-2z"/>',
    alfalfa: '<path d="M12 21V9"/><path d="M12 9c-3 0-5-2-5-4.5S9 2 12 4.5C15 2 17 2 17 4.5S15 9 12 9z"/><path d="M12 15c-3 0-5-1.5-5-3.5M12 15c3 0 5-1.5 5-3.5"/>',
    barley: '<path d="M12 21V5"/><path d="M12 6l-4 3M12 6l4 3M12 10l-4 3M12 10l4 3M12 14l-4 3M12 14l4 3"/>',
    corn: '<path d="M12 4c2.5 0 4 3 4 7s-1.5 7-4 7-4-3-4-7 1.5-7 4-7z"/><path d="M6 12c0 4 2.5 8 6 9 3.5-1 6-5 6-9"/>',
    oats: '<path d="M12 21V5"/><circle cx="9" cy="9" r="1.5"/><circle cx="15" cy="9" r="1.5"/><circle cx="9" cy="14" r="1.5"/><circle cx="15" cy="14" r="1.5"/>',
    sorghum: '<path d="M12 21v-9"/><ellipse cx="12" cy="8" rx="4" ry="5"/><path d="M8 14c-2 1-3 3-3 5M16 14c2 1 3 3 3 5"/>',
    clover: '<circle cx="9.5" cy="9.5" r="3"/><circle cx="14.5" cy="9.5" r="3"/><circle cx="12" cy="13.5" r="3"/><path d="M12 16.5V21"/>',
    wheat: '<path d="M12 21V4"/><path d="M9 7l3 3 3-3M9 12l3 3 3-3M9 17l3 3 3-3"/>',
    sprout: '<path d="M12 21v-9"/><path d="M12 12c0-4 3-7 7-7 0 4-3 7-7 7z"/><path d="M12 15c0-3.5-2.5-6-6-6 0 3.5 2.5 6 6 6z"/>',
    pond: '<path d="M3 10c2-1.5 4-1.5 6 0s4 1.5 6 0 4-1.5 6 0"/><path d="M3 15c2-1.5 4-1.5 6 0s4 1.5 6 0 4-1.5 6 0"/><path d="M3 20c2-1.5 4-1.5 6 0s4 1.5 6 0 4-1.5 6 0"/>',
    coop: '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-5h4v5"/>',
    loft: '<path d="M4 10l8-6 8 6"/><path d="M6 10v10h12V10"/><circle cx="12" cy="14" r="2"/>',
    corral: '<path d="M3 8h18M3 14h18M6 5v14M12 5v14M18 5v14"/>',
    warehouse: '<path d="M3 9l9-5 9 5v11H3z"/><path d="M7 20v-7h10v7"/><path d="M10 16h4"/>',
    personnel: '<circle cx="9" cy="8" r="3"/><path d="M3 20a6 6 0 0 1 12 0"/><circle cx="17" cy="9" r="2.5"/><path d="M15.5 20a5 5 0 0 1 5.5-4.5"/>',
    management: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M3 13h18"/>',
    drop: '<path d="M12 3s6 6.5 6 11a6 6 0 1 1-12 0c0-4.5 6-11 6-11z"/>',
    upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M17 8l-5-5-5 5"/><path d="M12 3v12"/>',
    download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M7 10l5 5 5-5"/><path d="M12 15V3"/>',
    /* Production & management icons (menus personnalisables) */
    eggs: '<path d="M12 3c3 0 6 5.5 6 10a6 6 0 0 1-12 0c0-4.5 3-10 6-10z"/><path d="M9.500 13a2.500 2.500 0 0 0 2.500 2.500"/>',
    honey: '<path d="M6 9h12l-1 10a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2z"/><path d="M5 9l2-4h10l2 4"/><path d="M9.500 5l1 4M14.500 5l-1 4"/>',
    meat: '<path d="M14.500 4.500a4 4 0 0 1 5 5c-.500 1.500-2 2-3 2.500l-6 6c-.800.800-2.500 1-4 .500s-2.600-2.500-2-4 1.700-2.500 2.500-3.300l6-6c.500-1 1-2 2.500-2.500z"/><circle cx="7.500" cy="16.500" r="1.100"/>',
    fur: '<path d="M5 9a3 3 0 0 1 3-3 3 3 0 0 1 5-1 3 3 0 0 1 4 2 3 3 0 0 1 1 6 3 3 0 0 1-2 4H8a3 3 0 0 1-3-3z"/><path d="M9 17v4M15 17v4"/>',
    hides_leather: '<path d="M6 4c3 2 9 2 12 0 2 4 2 10-1 15-4-2-9-2-11 0-2-5-2-11 0-15z"/><path d="M9 9c2 1 4 1 6 0"/>',
    live_production: '<path d="M4 12a8 8 0 0 1 16 0v5"/><path d="M8 17v3M16 17v3"/><circle cx="9" cy="11" r=".700" fill="currentColor"/><circle cx="15" cy="11" r=".700" fill="currentColor"/>',
    organic_waste: '<path d="M5 19c0-7 4-12 11-14 0 8-4 13-11 14z"/><path d="M5 19c3-5 7-8 11-10"/>',
    hive: '<rect x="5" y="4" width="14" height="4" rx="1"/><rect x="4" y="9" width="16" height="5" rx="1"/><rect x="6" y="15" width="12" height="5" rx="1"/><path d="M12 2v2M9 20l-2 2M15 20l2 2"/>',
    clipboard: '<rect x="5" y="4" width="14" height="17" rx="2"/><rect x="9" y="2" width="6" height="4" rx="1"/><path d="M8 11h8M8 15h6"/>',
    tag: '<path d="M3 12l9-9h7v7l-9 9z"/><circle cx="16.500" cy="7.500" r="1.200"/>',
    scale: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M8 4v4h8V4"/><path d="M9 17a3 3 0 0 1 6 0"/><path d="M12 14v3"/>',
    water_drop: '<path d="M12 3s6 6.500 6 11a6 6 0 1 1-12 0c0-4.500 6-11 6-11z"/><path d="M9 14c1 1 5 1 6 0"/>',
    calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M8 3v4M16 3v4M3 10h18M8 14h2M14 14h2M8 18h2M14 18h2"/>',
    star: '<path d="M12 3l2.700 5.500 6 .900-4.400 4.300 1 6-5.300-2.800-5.300 2.800 1-6L3.300 9.400l6-.900z"/>',
    office: '<path d="M5 3h10l4 4v14H5z"/><path d="M15 3v4h4"/><path d="M8 11h8M8 15h8M8 19h5"/>',
    soil: '<path d="M9 3h6"/><path d="M10 3v5l-4.5 7.8A2 2 0 0 0 7.2 19h9.6a2 2 0 0 0 1.7-3.2L14 8V3"/><path d="M6.8 15h10.4"/><circle cx="10" cy="17" r=".6" fill="currentColor"/><circle cx="14" cy="16.5" r=".6" fill="currentColor"/>',
    addon: '<path d="M12 3l3 2v2h4v4h-2a2 2 0 1 0 0 4h2v4h-4v-2a2 2 0 1 0-4 0v2H7v-4h2a2 2 0 1 0 0-4H7V7h4V5z"/>',
    other: '<circle cx="12" cy="12" r="9"/><path d="M7.5 12h.01M12 12h.01M16.5 12h.01"/>',
  };
  /* Attributs par défaut portés par le <svg> lui-même : un SVG inséré sans
   * feuille de style (page en cours de chargement, aperçu, impression, export)
   * ne se transforme plus en « blob » noir — il garde un trait de 1,8 px dans
   * la couleur du texte. Les règles CSS ciblant `svg` restent prioritaires. */
  const SVG_DEFAULTS = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"';
  GT.icon = n => raw(`<svg class="gt-ic" viewBox="0 0 24 24" aria-hidden="true" ${SVG_DEFAULTS}>${ICONS[n] || ''}</svg>`);
  GT.ICON_KEYS = Object.keys(ICONS);


  Object.assign(AC, { ICONS });
})();
