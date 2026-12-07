import React, { useEffect, useMemo, useState } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

export interface MilkTrendBucket {
  key: string;
  start: string;
  end: string;
  days: number;
  year?: number;
  week?: number;
  month?: number;
  delivered: number;
  calves_milk: number;
  self_milk: number;
  total: number;
  avg_daily_total: number;
  lactating: number | null;
  per_cow: number | null;
}

export interface MilkTrendsData {
  daily: MilkTrendBucket[];
  weekly: MilkTrendBucket[];
  monthly: MilkTrendBucket[];
}

export interface MilkTrendsProps {
  trends?: MilkTrendsData | null;
  recentAvg?: number | null;
  onLogMilk?: () => void;
}

type PeriodMode = 'daily' | 'weekly' | 'monthly';
type MetricMode = 'volume' | 'yield';
type SeriesKey = 'delivered' | 'calves_milk' | 'self_milk';

interface ThemeTokens {
  blue: string;
  green: string;
  hay: string;
  conifer: string;
  ink: string;
  ink2: string;
  ink3: string;
  line: string;
  paper: string;
  inputBg: string;
  isDark: boolean;
}

declare global {
  interface Window {
    I18N?: {
      lang: string;
      t: (key: string, vars?: Record<string, string | number>) => string;
    };
    MilkTrends?: {
      mount: (container: HTMLElement | null, props: MilkTrendsProps) => void;
      unmount: (container: HTMLElement | null) => void;
    };
  }
}

function getLang(): 'fr' | 'ar' {
  if (typeof window !== 'undefined' && window.I18N?.lang === 'ar') return 'ar';
  if (typeof document !== 'undefined' && document.documentElement.lang === 'ar') return 'ar';
  return 'fr';
}

function tr(key: string, vars?: Record<string, string | number>): string {
  if (typeof window !== 'undefined' && window.I18N?.t) {
    return window.I18N.t(key, vars);
  }
  if (!vars) return key;
  return key.replace(/\{(\w+)\}/g, (_, name) => (vars[name] != null ? String(vars[name]) : ''));
}

function readThemeTokens(): ThemeTokens {
  if (typeof window === 'undefined' || typeof document === 'undefined') {
    return {
      blue: '#2c74a7',
      green: '#4c9a3a',
      hay: '#c6a05a',
      conifer: '#1c4435',
      ink: '#14231c',
      ink2: '#3d4f44',
      ink3: '#64776c',
      line: '#becbc0',
      paper: '#e2e8e1',
      inputBg: '#fbfcfb',
      isDark: false,
    };
  }
  const s = getComputedStyle(document.documentElement);
  const pick = (name: string, fallback: string) => s.getPropertyValue(name).trim() || fallback;
  const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
  return {
    blue: pick('--blue', isDark ? '#4f93c4' : '#2c74a7'),
    green: pick('--green', isDark ? '#62b04c' : '#4c9a3a'),
    hay: pick('--hay', isDark ? '#cdaa68' : '#c6a05a'),
    conifer: pick('--conifer-3', isDark ? '#4f9e7e' : '#2b5d49'),
    ink: pick('--ink', isDark ? '#e4eee7' : '#14231c'),
    ink2: pick('--ink-2', isDark ? '#b6c6bb' : '#3d4f44'),
    ink3: pick('--ink-3', isDark ? '#8ea295' : '#64776c'),
    line: pick('--line', isDark ? '#2a3c32' : '#becbc0'),
    paper: pick('--paper', isDark ? '#16231d' : '#e2e8e1'),
    inputBg: pick('--input-bg', isDark ? '#101b16' : '#fbfcfb'),
    isDark,
  };
}

function parseIsoDate(iso: string): Date {
  const parts = iso.split('-').map((n) => Number(n));
  return new Date(parts[0] || 2000, (parts[1] || 1) - 1, parts[2] || 1);
}

