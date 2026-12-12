/* Sections/Animals/Cows — herd list tab route & delegation metadata. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Cows = (Animals.Cows = Animals.Cows || {});

  Cows.list = {
    tab: 'list',
    route: '#/herd',
    legacyRoutes: ['#/herd', '#/repro', '#/effectif', '#/herd/genealogy', '#/herd/tasks', '#/pens'],
    redirectIfStandalone(tab) {
      if (tab === 'list') return '#/herd';
      if (tab === 'habitats') return '#/pens';
      if (tab === 'tasks') return '#/herd/tasks';
      return null;
    },
  };
})();
