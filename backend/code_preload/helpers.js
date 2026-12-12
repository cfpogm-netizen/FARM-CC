/* Preload Generic Backend JS Helpers (backend/code_preload/helpers.js).
 * Neutral, parameterized calculation & formatting helpers with zero hardcoded
 * species or plant names. Loaded into globalThis.PreloadBackend.
 */
(function () {
  'use strict';

  function safeNum(v, fallback) {
    if (v === '' || v == null) return fallback != null ? fallback : null;
    const n = Number(String(v).replace(',', '.'));
    return Number.isFinite(n) ? n : (fallback != null ? fallback : null);
  }

  function safePos(v, fallback) {
    const n = safeNum(v, fallback);
    if (n == null) return null;
    return n < 0 ? 0 : n;
  }

  function slugify(value, fallback) {
    const raw = String(value == null ? '' : value)
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9_]+/g, '_')
      .replace(/^_+|_+$/g, '');
    return (raw.slice(0, 36)) || (fallback || 'item');
  }

  /* Generic output calculation matching backend calculate_production_metrics */
  function computeProductionCalculation(values) {
    const v = values || {};
    const qty = parseFloat(v.quantity);
    if (Number.isNaN(qty) || qty <= 0) {
      return {
        valid: false,
        quantity: 0,
        method: String(v.calculation_method || 'manual'),
        effectiveQuantity: 0,
        computedValue: null,
        revenue: 0,
      };
    }
    const method = String(v.calculation_method || 'manual');
    const uw = (v.unit_weight !== '' && v.unit_weight != null) ? parseFloat(v.unit_weight) : null;
    const hc = (v.head_count !== '' && v.head_count != null) ? parseInt(v.head_count, 10) : null;
    const up = (v.unit_price !== '' && v.unit_price != null) ? parseFloat(v.unit_price) : 0;
    const expRev = (v.revenue_amount !== '' && v.revenue_amount != null) ? parseFloat(v.revenue_amount) : null;
    const disp = String(v.disposition || 'sold');
    const hasPinnedFlag = v.revenue_pinned !== undefined && v.revenue_pinned !== null && v.revenue_pinned !== '';
    const explicitPin = hasPinnedFlag
      ? (v.revenue_pinned === true || v.revenue_pinned === 1 || v.revenue_pinned === '1' || v.revenue_pinned === 'true')
      : null;

    let effective = qty;
    let computedVal = null;
    if (method === 'per_head' || method === 'per_animal') {
      const heads = (hc && hc > 0) ? hc : 1;
      effective = Math.round(qty * heads * 1000) / 1000;
      if (uw != null && !Number.isNaN(uw) && uw !== 0) computedVal = Math.round(effective * uw * 1000) / 1000;
      else if (hc && hc > 0) computedVal = effective;
    } else if (method === 'fixed') {
      effective = 1;
      computedVal = Math.round(((uw != null && !Number.isNaN(uw) && uw !== 0) ? uw : qty) * 1000) / 1000;
    } else if (uw != null && !Number.isNaN(uw) && uw !== 0) {
      computedVal = Math.round(qty * uw * 1000) / 1000;
    }

    let formulaRev = 0;
    if (disp === 'sold' && !Number.isNaN(up) && up > 0) {
      let billable = qty;
      if ((method === 'per_head' || method === 'per_animal') && (hc || (uw != null && uw !== 0))) {
        billable = computedVal != null ? computedVal : effective;
      } else if (method === 'fixed') {
        billable = computedVal != null ? computedVal : qty;
      } else if (uw != null && !Number.isNaN(uw) && uw !== 0) {
        billable = computedVal;
      }
      formulaRev = Math.round(billable * up * 100) / 100;
    }

    const hasExp = expRev != null && !Number.isNaN(expRev);
    let rev = formulaRev;
    let isPinned = false;
    if (explicitPin !== null) {
      isPinned = explicitPin;
      rev = (explicitPin && hasExp) ? Math.round(expRev * 100) / 100 : formulaRev;
    } else if (hasExp) {
      rev = Math.round(expRev * 100) / 100;
      isPinned = (disp !== 'sold' || Number.isNaN(up) || up <= 0 || Math.abs(rev - formulaRev) > 0.01);
    }

    return {
      valid: true,
      quantity: qty,
      method,
      effectiveQuantity: effective,
      computedValue: computedVal,
      formulaRevenue: formulaRev,
      revenue: rev,
      revenuePinned: isPinned,
    };
  }

  /* Generic yield/harvest preview calculation matching compute_yield_harvest */
  function computeHarvestYield(values, opts) {
    const d = values || {};
    const cfg = opts || {};
    const thr = cfg.moistureThresholdPct != null ? Number(cfg.moistureThresholdPct) : 15;
    const area = Math.max(0, safeNum(d.area_harvested_ha, 0) || 0);
    const rate = Math.max(0, safeNum(d.yield_rate, 0) || 0);
    const expectedKg = Math.round(area * rate * 100) / 100;
    const hasGross = d.gross_harvested_kg !== '' && d.gross_harvested_kg != null;
    const grossKg = hasGross ? Math.max(0, safeNum(d.gross_harvested_kg, expectedKg) || 0) : expectedKg;
    const moisturePct = Math.min(90, Math.max(0, safeNum(d.moisture_pct, 0) || 0));
    const lossPct = Math.min(95, Math.max(0, safeNum(d.loss_pct, 0) || 0));
    const prodCost = Math.max(0, safeNum(d.production_cost, 0) || 0);

    const moistureLoss = moisturePct > thr ? Math.round(grossKg * ((moisturePct - thr) / 100) * 100) / 100 : 0;
    const afterMoisture = Math.max(0, grossKg - moistureLoss);
    const spoilageLoss = Math.round(afterMoisture * (lossPct / 100) * 100) / 100;
    const netYieldKg = Math.round(Math.max(0, afterMoisture - spoilageLoss) * 100) / 100;
    const varianceKg = Math.round((netYieldKg - expectedKg) * 100) / 100;
    const costPerKg = (netYieldKg > 0 && prodCost > 0) ? Math.round((prodCost / netYieldKg) * 100) / 100 : 0;

    return {
      expectedYieldKg: expectedKg,
      grossHarvestedKg: grossKg,
      moistureAdjustmentKg: moistureLoss,
      spoilageLossKg: spoilageLoss,
      netYieldKg,
      varianceVsExpectedKg: varianceKg,
      costPerKg,
    };
  }

  /* Neutral unit/margin calculator reusable across calculators & addons */
  function computeMarginMetrics(opts) {
    const o = opts || {};
    const units = Math.max(0, safeNum(o.units, 0) || 0);
    const yieldPerUnit = Math.max(0, safeNum(o.yieldPerUnit, 0) || 0);
    const pricePerOutput = Math.max(0, safeNum(o.pricePerOutput, 0) || 0);
    const costPerUnit = Math.max(0, safeNum(o.costPerUnit, 0) || 0);
    const periodDays = Math.max(1, safeNum(o.periodDays, 30) || 30);

    const totalOutput = Math.round(units * yieldPerUnit * 10) / 10;
    const revenue = Math.round(totalOutput * pricePerOutput * 10) / 10;
    const cost = Math.round(units * costPerUnit * 10) / 10;
    const margin = Math.round((revenue - cost) * 10) / 10;
    const periodMargin = Math.round(margin * periodDays * 10) / 10;
    const costSharePct = revenue > 0 ? Math.round((cost / revenue) * 1000) / 10 : 0;

    return {
      units,
      yieldPerUnit,
      totalOutput,
      revenue,
      cost,
      margin,
      periodMargin,
      costSharePct,
    };
  }

  /* Neutral list display config normalizer (number vs table vs groups + optional organization flag) */
  function normalizeListConfig(rawCfg, fallbackCfg, opts) {
    const raw = (rawCfg && typeof rawCfg === 'object') ? rawCfg : {};
    const fb = (fallbackCfg && typeof fallbackCfg === 'object') ? fallbackCfg : {};
    const o = (opts && typeof opts === 'object') ? opts : {};
    const orgKey = String(o.orgKey || 'organization_enabled').trim() || 'organization_enabled';
    const cleanMode = function (m, defaultVal) {
      const s = String(m == null ? '' : m).trim().toLowerCase();
      if (s === 'number' || s === 'count') return 'number';
      if (s === 'table' || s === 'list') return 'table';
      if (s === 'groups' || s === 'group' || s === 'grouped' || s === 'flock') return 'groups';
      return defaultVal;
    };
    const fbMode = cleanMode(fb.display_mode || o.defaultMode || 'table', 'table');
    const displayMode = cleanMode(raw.display_mode != null ? raw.display_mode : fbMode, fbMode);
    const hasOrgRaw = Object.prototype.hasOwnProperty.call(raw, orgKey);
    const orgVal = hasOrgRaw
      ? !!raw[orgKey]
      : (Object.prototype.hasOwnProperty.call(raw, 'organization_enabled')
        ? !!raw.organization_enabled
        : (Object.prototype.hasOwnProperty.call(raw, 'poultry_organization')
          ? !!raw.poultry_organization
          : !!(fb[orgKey] != null ? fb[orgKey] : (fb.organization_enabled != null ? fb.organization_enabled : fb.poultry_organization))));
    const out = { display_mode: displayMode };
    out[orgKey] = orgVal;
    return out;
  }

  /* Neutral customizable groups configuration normalizer */
  function normalizeGroupsConfig(rawCfg, fallbackCfg) {
    const raw = (rawCfg && typeof rawCfg === 'object') ? rawCfg : {};
    const fb = (fallbackCfg && typeof fallbackCfg === 'object') ? fallbackCfg : {};
    const cleanMode = function (m, defaultVal) {
      const s = String(m == null ? '' : m).trim().toLowerCase();
      if (s === 'none' || s === 'off' || s === 'flat') return 'none';
      if (s === 'unconditional' || s === 'simple' || s === 'manual') return 'unconditional';
      if (s === 'conditional' || s === 'auto' || s === 'rules' || s === 'criteria') return 'conditional';
      return defaultVal;
    };
    const fbMode = cleanMode(fb.grouping_mode, 'none');
    const groupingMode = cleanMode(raw.grouping_mode != null ? raw.grouping_mode : fbMode, fbMode);
    const rawDims = Array.isArray(raw.enabled_dimensions)
      ? raw.enabled_dimensions
      : (Array.isArray(fb.enabled_dimensions) ? fb.enabled_dimensions : []);
    const enabledDimensions = [];
    rawDims.forEach(function (d) {
      const s = String(d || '').trim();
      if (s && enabledDimensions.indexOf(s) === -1) enabledDimensions.push(s);
    });
    const customDimensions = Array.isArray(raw.custom_dimensions)
      ? raw.custom_dimensions.map(function (c) { return Object.assign({}, c || {}); })
      : (Array.isArray(fb.custom_dimensions) ? fb.custom_dimensions.map(function (c) { return Object.assign({}, c || {}); }) : []);
    const dimensionOptions = Object.assign(
      {},
      (fb.dimension_options && typeof fb.dimension_options === 'object') ? fb.dimension_options : {},
      (raw.dimension_options && typeof raw.dimension_options === 'object') ? raw.dimension_options : {}
    );
    const scalePreset = String(raw.scale_preset != null ? raw.scale_preset : (fb.scale_preset || '')).trim();
    return {
      grouping_mode: groupingMode,
      enabled_dimensions: enabledDimensions,
      custom_dimensions: customDimensions,
      dimension_options: dimensionOptions,
      scale_preset: scalePreset,
    };
  }

  /* Neutral entity list filtering by status, exact match fields, custom criteria, and search query */
  function filterListRows(rows, filter, opts) {
    const list = Array.isArray(rows) ? rows : [];
    const f = (filter && typeof filter === 'object') ? filter : {};
    const o = (opts && typeof opts === 'object') ? opts : {};
    const defaultStatus = String(o.defaultStatus || 'active');
    const matchFields = Array.isArray(o.matchFields)
      ? o.matchFields
      : [
          ['sex', 'sex'],
          ['pen', 'pen_id'],
          ['group', 'group_name'],
          ['purpose', 'production_purpose'],
          ['stage', 'age_stage'],
          ['batch_cycle', 'batch_cycle'],
        ];
    const searchKeys = Array.isArray(o.searchKeys)
      ? o.searchKeys
      : ['tag_or_batch', 'name', 'breed', 'group_name', 'habitat_label', 'production_purpose', 'age_stage', 'batch_cycle', 'notes'];
    const q = String(f.q || '').trim().toLowerCase();
    const customFilter = (f.custom && typeof f.custom === 'object') ? f.custom : null;

    return list.filter(function (row) {
      const item = row || {};
      if (f.status && f.status !== 'all') {
        const normSt = function (v) {
          const s = String(v || defaultStatus).trim().toLowerCase();
          return s === 'dead' ? 'deceased' : s;
        };
        if (normSt(item.status) !== normSt(f.status)) return false;
      }
      for (let i = 0; i < matchFields.length; i += 1) {
        const pair = matchFields[i];
        const fKey = pair[0];
        const rKey = pair[1] || pair[0];
        const fVal = f[fKey];
        if (fVal != null && fVal !== '') {
          const rVal = (rKey === 'batch_cycle')
            ? String(item.batch_cycle || item.lot || '')
            : (item[rKey] == null ? '' : String(item[rKey]));
          if (rVal !== String(fVal)) return false;
        }
      }
      if (customFilter) {
        const attrs = (item.custom_attrs && typeof item.custom_attrs === 'object') ? item.custom_attrs : {};
        const cKeys = Object.keys(customFilter);
        for (let j = 0; j < cKeys.length; j += 1) {
          const ck = cKeys[j];
          const cv = customFilter[ck];
          if (cv != null && cv !== '') {
            const actual = attrs[ck] != null ? String(attrs[ck]) : (item[ck] != null ? String(item[ck]) : '');
            if (actual !== String(cv)) return false;
          }
        }
      }
      if (q) {
        const hay = searchKeys.map(function (k) { return item[k] || ''; }).join(' ').toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });
  }

  /* Client-side neutral group partition builder matching partition_entities_by_groups */
  function partitionListByGroups(rows, groupsConfig, opts) {
    const list = Array.isArray(rows) ? rows : [];
    const cfg = normalizeGroupsConfig(groupsConfig);
    const o = (opts && typeof opts === 'object') ? opts : {};
    const active = list.filter(function (r) { return String((r && r.status) || 'active') === 'active'; });
    const labelsByDim = (o.dimensionLabels && typeof o.dimensionLabels === 'object') ? o.dimensionLabels : {};
    const habMap = (o.habitatLabels && typeof o.habitatLabels === 'object') ? o.habitatLabels : {};
    const savedGroups = Array.isArray(o.groups) ? o.groups : [];
    const buckets = [];

    const condGroupNames = {};
    savedGroups.filter(function (g) { return g && !g.is_manual; }).forEach(function (g) {
      if (g.name) condGroupNames[g.name] = true;
    });

    if (cfg.grouping_mode === 'unconditional') {
      const seen = {};
      savedGroups.filter(function (g) { return g && g.is_manual; }).forEach(function (g) {
        seen[g.name] = true;
        buckets.push({
          id: 'manual:' + (g.id || g.name),
          name: g.name,
          kind: 'unconditional',
          dimension: 'group',
          value: g.name,
          headcount: Number(g.headcount || 0),
          batch_count: Number(g.members_count || 0),
          members: Array.isArray(g.members) ? g.members : [],
        });
      });
      const byName = {};
      active.forEach(function (r) {
        const gn = String((r && r.group_name) || '').trim();
        if (gn && !seen[gn] && !condGroupNames[gn]) {
          (byName[gn] = byName[gn] || []).push(r);
        }
      });
      Object.keys(byName).sort().forEach(function (gn) {
        const mems = byName[gn];
        buckets.push({
          id: 'group:' + gn,
          name: gn,
          kind: 'unconditional',
          dimension: 'group',
          value: gn,
          headcount: mems.reduce(function (s, m) { return s + Number(m.count || 0); }, 0),
          batch_count: mems.length,
          members: mems,
        });
      });
    } else if (cfg.grouping_mode === 'conditional') {
      savedGroups
        .filter(function (g) { return g && !g.is_manual; })
        .slice()
        .sort(function (a, b) {
          const pa = (a.priority != null && a.priority !== '') ? Number(a.priority) : 100;
          const pb = (b.priority != null && b.priority !== '') ? Number(b.priority) : 100;
          if (pa !== pb) return pa - pb;
          return Number(a.id || 0) - Number(b.id || 0);
        })
        .forEach(function (g) {
          buckets.push({
            id: 'rule:' + (g.id || g.name),
            name: g.name,
            kind: 'conditional',
            dimension: 'group',
            value: g.name,
            priority: (g.priority != null && g.priority !== '') ? Number(g.priority) : 100,
            headcount: Number(g.headcount || 0),
            batch_count: Number(g.members_count || 0),
            criteria: g.criteria || {},
            members: Array.isArray(g.members) ? g.members : [],
          });
        });
      const pushDimBuckets = function (dimKey, getter, labelFn) {
        if (cfg.enabled_dimensions.indexOf(dimKey) === -1) return;
        const map = {};
        active.forEach(function (r) {
          const val = String(getter(r) || '').trim();
          if (val) (map[val] = map[val] || []).push(r);
        });
        Object.keys(map).forEach(function (val) {
          const mems = map[val];
          buckets.push({
            id: dimKey + ':' + val,
            name: labelFn(val),
            kind: 'dimension',
            dimension: dimKey,
            value: val,
            headcount: mems.reduce(function (s, m) { return s + Number(m.count || 0); }, 0),
            batch_count: mems.length,
            members: mems,
          });
        });
      };
      pushDimBuckets('purpose', function (r) { return r.production_purpose; }, function (v) { return (labelsByDim.purpose && labelsByDim.purpose[v]) || v; });
      pushDimBuckets('age_stage', function (r) { return r.age_stage; }, function (v) { return (labelsByDim.age_stage && labelsByDim.age_stage[v]) || v; });
      pushDimBuckets('sex', function (r) { return r.sex; }, function (v) { return (labelsByDim.sex && labelsByDim.sex[v]) || v; });
      pushDimBuckets('housing', function (r) { return r.pen_id == null ? '' : String(r.pen_id); }, function (v) { return habMap[v] || ('#' + v); });
      pushDimBuckets('batch_cycle', function (r) { return r.batch_cycle || r.lot || ''; }, function (v) { return v; });
      if (cfg.enabled_dimensions.indexOf('custom') !== -1) {
        cfg.custom_dimensions.forEach(function (cd) {
          const ck = cd && cd.key;
          if (!ck) return;
          const map = {};
          active.forEach(function (r) {
            const attrs = (r && r.custom_attrs && typeof r.custom_attrs === 'object') ? r.custom_attrs : {};
            const val = String(attrs[ck] != null ? attrs[ck] : (r[ck] || '')).trim();
            if (val) (map[val] = map[val] || []).push(r);
          });
          Object.keys(map).forEach(function (val) {
            const mems = map[val];
            buckets.push({
              id: 'custom:' + ck + ':' + val,
              name: (cd.label_fr || ck) + ': ' + val,
              kind: 'custom_dimension',
              dimension: 'custom:' + ck,
              custom_key: ck,
              value: val,
              headcount: mems.reduce(function (s, m) { return s + Number(m.count || 0); }, 0),
              batch_count: mems.length,
              members: mems,
            });
          });
        });
      }
    }

    return {
      grouping_mode: cfg.grouping_mode,
      buckets,
      total_active_headcount: active.reduce(function (s, r) { return s + Number(r.count || 0); }, 0),
    };
  }

  function normalizeStrawType(value, opts) {
    const o = opts || {};
    const allowed = Array.isArray(o.allowed) && o.allowed.length ? o.allowed.map(x => String(x).trim().toLowerCase()) : ['standard', 'sexed'];
    const fallback = String(o.defaultValue || allowed[0] || 'standard').trim().toLowerCase();
    const raw = String(value == null ? '' : value).trim().toLowerCase();
    if (!raw) return fallback;
    if (['standard', 'std', 'normal', 'normale', 'ordinaire', 'عادية', 'عادي'].includes(raw) && allowed.includes('standard')) {
      return 'standard';
    }
    if (['sexed', 'sexée', 'sexee', 'sélectionnée par sexe', 'selectionnee par sexe', 'sex-selected', 'محددة الجنس', 'مختارة الجنس', 'مختارة'].includes(raw) && allowed.includes('sexed')) {
      return 'sexed';
    }
    if (allowed.includes(raw)) return raw;
    return fallback;
  }

  function validateInseminationInput(data, opts) {
    const d = (data && typeof data === 'object') ? data : {};
    const o = opts || {};
    const requireSerial = o.requireStrawSerial !== false;
    const eventDate = String(d.event_date || '').trim();
    const strawSerial = String(d.straw_serial || '').trim();
    if (!eventDate) {
      return { ok: false, errorKey: 'missing_date', error: "La date d'insémination est obligatoire." };
    }
    if (requireSerial && !strawSerial) {
      return { ok: false, errorKey: 'missing_serial', error: 'Le numéro de série de la paillette est obligatoire.' };
    }
    const strawType = normalizeStrawType(d.straw_type, { allowed: o.allowedStrawTypes, defaultValue: o.defaultStrawType || 'standard' });
    return {
      ok: true,
      value: {
        event_date: eventDate,
        straw_serial: strawSerial,
        straw_type: strawType,
        inseminator: String(d.inseminator || '').trim(),
        details: String(d.details || '').trim(),
        is_fertile: !!d.is_fertile,
      },
    };
  }

  function evaluateInseminationAlert(records, opts) {
    const o = opts || {};
    const threshold = Math.max(1, Number(o.threshold || 4));
    const sorted = (Array.isArray(records) ? records.slice() : []).sort(function (a, b) {
      const da = String((a && a.event_date) || '');
      const db = String((b && b.event_date) || '');
      if (da !== db) return da.localeCompare(db);
      return Number((a && a.id) || 0) - Number((b && b.id) || 0);
    });
    let cycleAttempts = 0;
    let lastFertile = false;
    sorted.forEach(function (r) {
      cycleAttempts += 1;
      if (r && r.is_fertile) {
        cycleAttempts = 0;
        lastFertile = true;
      } else {
        lastFertile = false;
      }
    });
    const pregnant = !!(o.pregnant || (sorted.length && lastFertile));
    const unsuccessfulCount = pregnant ? 0 : cycleAttempts;
    return {
      totalCount: sorted.length,
      attemptCount: (pregnant && cycleAttempts === 0) ? sorted.length : cycleAttempts,
      unsuccessfulCount: unsuccessfulCount,
      threshold: threshold,
      pregnant: pregnant,
      alertTriggered: !pregnant && unsuccessfulCount >= threshold,
    };
  }

  globalThis.PreloadBackend = {
    safeNum,
    safePos,
    slugify,
    computeProductionCalculation,
    computeHarvestYield,
    computeMarginMetrics,
    normalizeListConfig,
    normalizeGroupsConfig,
    filterListRows,
    partitionListByGroups,
    normalizeStrawType,
    validateInseminationInput,
    evaluateInseminationAlert,
  };
})();
