/* Preload Generic Backend JS Helpers (preload/backend/helpers.js).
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

    let rev = 0;
    if (expRev != null && !Number.isNaN(expRev)) {
      rev = Math.round(expRev * 100) / 100;
    } else if (disp === 'sold' && !Number.isNaN(up) && up > 0) {
      let billable = qty;
      if ((method === 'per_head' || method === 'per_animal') && (hc || (uw != null && uw !== 0))) {
        billable = computedVal != null ? computedVal : effective;
      } else if (method === 'fixed') {
        billable = computedVal != null ? computedVal : qty;
      } else if (uw != null && !Number.isNaN(uw) && uw !== 0) {
        billable = computedVal;
      }
      rev = Math.round(billable * up * 100) / 100;
    }

    return {
      valid: true,
      quantity: qty,
      method,
      effectiveQuantity: effective,
      computedValue: computedVal,
      revenue: rev,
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

  globalThis.PreloadBackend = {
    safeNum,
    safePos,
    slugify,
    computeProductionCalculation,
    computeHarvestYield,
    computeMarginMetrics,
  };
})();
