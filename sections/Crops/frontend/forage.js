/* Sections/Crops — forage plots & dry-matter autonomy view helpers. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Crops = (globalThis.FarmSections.Crops = globalThis.FarmSections.Crops || {});

  Crops.forageSummaryTotals = function forageSummaryTotals(plots) {
    const arr = Array.isArray(plots) ? plots : [];
    return {
      count: arr.length,
      totalArea: arr.reduce((a, p) => a + Number(p.area_ha || 0), 0),
      totalFreshT: arr.reduce((a, p) => a + Number(p.net_fresh_kg || 0), 0) / 1000,
      totalDmT: arr.reduce((a, p) => a + Number(p.net_dm_kg || 0), 0) / 1000,
      exportedCount: arr.filter(p => p.exported).length,
    };
  };
})();
