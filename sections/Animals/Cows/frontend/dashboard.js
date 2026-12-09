/* Sections/Animals/Cows — dashboard tab hook (extends shared species overview). */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Cows = (Animals.Cows = Animals.Cows || {});

  Cows.dashboard = {
    tab: 'overview',
    route: '#/species/cows/overview',
    supportsRichCowDashboard: true,
    resolveQuickRoutes() {
      return {
        listRoute: '#/herd',
        healthRoute: '#/health',
        nutritionRoute: '#/fodder',
        habitatsRoute: '#/pens',
        tasksRoute: '#/herd/tasks',
        growthRoute: '#/milk/growth',
        milkRoute: '#/milk',
      };
    },
  };
})();