function fmtNum(v: number | null | undefined, digits = 1, lang: 'fr' | 'ar'): string {
  if (v == null || Number.isNaN(v)) return '—';
  const locale = lang === 'ar' ? 'ar-DZ-u-nu-latn' : 'fr-FR';
  return Number(v).toLocaleString(locale, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function fmtInt(v: number | null | undefined, lang: 'fr' | 'ar'): string {
  if (v == null || Number.isNaN(v)) return '—';
  const locale = lang === 'ar' ? 'ar-DZ-u-nu-latn' : 'fr-FR';
  return Math.round(Number(v)).toLocaleString(locale);
}

function formatAxisLabel(bucket: MilkTrendBucket, period: PeriodMode, lang: 'fr' | 'ar'): string {
  const locale = lang === 'ar' ? 'ar-DZ-u-nu-latn' : 'fr-FR';
  if (period === 'daily') {
    const d = parseIsoDate(bucket.start);
    return d.toLocaleDateString(locale, { day: 'numeric', month: 'short' });
  }
  if (period === 'weekly') {
    const prefix = lang === 'ar' ? 'أ' : 'S';
    const wk = String(bucket.week ?? '').padStart(2, '0');
    return `${prefix}${wk}`;
  }
  const d = parseIsoDate(bucket.start);
  return d.toLocaleDateString(locale, { month: 'short', year: '2-digit' });
}

function formatTooltipTitle(bucket: MilkTrendBucket, period: PeriodMode, lang: 'fr' | 'ar'): string {
  const locale = lang === 'ar' ? 'ar-DZ-u-nu-latn' : 'fr-FR';
  if (period === 'daily') {
    return parseIsoDate(bucket.start).toLocaleDateString(locale, {
      weekday: 'short',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    });
  }
  if (period === 'weekly') {
    const s = parseIsoDate(bucket.start).toLocaleDateString(locale, { day: 'numeric', month: 'short' });
    const e = parseIsoDate(bucket.end).toLocaleDateString(locale, { day: 'numeric', month: 'short', year: 'numeric' });
    const wkLabel = tr('Semaine {w}', { w: bucket.week ?? '' });
    return `${wkLabel} · ${s} – ${e}`;
  }
  return parseIsoDate(bucket.start).toLocaleDateString(locale, {
    month: 'long',
    year: 'numeric',
  });
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: ReadonlyArray<{ payload?: MilkTrendBucket }>;
  period: PeriodMode;
  metric: MetricMode;
  lang: 'fr' | 'ar';
  tokens: ThemeTokens;
}

const MilkTrendTooltip: React.FC<CustomTooltipProps> = ({
  active,
  payload,
  period,
  metric,
  lang,
  tokens,
}) => {
  if (!active || !payload || !payload.length) return null;
  const bucket = payload[0]?.payload;
  if (!bucket) return null;

  return (
    <div
      className="milk-trends-tooltip"
      dir={lang === 'ar' ? 'rtl' : 'ltr'}
      style={{
        backgroundColor: tokens.inputBg,
        borderColor: tokens.line,
        color: tokens.ink,
      }}
    >
      <div className="milk-trends-tip-title">{formatTooltipTitle(bucket, period, lang)}</div>

      {metric === 'volume' ? (
        <div className="milk-trends-tip-rows">
          <div className="milk-trends-tip-row total">
            <span>{tr('Production totale')}</span>
            <strong className="num">{fmtInt(bucket.total, lang)} {tr('L')}</strong>
          </div>
          <div className="milk-trends-tip-row">
            <span className="milk-trends-tip-lbl">
              <i className="milk-trends-swatch" style={{ backgroundColor: tokens.blue }} />
              {tr('Lait livré')}
            </span>
            <span className="num">{fmtInt(bucket.delivered, lang)} {tr('L')}</span>
          </div>
          <div className="milk-trends-tip-row">
            <span className="milk-trends-tip-lbl">
              <i className="milk-trends-swatch" style={{ backgroundColor: tokens.green }} />
              {tr('Lait des veaux')}
            </span>
            <span className="num">{fmtInt(bucket.calves_milk, lang)} {tr('L')}</span>
          </div>
          <div className="milk-trends-tip-row">
            <span className="milk-trends-tip-lbl">
              <i className="milk-trends-swatch" style={{ backgroundColor: tokens.hay }} />
              {tr('Autoconsommation')}
            </span>
            <span className="num">{fmtInt(bucket.self_milk, lang)} {tr('L')}</span>
          </div>
        </div>
      ) : (
        <div className="milk-trends-tip-rows">
          <div className="milk-trends-tip-row total">
            <span>{tr('L par vache et par jour')}</span>
            <strong className="num">{fmtNum(bucket.per_cow, 2, lang)} {tr('L')}</strong>
          </div>
          <div className="milk-trends-tip-row">
            <span>{tr('Production totale')}</span>
            <span className="num">{fmtInt(bucket.total, lang)} {tr('L')}</span>
          </div>
        </div>
      )}

      <div className="milk-trends-tip-meta">
        {bucket.lactating != null && (
          <span>{tr('{n} vaches en lactation', { n: fmtNum(bucket.lactating, 0, lang) })}</span>
        )}
        {metric === 'volume' && bucket.per_cow != null && (
          <span>{fmtNum(bucket.per_cow, 1, lang)} {tr('L / vache / j')}</span>
        )}
        {period !== 'daily' && (
          <span>{tr('{n} j saisis', { n: bucket.days })}</span>
        )}
      </div>
    </div>
  );
};

export const MilkTrendsChart: React.FC<MilkTrendsProps> = ({ trends, onLogMilk }) => {
  const [period, setPeriod] = useState<PeriodMode>('daily');
  const [metric, setMetric] = useState<MetricMode>('volume');
  const [windowMap, setWindowMap] = useState<Record<PeriodMode, number>>({
    daily: 30,
    weekly: 12,
    monthly: 12,
  });
  const [visibleSeries, setVisibleSeries] = useState<Record<SeriesKey, boolean>>({
    delivered: true,
    calves_milk: true,
    self_milk: true,
  });
  const [lang, setLang] = useState<'fr' | 'ar'>(getLang);
  const [tokens, setTokens] = useState<ThemeTokens>(readThemeTokens);

  useEffect(() => {
    const sync = () => {
      setLang(getLang());
      setTokens(readThemeTokens());
    };
    sync();
    const obs = new MutationObserver(sync);
    obs.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme', 'lang', 'dir'],
    });
    return () => obs.disconnect();
  }, []);

  const allBuckets: MilkTrendBucket[] = useMemo(() => {
    if (!trends) return [];
    const list = trends[period];
    return Array.isArray(list) ? list : [];
  }, [trends, period]);

  const activeWindow = windowMap[period];
  const visibleData = useMemo(() => {
    if (!activeWindow || activeWindow <= 0 || allBuckets.length <= activeWindow) {
      return allBuckets;
    }
    return allBuckets.slice(-activeWindow);
  }, [allBuckets, activeWindow]);

  const kpis = useMemo(() => {
    if (!visibleData.length) {
      return {
        totalVolume: 0,
        deliveredShare: 0,
        avgPerPeriod: 0,
        avgPerDay: 0,
        avgPerCow: null as number | null,
        avgLactating: null as number | null,
        daysCount: 0,
      };
    }
    let totalVolume = 0;
    let totalDelivered = 0;
    let totalDays = 0;
    let lactWeightedSum = 0;
    let totalWithLact = 0;
    let lactCount = 0;

    for (const b of visibleData) {
      totalVolume += b.total || 0;
      totalDelivered += b.delivered || 0;
      totalDays += b.days || 1;
      if (b.lactating != null && b.lactating > 0) {
        lactWeightedSum += b.lactating * (b.days || 1);
        lactCount += b.days || 1;
        if (b.per_cow != null) {
          totalWithLact += b.per_cow * b.lactating * (b.days || 1);
        }
      }
    }

    const avgPerPeriod = totalVolume / visibleData.length;
    const avgPerDay = totalDays > 0 ? totalVolume / totalDays : 0;
    const deliveredShare = totalVolume > 0 ? (totalDelivered / totalVolume) * 100 : 0;
    const avgPerCow = lactWeightedSum > 0 ? totalWithLact / lactWeightedSum : null;
    const avgLactating = lactCount > 0 ? lactWeightedSum / lactCount : null;

    return {
      totalVolume,
      deliveredShare,
      avgPerPeriod,
      avgPerDay,
      avgPerCow,
      avgLactating,
      daysCount: totalDays,
    };
  }, [visibleData]);

  const hasAnyData = (trends?.daily?.length ?? 0) > 0;
  const isAr = lang === 'ar';

  const windowOptions: Array<{ value: number; label: string }> = useMemo(() => {
    if (period === 'daily') {
      return [
        { value: 30, label: tr('30 j') },
        { value: 90, label: tr('90 j') },
        { value: 0, label: tr('Tout') },
      ];
    }
    if (period === 'weekly') {
      return [
        { value: 12, label: tr('12 sem.') },
        { value: 26, label: tr('26 sem.') },
        { value: 0, label: tr('Tout') },
      ];
    }
    return [
      { value: 12, label: tr('12 mois') },
      { value: 0, label: tr('Tout') },
    ];
  }, [period, lang]);

  const toggleSeries = (key: SeriesKey) => {
    setVisibleSeries((prev) => {
      const next = { ...prev, [key]: !prev[key] };
      if (!next.delivered && !next.calves_milk && !next.self_milk) {
        return prev;
      }
      return next;
    });
  };

  if (!hasAnyData) {
    return (
      <div className="panel milk-trends-panel">
        <div className="empty-state">
          <b>{tr('Pas encore de lait saisi.')}</b>
          <p className="muted">
            {tr('Enregistrez la production quotidienne du troupeau pour visualiser les tendances journalières, hebdomadaires et mensuelles.')}
          </p>
          {onLogMilk && (
            <button type="button" className="btn primary" onClick={onLogMilk}>
              {tr('Lait du jour')}
            </button>
          )}
        </div>
      </div>
    );
  }

  const avgReferenceValue = metric === 'volume' ? kpis.avgPerPeriod : kpis.avgPerCow;
  const topVisibleSeries: SeriesKey = visibleSeries.self_milk
    ? 'self_milk'
    : visibleSeries.calves_milk
      ? 'calves_milk'
      : 'delivered';

  return (
    <div className="panel milk-trends-panel">
      <div className="milk-trends-header">
        <div className="milk-trends-controls-primary">
          <div className="tabs" role="tablist" aria-label={tr('Période d\'analyse')}>
            {(['daily', 'weekly', 'monthly'] as PeriodMode[]).map((mode) => (
              <button
                key={mode}
                type="button"
                role="tab"
                aria-selected={period === mode}
                onClick={() => setPeriod(mode)}
              >
                {mode === 'daily' ? tr('Journalier') : mode === 'weekly' ? tr('Hebdomadaire') : tr('Mensuel')}
              </button>
            ))}
          </div>

          <div className="tabs" role="tablist" aria-label={tr('Plage affichée')}>
            {windowOptions.map((opt) => (
              <button
                key={opt.value}
                type="button"
                role="tab"
                aria-selected={activeWindow === opt.value}
                onClick={() => setWindowMap((prev) => ({ ...prev, [period]: opt.value }))}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="tabs" role="tablist" aria-label={tr('Indicateur affiché')}>
          <button
            type="button"
            role="tab"
            aria-selected={metric === 'volume'}
            onClick={() => setMetric('volume')}
          >
            {tr('Volume (L)')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={metric === 'yield'}
            onClick={() => setMetric('yield')}
          >
            {tr('L / vache / jour')}
          </button>
        </div>
      </div>

      <dl className="milk-trends-kpis">
        <div className="milk-trends-kpi">
          <dt>{tr('Production totale')}</dt>
          <dd className="num">
            {fmtInt(kpis.totalVolume, lang)} <small>{tr('L')}</small>
          </dd>
          <span className="milk-trends-kpi-sub">
            {tr('{p}% livré à la laiterie', { p: fmtNum(kpis.deliveredShare, 0, lang) })}
          </span>
        </div>

        <div className="milk-trends-kpi">
          <dt>
            {period === 'daily'
              ? tr('Moyenne journalière')
              : period === 'weekly'
                ? tr('Moyenne hebdomadaire')
                : tr('Moyenne mensuelle')}
          </dt>
          <dd className="num">
            {fmtInt(kpis.avgPerPeriod, lang)} <small>{tr('L')}</small>
          </dd>
          <span className="milk-trends-kpi-sub">
            {period === 'daily'
              ? tr('{n} j saisis', { n: kpis.daysCount })
              : tr('Soit {v} L / jour', { v: fmtInt(kpis.avgPerDay, lang) })}
          </span>
        </div>

        <div className="milk-trends-kpi">
          <dt>{tr('Rendement moyen')}</dt>
          <dd className="num">
            {fmtNum(kpis.avgPerCow, 1, lang)} <small>{tr('L / vache / j')}</small>
          </dd>
          <span className="milk-trends-kpi-sub">
            {kpis.avgLactating != null
              ? tr('{n} vaches en lactation', { n: fmtNum(kpis.avgLactating, 0, lang) })
              : tr('Effectif en lactation non saisi')}
          </span>
        </div>
      </dl>

      <div className="milk-trends-canvas" dir="ltr">
        <ResponsiveContainer width="100%" height={300}>
          <ComposedChart
            data={visibleData}
            margin={{
              top: 12,
              right: isAr ? 8 : 16,
              left: isAr ? 16 : 4,
              bottom: 6,
            }}
          >
            <defs>
              <linearGradient id="gtMilkDeliveredGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor={tokens.blue} stopOpacity={0.34} />
                <stop offset="95%" stopColor={tokens.blue} stopOpacity={0.04} />
              </linearGradient>
              <linearGradient id="gtMilkCalvesGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor={tokens.green} stopOpacity={0.32} />
                <stop offset="95%" stopColor={tokens.green} stopOpacity={0.04} />
              </linearGradient>
              <linearGradient id="gtMilkSelfGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor={tokens.hay} stopOpacity={0.34} />
                <stop offset="95%" stopColor={tokens.hay} stopOpacity={0.04} />
              </linearGradient>
              <linearGradient id="gtMilkYieldGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor={tokens.conifer} stopOpacity={0.32} />
                <stop offset="95%" stopColor={tokens.conifer} stopOpacity={0.03} />
              </linearGradient>
            </defs>

            <CartesianGrid
              stroke={tokens.line}
              strokeDasharray="3 3"
              vertical={false}
              opacity={0.7}
            />

            <XAxis
              dataKey="key"
              tickFormatter={(_, idx) => {
                const item = visibleData[idx];
                return item ? formatAxisLabel(item, period, lang) : '';
              }}
              tick={{ fill: tokens.ink3, fontSize: 12, fontFamily: 'var(--body)' }}
              tickLine={false}
              axisLine={{ stroke: tokens.line }}
              minTickGap={28}
            />

            <YAxis
              orientation={isAr ? 'right' : 'left'}
              tickFormatter={(val: number) =>
                metric === 'volume' ? fmtInt(val, lang) : fmtNum(val, 1, lang)
              }
              tick={{ fill: tokens.ink3, fontSize: 12, fontFamily: 'var(--display)' }}
              tickLine={false}
              axisLine={false}
              width={isAr ? 54 : 52}
            />

            <Tooltip
              cursor={{
                stroke: tokens.ink3,
                strokeWidth: 1,
                strokeDasharray: '3 3',
                fill: tokens.isDark ? 'rgba(255,255,255,0.04)' : 'rgba(18,48,38,0.04)',
              }}
              content={(tooltipProps) => (
                <MilkTrendTooltip
                  active={tooltipProps.active}
                  payload={tooltipProps.payload as ReadonlyArray<{ payload?: MilkTrendBucket }>}
                  period={period}
                  metric={metric}
                  lang={lang}
                  tokens={tokens}
                />
              )}
            />

            {avgReferenceValue != null && avgReferenceValue > 0 && (
              <ReferenceLine
                y={avgReferenceValue}
                stroke={tokens.ink2}
                strokeDasharray="5 4"
                strokeWidth={1.25}
                ifOverflow="extendDomain"
              />
            )}

            {metric === 'volume' && period === 'daily' && (
              <>
                {visibleSeries.delivered && (
                  <Area
                    type="monotone"
                    dataKey="delivered"
                    name={tr('Lait livré')}
                    stackId="milk"
                    stroke={tokens.blue}
                    strokeWidth={2}
                    fill="url(#gtMilkDeliveredGrad)"
                    activeDot={{ r: 4.5, strokeWidth: 2, stroke: tokens.inputBg, fill: tokens.blue }}
                    isAnimationActive={false}
                  />
                )}
                {visibleSeries.calves_milk && (
                  <Area
                    type="monotone"
                    dataKey="calves_milk"
                    name={tr('Lait des veaux')}
                    stackId="milk"
                    stroke={tokens.green}
                    strokeWidth={2}
                    fill="url(#gtMilkCalvesGrad)"
                    activeDot={{ r: 4.5, strokeWidth: 2, stroke: tokens.inputBg, fill: tokens.green }}
                    isAnimationActive={false}
                  />
                )}
                {visibleSeries.self_milk && (
                  <Area
                    type="monotone"
                    dataKey="self_milk"
                    name={tr('Autoconsommation')}
                    stackId="milk"
                    stroke={tokens.hay}
                    strokeWidth={2}
                    fill="url(#gtMilkSelfGrad)"
                    activeDot={{ r: 4.5, strokeWidth: 2, stroke: tokens.inputBg, fill: tokens.hay }}
                    isAnimationActive={false}
                  />
                )}
              </>
            )}

            {metric === 'volume' && period !== 'daily' && (
              <>
                {visibleSeries.delivered && (
                  <Bar
                    dataKey="delivered"
                    name={tr('Lait livré')}
                    stackId="milk"
                    fill={tokens.blue}
                    radius={topVisibleSeries === 'delivered' ? [4, 4, 0, 0] : [0, 0, 0, 0]}
                    maxBarSize={44}
                    isAnimationActive={false}
                  />
                )}
                {visibleSeries.calves_milk && (
                  <Bar
                    dataKey="calves_milk"
                    name={tr('Lait des veaux')}
                    stackId="milk"
                    fill={tokens.green}
                    radius={topVisibleSeries === 'calves_milk' ? [4, 4, 0, 0] : [0, 0, 0, 0]}
                    maxBarSize={44}
                    isAnimationActive={false}
                  />
                )}
                {visibleSeries.self_milk && (
                  <Bar
                    dataKey="self_milk"
                    name={tr('Autoconsommation')}
                    stackId="milk"
                    fill={tokens.hay}
                    radius={topVisibleSeries === 'self_milk' ? [4, 4, 0, 0] : [0, 0, 0, 0]}
                    maxBarSize={44}
                    isAnimationActive={false}
                  />
                )}
              </>
            )}

            {metric === 'yield' && (
              <Area
                type="monotone"
                dataKey="per_cow"
                name={tr('L par vache et par jour')}
                stroke={tokens.conifer}
                strokeWidth={2.5}
                fill="url(#gtMilkYieldGrad)"
                connectNulls
                activeDot={{ r: 5, strokeWidth: 2, stroke: tokens.inputBg, fill: tokens.conifer }}
                isAnimationActive={false}
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      <div className="milk-trends-foot">
        {metric === 'volume' ? (
          <div className="milk-trends-legend" role="group" aria-label={tr('Séries affichées')}>
            {(
              [
                ['delivered', tokens.blue, tr('Lait livré')],
                ['calves_milk', tokens.green, tr('Lait des veaux')],
                ['self_milk', tokens.hay, tr('Autoconsommation')],
              ] as Array<[SeriesKey, string, string]>
            ).map(([key, color, label]) => {
              const on = visibleSeries[key];
              return (
                <button
                  key={key}
                  type="button"
                  className={`milk-trends-leg-btn${on ? ' is-on' : ''}`}
                  aria-pressed={on}
                  onClick={() => toggleSeries(key)}
                >
                  <i style={{ backgroundColor: color }} />
                  <span>{label}</span>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="milk-trends-legend">
            <span className="milk-trends-leg-note">
              <i style={{ backgroundColor: tokens.conifer }} />
              <span>{tr('L par vache et par jour')}</span>
            </span>
          </div>
        )}

        {avgReferenceValue != null && avgReferenceValue > 0 && (
          <div className="milk-trends-avg-note muted">
            <span className="milk-trends-dash" />
            <span>
              {tr('Moyenne sur la période : {v}', {
                v:
                  metric === 'volume'
                    ? `${fmtInt(avgReferenceValue, lang)} ${tr('L')}`
                    : `${fmtNum(avgReferenceValue, 1, lang)} ${tr('L / vache / j')}`,
              })}
            </span>
          </div>
        )}
      </div>
    </div>
  );
};

const roots = new WeakMap<HTMLElement, Root>();

export function mount(container: HTMLElement | null, props: MilkTrendsProps): void {
  if (!container) return;
  let root = roots.get(container);
  if (!root) {
    root = createRoot(container);
    roots.set(container, root);
  }
  root.render(<MilkTrendsChart {...props} />);
}

export function unmount(container: HTMLElement | null): void {
  if (!container) return;
  const root = roots.get(container);
  if (root) {
    root.unmount();
    roots.delete(container);
  }
}

if (typeof window !== 'undefined') {
  window.MilkTrends = { mount, unmount };
}
