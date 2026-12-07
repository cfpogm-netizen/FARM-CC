/* Split farm_modules.js into modules/*.js (behavior-preserving), mirroring the pages.js split. */
const fs = require('fs');
const STATIC = 'D:\\Progs\\gestion_troupeau\\server\\webui\\static';
const raw = fs.readFileSync(`${STATIC}\\farm_modules.js`, 'utf8');
const out = raw.split(/\r?\n/);

const blocks = [];
let cur = null;
for (let i = 0; i < out.length; i++) {
  const m = /^  P\.(\w+) = \{$/.exec(out[i]);
  if (m) { cur = { name: m[1], start: i }; continue; }
  if (cur && out[i] === '  };') { cur.end = i; blocks.push(cur); cur = null; }
}
if (cur) throw new Error('unterminated P block');
const inBlock = new Array(out.length).fill(false);
for (const b of blocks) for (let i = b.start; i <= b.end; i++) inBlock[i] = true;

/* module-scope region = everything before the first P block (lines 1..firstStart-1) */
const firstStart = Math.min(...blocks.map(b => b.start));
const sharedLines = out.slice(0, firstStart);

const SHARED_NAMES = [
  'GT', 'html', 'esc', 'raw', 't', 'fmt', 'icon', '$', '$$', 'P', 'call',
  'SHAPE_LABELS', 'HABITAT_LABELS', 'GROWTH_STAGES', 'STAGE_LABEL', 'WAREHOUSE_CATEGORIES',
  'DEFAULT_PROD_CATALOG', 'CARE_LABELS', 'spName', 'isCheckedVal', 'SP_SETTINGS_TABS',
];

function usedNames(text) {
  const res = [];
  for (const n of SHARED_NAMES) {
    const re = n === '$$' ? /(?<![\w$])\$\$(?![\w$])/
      : n === '$' ? /(?<![\w$])\$(?![\w$])/
      : new RegExp('(?<![\\w$])' + n + '(?![\\w$])');
    if (re.test(text)) res.push(n);
  }
  return res;
}

/* _shared.js : original module head verbatim + FarmModuleCommon export */
const bodyLines = out.slice(2, firstStart); // 'use strict' + all module-scope helpers, up to P.species
const sharedFile = [
  '/* Helpers communs des modules multi-espèces — extrait de farm_modules.js (comportement inchangé).',
  ' * Exposé via globalThis.FarmModuleCommon ; GT.renderHabitatShape / GT.openIconPickerModal',
  " * restent publics ici, comme dans farm_modules.js d'origine.",
  ' */',
  '(function () {',
  ...bodyLines,
  `  globalThis.FarmModuleCommon = { ${SHARED_NAMES.join(', ')} };`,
  '})();',
].join('\n');
fs.writeFileSync(`${STATIC}\\modules\\_shared.js`, sharedFile + '\n', 'utf8');
console.log('_shared.js written, names:', SHARED_NAMES.length);

const GROUPS = [
  ['species.js', ['species'], 'Module espèces (#/species/<code>/<tab>)'],
  ['crop.js', ['crop'], 'Module cultures (#/crop)'],
  ['warehouse.js', ['warehouse'], 'Module entrepôt & stocks (#/warehouse)'],
  ['personnel.js', ['personnel'], 'Module personnel (#/personnel)'],
];
const blockBy = Object.fromEntries(blocks.map(b => [b.name, b]));
const lines = b => out.slice(b.start, b.end + 1).join('\n');
const order = ['_shared.js'];
for (const [fname, names, comment] of GROUPS) {
  const textAll = names.map(n => lines(blockBy[n])).join('\n');
  const used = usedNames(textAll);
  const parts = [
    `/* ${comment} — extrait de farm_modules.js (comportement inchangé). */`,
    '(function () {',
    "  'use strict';",
    '  const FMC = globalThis.FarmModuleCommon;',
    '  if (!FMC) return; // GT absent (app.js non chargé) : même garde que farm_modules.js',
    `  const { ${used.join(', ')} } = FMC;`,
    '',
    ...names.map(n => lines(blockBy[n])),
    '',
    '})();',
  ];
  fs.writeFileSync(`${STATIC}\\modules\\${fname}`, parts.join('\n') + '\n', 'utf8');
  order.push(fname);
  console.log(fname, '->', names.join(', '), `(${used.length} shared names)`);
}
fs.writeFileSync(`${STATIC}\\modules\\LOAD_ORDER.json`, JSON.stringify(order, null, 1), 'utf8');
console.log('OK:', order.join(', '));
