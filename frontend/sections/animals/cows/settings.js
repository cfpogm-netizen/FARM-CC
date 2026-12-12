/* Sections/Animals/Cows — cattle-specific settings helpers (thresholds & phase rules). */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Cows = (Animals.Cows = Animals.Cows || {});

  Cows.settings = {
    tab: 'settings',
    route: '#/species/cows/settings',
    collectCowPayload(ctx) {
      const { root, P } = ctx;
      const cowValues = {}, cowSwitches = {};
      root.querySelectorAll('[data-set]').forEach(el => { cowValues[el.dataset.set] = el.value; });
      root.querySelectorAll('[data-sw]').forEach(el => { cowSwitches[el.dataset.sw] = el.checked; });
      const cowPhaseRules = P.species._collectCowPhaseRules ? P.species._collectCowPhaseRules(root) : null;
      return {
        cow_values: cowValues,
        cow_switches: cowSwitches,
        cow_phase_rules: cowPhaseRules,
      };
    },
  };
})();
