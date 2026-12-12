/* Sections/Animals/Cows — incomes_consumption (production & milk) tab module. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Cows = (Animals.Cows = Animals.Cows || {});

  Cows.incomes_consumption = {
    tab: 'production',
    route: '#/species/cows/production',
    milkRoute: '#/milk',
    redirectIfStandalone(tab, subKey) {
      if (tab === 'production' && subKey === 'milk') return '#/milk';
      return null;
    },
  };
})();
