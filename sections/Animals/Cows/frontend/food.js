/* Sections/Animals/Cows — food / nutrition & rations tab route metadata. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Cows = (Animals.Cows = Animals.Cows || {});

  Cows.food = {
    tab: 'nutrition',
    route: '#/fodder',
    rationsRoute: '#/ration',
    redirectIfStandalone(tab) {
      if (tab === 'nutrition') return '#/fodder';
      if (tab === 'rations') return '#/ration';
      return null;
    },
  };
})();
