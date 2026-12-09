/* Sections/Animals/Cows — health tab route & options metadata. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Cows = (Animals.Cows = Animals.Cows || {});

  Cows.health = {
    tab: 'health',
    route: '#/health',
    redirectIfStandalone(tab) {
      return tab === 'health' ? '#/health' : null;
    },
  };
})();
