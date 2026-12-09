/* Sections/Crops — module helper for individual crop page rendering & actions. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Crops = (globalThis.FarmSections.Crops = globalThis.FarmSections.Crops || {});

  Crops.cropModuleMeta = Object.freeze({
    routePrefix: 'crop',
    defaultCode: 'alfalfa',
  });
})();
