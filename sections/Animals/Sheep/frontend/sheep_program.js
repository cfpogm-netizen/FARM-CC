/* Sections/Animals/Sheep — sheep program KPI helpers (3 agnelages en 2 ans). */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Sheep = (Animals.Sheep = Animals.Sheep || {});

  Sheep.formatMetric = function formatMetric(v, k) {
    const digits = k == null ? 1 : k;
    return (v == null || (typeof v === 'number' && isNaN(v))) ? '—' : (+v).toFixed(digits);
  };

  Sheep.kpiStatus = function kpiStatus(v, ref, lowerIsBetter) {
    if (v == null) return { cls: '', txt: '—' };
    if (ref == null) return { cls: '', txt: Sheep.formatMetric(v, v < 10 ? 1 : 0) };
    const good = lowerIsBetter ? v <= ref : v >= ref;
    const near = lowerIsBetter ? v <= ref * 1.1 : v >= ref * 0.95;
    return { cls: good ? 'ok' : near ? 'warn' : 'bad', txt: Sheep.formatMetric(v, v < 10 ? 1 : 0) };
  };
})();
