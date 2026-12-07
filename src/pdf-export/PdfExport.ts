import { jsPDF } from 'jspdf';

type Lang = 'fr' | 'ar';
type AlignMode = 'start' | 'end' | 'center';
type Tone = 'normal' | 'danger' | 'ok' | 'muted';

interface MilkTrendBucket {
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

interface MilkMonthRow {
  days: number;
  lactating: number | null;
  delivered: number;
  avg: number | null;
}

interface MilkRankingRow {
  id: number;
  number: string;
  avg7: number | null;
  avg30: number | null;
  best: number | null;
  last: number | null;
  last_day: string | null;
}

export interface MilkPageData {
  year: number;
  recent_avg: number | null;
  monthly: {
    months: MilkMonthRow[];
    avg_day: number | null;
    l_per_cow_year: number | null;
  };
  trends?: {
    daily?: MilkTrendBucket[];
    weekly?: MilkTrendBucket[];
    monthly?: MilkTrendBucket[];
  } | null;
  ranking?: MilkRankingRow[];
}

export interface ReportsPageData {
  period: string;
  period_name: string;
  reference: string;
  trend: Array<{ label: string; value: number | null }>;
  comparison: Array<{
    key: string;
    value: unknown;
    previous: unknown;
    difference: number | null;
    pct_change?: number | null;
    better?: boolean | null;
  }>;
  report: {
    period: { type: string; start: string; end: string; days: number };
    sections: Record<string, Record<string, unknown>>;
    indicators: Record<string, unknown>;
  };
}

export interface HerdRow {
  id: number;
  kind: 'cow' | 'heifer' | 'calf';
  number: string;
  race?: string | null;
  lactation_no?: number | null;
  days_since_calving?: number | null;
  phase?: string;
  n_ia?: number | null;
  exp_calving?: string | null;
  days_to_calving?: number | null;
  age_months?: number | null;
  sex?: string | null;
  mother?: string | null;
  birth?: string | null;
  weaning_date?: string | null;
  days_to_weaning?: number | null;
  alerts?: string[];
}

export interface HerdPageData {
  kind: 'cow' | 'heifer' | 'calf';
  rows: HerdRow[];
  counts: { cows: number; heifers: number; calves: number };
}

export interface HerdUiState {
  kind?: string;
  q?: string;
  filter?: string;
  key?: string;
  dir?: number;
}

interface GTGlobal {
  meta?: { today?: string } | null;
  PHASE?: Record<string, string>;
  ALERT?: Record<string, string>;
  KIND?: Record<string, string>;
  toast?: (msg: string, opts?: { error?: boolean }) => void;
  saveFile?: (name: string, mime: string, base64: string) => Promise<unknown>;
}

declare global {
  interface Window {
    PdfExport?: {
      exportMilkReport: (data: MilkPageData) => Promise<void>;
      exportHerdReport: (data: ReportsPageData) => Promise<void>;
      exportHerdList: (data: HerdPageData, ui?: HerdUiState) => Promise<void>;
    };
  }
}

function getGT(): GTGlobal | undefined {
  if (typeof window === 'undefined') return undefined;
  return (window as unknown as { GT?: GTGlobal }).GT;
}

const PAGE_W = 794;
const PAGE_H = 1123;
const SCALE = 2;
const PAD_X = 40;
const CONTENT_W = PAGE_W - PAD_X * 2;
const HEADER_H = 92;
const FOOTER_H = 44;
const MAX_Y = PAGE_H - FOOTER_H;

const PALETTE = {
  conifer: '#123026',
  coniferLight: '#2b5d49',
  gold: '#f2c316',
  blue: '#2c74a7',
  green: '#4c9a3a',
  hay: '#c6a05a',
  red: '#b63b2a',
  ink: '#14231c',
  ink2: '#3d4f44',
  ink3: '#64776c',
  line: '#c9d5cd',
  softBg: '#f4f7f5',
  rowAlt: '#f8faf9',
  headerBg: '#1b3e31',
  white: '#ffffff',
};

const REPORT_SECTION_LABELS: Record<string, string> = {
  herd: 'Effectif',
  production: 'Production laitière',
  feeding: 'Alimentation',
  growth: 'Croissance',
  reproduction: 'Reproduction',
  costs: 'Coûts',
  pens: 'Parcs',
  alerts: 'Alertes',
};

const REPORT_KEY_LABELS: Record<string, string> = {
  head_count: 'Effectif',
  milk_total: 'Lait total (L)',
  milk_per_cow_day: 'L / vache / jour',
  lactating_head_count: 'Vaches en lactation',
  milk_records: 'Jours de traite',
  feed_cost_total: 'Coût alimentaire (DA)',
  feed_cost_per_cow_day: 'Coût alimentaire / vache / jour',
  feed_entries: 'Lignes alimentaires',
  first_service_conception_rate: 'Réussite 1re IA (%)',
  conception_rate: 'Taux de conception (%)',
  ai_per_conception: 'IA par conception',
  pregnancy_rate: 'Taux de gestation (%)',
  total_cost: 'Coût total (DA)',
  feed_cost: 'Aliment (DA)',
  feed_share: 'Part aliment (%)',
  feed_per_cow_day: 'Aliment / vache / jour (DA)',
  total_per_cow_day: 'Coût / vache / jour (DA)',
  per_litre: 'Coût par litre (DA)',
  revenue: 'Recettes (DA)',
  margin: 'Marge (DA)',
  milk_litres_period: 'Litres de la période',
  replacement_cost_head_count: 'Génisses suivies',
  replacement_cost_avg: 'Coût moyen génisse (DA)',
  open_count: 'Alertes ouvertes',
  source: 'Source',
  by_severity: 'Par gravité',
  by_type: 'Par type',
  occupied: 'Occupés',
  capacity: 'Capacité',
  gmq_C1: 'GMQ C1',
  gmq_C2: 'GMQ C2',
  gmq_C3: 'GMQ C3',
  gmq_C4: 'GMQ C4',
  gmq_C5: 'GMQ C5',
  gmq_C6: 'GMQ C6',
  gmq_COW: 'GMQ COW',
};

function getLang(): Lang {
  if (typeof window !== 'undefined' && window.I18N?.lang === 'ar') return 'ar';
  if (typeof document !== 'undefined' && document.documentElement.lang === 'ar') return 'ar';
  return 'fr';
}

function tr(key: string, vars?: Record<string, string | number>): string {
  if (typeof window !== 'undefined' && window.I18N?.t) {
    return window.I18N.t(key, vars);
  }
  if (!vars) return key;
  return key.replace(/\{(\w+)\}/g, (_, n) => (vars[n] != null ? String(vars[n]) : ''));
}

function localeOf(lang: Lang): string {
  return lang === 'ar' ? 'ar-DZ-u-nu-latn' : 'fr-FR';
}

function fmtNum(v: number | null | undefined, digits: number, lang: Lang): string {
  if (v == null || Number.isNaN(Number(v))) return '—';
  return Number(v).toLocaleString(localeOf(lang), {
    minimumFractionDigits: 0,
    maximumFractionDigits: digits,
  });
}

function fmtInt(v: number | null | undefined, lang: Lang): string {
  return fmtNum(v, 0, lang);
}

function fmtDate(iso: string | null | undefined, lang: Lang): string {
  if (!iso) return '—';
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso));
  if (!m) return String(iso);
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return d.toLocaleDateString(localeOf(lang), { day: 'numeric', month: 'short', year: 'numeric' });
}

function monthName(index0: number, lang: Lang, shortForm = false): string {
  return new Date(2000, index0, 1).toLocaleDateString(localeOf(lang), {
    month: shortForm ? 'short' : 'long',
  });
}

function todayIso(): string {
  const gt = getGT();
  if (gt?.meta?.today) {
    return String(gt.meta.today);
  }
  return new Date().toISOString().slice(0, 10);
}

function fontStack(lang: Lang, weight = '400', size = 12): string {
  const fam =
    lang === 'ar'
      ? "'Segoe UI', 'Noto Naskh Arabic', 'Noto Sans Arabic', 'Tahoma', 'DejaVu Sans', Arial, sans-serif"
      : "'Segoe UI', Arial, Helvetica, sans-serif";
  return `${weight} ${size}px ${fam}`;
}

function roundRectPath(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
): void {
  const rad = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  ctx.moveTo(x + rad, y);
  ctx.lineTo(x + w - rad, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + rad);
  ctx.lineTo(x + w, y + h - rad);
  ctx.quadraticCurveTo(x + w, y + h, x + w - rad, y + h);
  ctx.lineTo(x + rad, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - rad);
  ctx.lineTo(x, y + rad);
  ctx.quadraticCurveTo(x, y, x + rad, y);
  ctx.closePath();
}

function arrayBufferToBase64(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  const chunk = 0x8000;
  let binary = '';
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

interface TableCol {
  header: string;
  widthFrac: number;
  align?: AlignMode;
}

interface TableCell {
  text: string;
  bold?: boolean;
  tone?: Tone;
}

interface TableRowSpec {
  cells: TableCell[];
  isTotal?: boolean;
}

class PdfBook {
  readonly lang: Lang;
  readonly isAr: boolean;
  readonly title: string;
  readonly subtitle: string;
  private pages: Array<{ canvas: HTMLCanvasElement; ctx: CanvasRenderingContext2D }> = [];
  private ctx!: CanvasRenderingContext2D;
  private y = HEADER_H;

  constructor(title: string, subtitle: string, lang: Lang) {
    this.lang = lang;
    this.isAr = lang === 'ar';
    this.title = title;
    this.subtitle = subtitle;
    this.newPage();
  }

  private getCtx(): CanvasRenderingContext2D {
    return this.ctx;
  }

  newPage(): void {
    const canvas = document.createElement('canvas');
    canvas.width = PAGE_W * SCALE;
    canvas.height = PAGE_H * SCALE;
    const ctx = canvas.getContext('2d');
    if (!ctx) throw new Error('Canvas 2D indisponible');
    ctx.scale(SCALE, SCALE);
    ctx.fillStyle = PALETTE.white;
    ctx.fillRect(0, 0, PAGE_W, PAGE_H);

    this.pages.push({ canvas, ctx });
    this.ctx = ctx;
    this.drawHeader();
    this.y = HEADER_H + 10;
  }

  ensureSpace(height: number): void {
    if (this.y + height > MAX_Y) {
      this.newPage();
    }
  }

  private drawText(
    text: string,
    x: number,
    y: number,
    opts: {
      size?: number;
      weight?: string;
      color?: string;
      align?: AlignMode;
      maxWidth?: number;
      baseline?: CanvasTextBaseline;
      forceDir?: 'ltr' | 'rtl';
    } = {},
  ): void {
    const ctx = this.getCtx();
    const size = opts.size ?? 11;
    const weight = opts.weight ?? '400';
    const align = opts.align ?? 'start';
    ctx.save();
    ctx.font = fontStack(this.lang, weight, size);
    ctx.fillStyle = opts.color ?? PALETTE.ink;
    ctx.textBaseline = opts.baseline ?? 'top';
    ctx.direction = opts.forceDir ?? (this.isAr ? 'rtl' : 'ltr');

    let drawAlign: CanvasTextAlign = 'left';
    if (align === 'center') drawAlign = 'center';
    else if (align === 'start') drawAlign = this.isAr ? 'right' : 'left';
    else if (align === 'end') drawAlign = this.isAr ? 'left' : 'right';
    ctx.textAlign = drawAlign;

    let str = String(text ?? '');
    if (opts.maxWidth && opts.maxWidth > 12) {
      while (str.length > 1 && ctx.measureText(str).width > opts.maxWidth) {
        str = str.slice(0, -1);
      }
      if (str !== String(text ?? '') && str.length > 2) {
        str = `${str.slice(0, -1)}…`;
      }
    }
    ctx.fillText(str, x, y);
    ctx.restore();
  }

  private edgeStart(xLeft: number, width: number, pad = 0): number {
    return this.isAr ? xLeft + width - pad : xLeft + pad;
  }

  private edgeEnd(xLeft: number, width: number, pad = 0): number {
    return this.isAr ? xLeft + pad : xLeft + width - pad;
  }

  private drawHeader(): void {
    const ctx = this.getCtx();
    ctx.fillStyle = PALETTE.conifer;
    ctx.fillRect(0, 0, PAGE_W, 7);
    ctx.fillStyle = PALETTE.gold;
    ctx.fillRect(0, 7, PAGE_W, 2.5);

    const startX = this.edgeStart(PAD_X, CONTENT_W);
    const endX = this.edgeEnd(PAD_X, CONTENT_W);

    this.drawText(tr('Animals farm'), startX, 18, {
      size: 9.5,
      weight: '600',
      color: PALETTE.coniferLight,
      align: 'start',
    });

    this.drawText(this.title, startX, 34, {
      size: 18,
      weight: '700',
      color: PALETTE.ink,
      align: 'start',
      maxWidth: CONTENT_W - 150,
    });

    this.drawText(this.subtitle, startX, 60, {
      size: 10.5,
      weight: '400',
      color: PALETTE.ink3,
      align: 'start',
      maxWidth: CONTENT_W - 150,
    });

    this.drawText(tr('Exporté le {d}', { d: fmtDate(todayIso(), this.lang) }), endX, 20, {
      size: 9.5,
      weight: '500',
      color: PALETTE.ink3,
      align: 'end',
    });

    ctx.strokeStyle = PALETTE.line;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(PAD_X, HEADER_H - 6);
    ctx.lineTo(PAD_X + CONTENT_W, HEADER_H - 6);
    ctx.stroke();
  }

  drawKpiRow(cards: Array<{ label: string; value: string; sub?: string; tone?: Tone }>): void {
    if (!cards.length) return;
    const h = 68;
    this.ensureSpace(h + 14);
    const gap = 10;
    const n = cards.length;
    const w = (CONTENT_W - gap * (n - 1)) / n;
    const ordered = this.isAr ? [...cards].reverse() : cards;
    const ctx = this.getCtx();

    ordered.forEach((card, idx) => {
      const x = PAD_X + idx * (w + gap);
      ctx.fillStyle = PALETTE.softBg;
      roundRectPath(ctx, x, this.y, w, h, 7);
      ctx.fill();
      ctx.strokeStyle = PALETTE.line;
      ctx.lineWidth = 1;
      ctx.stroke();

      const sx = this.edgeStart(x, w, 12);
      this.drawText(card.label, sx, this.y + 10, {
        size: 9.5,
        weight: '600',
        color: PALETTE.ink3,
        align: 'start',
        maxWidth: w - 24,
      });

      const valColor =
        card.tone === 'danger' ? PALETTE.red : card.tone === 'ok' ? PALETTE.green : PALETTE.ink;
      this.drawText(card.value, sx, this.y + 27, {
        size: 16,
        weight: '700',
        color: valColor,
        align: 'start',
        maxWidth: w - 24,
      });

      if (card.sub) {
        this.drawText(card.sub, sx, this.y + 49, {
          size: 8.5,
          weight: '400',
          color: PALETTE.ink2,
          align: 'start',
          maxWidth: w - 24,
        });
      }
    });

    this.y += h + 16;
  }

  drawSectionTitle(title: string, aside = ''): void {
    this.ensureSpace(58);
    const ctx = this.getCtx();
    const sx = this.edgeStart(PAD_X, CONTENT_W);
    const ex = this.edgeEnd(PAD_X, CONTENT_W);
    this.drawText(title, sx, this.y, {
      size: 13,
      weight: '700',
      color: PALETTE.conifer,
      align: 'start',
      maxWidth: CONTENT_W - 120,
    });
    if (aside) {
      this.drawText(aside, ex, this.y + 2, {
        size: 10,
        weight: '600',
        color: PALETTE.ink3,
        align: 'end',
      });
    }
    this.y += 21;
    ctx.strokeStyle = PALETTE.line;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(PAD_X, this.y);
    ctx.lineTo(PAD_X + CONTENT_W, this.y);
    ctx.stroke();
    this.y += 10;
  }

  drawTable(cols: TableCol[], rows: TableRowSpec[]): void {
    if (!rows.length) {
      this.ensureSpace(26);
      this.drawText(tr('Aucune donnée.'), this.edgeStart(PAD_X, CONTENT_W), this.y, {
        size: 10.5,
        color: PALETTE.ink3,
      });
      this.y += 24;
      return;
    }

    const headH = 26;
    const rowH = 23;
    const totalFrac = cols.reduce((s, c) => s + c.widthFrac, 0) || 1;
    const orderedCols = this.isAr
      ? [...cols].map((c, i) => ({ col: c, origIdx: i })).reverse()
      : cols.map((c, i) => ({ col: c, origIdx: i }));
    const colWidths = orderedCols.map((item) => (item.col.widthFrac / totalFrac) * CONTENT_W);

    const drawHeaderRow = () => {
      const ctx = this.getCtx();
      ctx.fillStyle = PALETTE.headerBg;
      roundRectPath(ctx, PAD_X, this.y, CONTENT_W, headH, 4);
      ctx.fill();
      let cx = PAD_X;
      orderedCols.forEach((item, idx) => {
        const w = colWidths[idx];
        const align = item.col.align ?? 'start';
        const tx =
          align === 'center'
            ? cx + w / 2
            : align === 'end'
              ? this.edgeEnd(cx, w, 9)
              : this.edgeStart(cx, w, 9);
        this.drawText(item.col.header, tx, this.y + 7, {
          size: 9.5,
          weight: '700',
          color: PALETTE.white,
          align,
          maxWidth: w - 16,
        });
        cx += w;
      });
      this.y += headH;
    };

    this.ensureSpace(headH + rowH);
    drawHeaderRow();

    rows.forEach((row, rIdx) => {
      if (this.y + rowH > MAX_Y) {
        this.newPage();
        drawHeaderRow();
      }
      const ctx = this.getCtx();
      if (row.isTotal) {
        ctx.fillStyle = '#e8efeb';
        ctx.fillRect(PAD_X, this.y, CONTENT_W, rowH);
      } else if (rIdx % 2 === 1) {
        ctx.fillStyle = PALETTE.rowAlt;
        ctx.fillRect(PAD_X, this.y, CONTENT_W, rowH);
      }

      ctx.strokeStyle = PALETTE.line;
      ctx.lineWidth = 0.7;
      ctx.beginPath();
      ctx.moveTo(PAD_X, this.y + rowH);
      ctx.lineTo(PAD_X + CONTENT_W, this.y + rowH);
      ctx.stroke();

      let cx = PAD_X;
      orderedCols.forEach((item, idx) => {
        const w = colWidths[idx];
        const cell = row.cells[item.origIdx] ?? { text: '—' };
        const align = item.col.align ?? 'start';
        const tx =
          align === 'center'
            ? cx + w / 2
            : align === 'end'
              ? this.edgeEnd(cx, w, 9)
              : this.edgeStart(cx, w, 9);
        const color =
          cell.tone === 'danger'
            ? PALETTE.red
            : cell.tone === 'ok'
              ? PALETTE.green
              : cell.tone === 'muted'
                ? PALETTE.ink3
                : PALETTE.ink;
        this.drawText(cell.text, tx, this.y + 6, {
          size: 9.5,
          weight: cell.bold || row.isTotal ? '700' : '400',
          color,
          align,
          maxWidth: w - 16,
        });
        cx += w;
      });
      this.y += rowH;
    });

    this.y += 14;
  }

  drawMonthlyMilkChart(
    year: number,
    months: MilkMonthRow[],
    monthlyBuckets: MilkTrendBucket[],
  ): void {
    const boxH = 248;
    this.ensureSpace(boxH + 14);
    const ctx = this.getCtx();

    ctx.fillStyle = PALETTE.white;
    roundRectPath(ctx, PAD_X, this.y, CONTENT_W, boxH, 7);
    ctx.fill();
    ctx.strokeStyle = PALETTE.line;
    ctx.lineWidth = 1;
    ctx.stroke();

    const byKey = new Map<string, MilkTrendBucket>();
    for (const b of monthlyBuckets) {
      byKey.set(b.key, b);
    }

    const items = months.map((m, idx) => {
      const mm = String(idx + 1).padStart(2, '0');
      const b = byKey.get(`${year}-${mm}`);
      const delivered = b ? b.delivered : m.delivered || 0;
      const calves = b ? b.calves_milk : 0;
      const self = b ? b.self_milk : 0;
      const total = delivered + calves + self;
      const avg = m.avg != null ? m.avg : b?.per_cow ?? null;
      return {
        label: monthName(idx, this.lang, true),
        delivered,
        calves,
        self,
        total,
        avg,
      };
    });

    const hasStacked = items.some((x) => x.calves > 0 || x.self > 0);
    const hasAvg = items.some((x) => x.avg != null && x.avg > 0);
    const legendItems: Array<{ color: string; label: string; isLine?: boolean }> = [
      { color: PALETTE.blue, label: tr('Lait livré (L)') },
    ];
    if (hasStacked) {
      legendItems.push({ color: PALETTE.green, label: tr('Lait des veaux') });
      legendItems.push({ color: PALETTE.hay, label: tr('Autoconsommation') });
    }
    if (hasAvg) {
      legendItems.push({ color: PALETTE.conifer, label: tr('L / vache / jour'), isLine: true });
    }

    // Legend strip
    let lx = PAD_X + 16;
    const ly = this.y + 12;
    legendItems.forEach((leg) => {
      ctx.save();
      if (leg.isLine) {
        ctx.strokeStyle = leg.color;
        ctx.lineWidth = 2.2;
        ctx.beginPath();
        ctx.moveTo(lx, ly + 6);
        ctx.lineTo(lx + 16, ly + 6);
        ctx.stroke();
        ctx.fillStyle = leg.color;
        ctx.beginPath();
        ctx.arc(lx + 8, ly + 6, 3, 0, Math.PI * 2);
        ctx.fill();
      } else {
        ctx.fillStyle = leg.color;
        roundRectPath(ctx, lx, ly + 1, 11, 10, 2);
        ctx.fill();
      }
      ctx.restore();
      ctx.save();
      ctx.font = fontStack(this.lang, '600', 9.5);
      ctx.fillStyle = PALETTE.ink2;
      ctx.textBaseline = 'top';
      ctx.direction = this.isAr ? 'rtl' : 'ltr';
      ctx.textAlign = 'left';
      const labelOffset = leg.isLine ? 21 : 15;
      ctx.fillText(leg.label, lx + labelOffset, ly + 1);
      const tw = ctx.measureText(leg.label).width;
      ctx.restore();
      lx += labelOffset + tw + 18;
    });

    const plotX = PAD_X + 54;
    const plotY = this.y + 36;
    const plotW = CONTENT_W - (hasAvg ? 102 : 70);
    const plotH = boxH - 68;

    const maxVol = Math.max(10, ...items.map((x) => x.total)) * 1.15;
    const maxAvg = Math.max(5, ...items.map((x) => x.avg || 0)) * 1.18;

    // Gridlines + Y ticks
    const gridSteps = 4;
    for (let i = 0; i <= gridSteps; i++) {
      const frac = i / gridSteps;
      const gy = plotY + plotH - frac * plotH;
      ctx.save();
      ctx.strokeStyle = i === 0 ? PALETTE.ink3 : PALETTE.line;
      ctx.lineWidth = i === 0 ? 1 : 0.7;
      if (i > 0) ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(plotX, gy);
      ctx.lineTo(plotX + plotW, gy);
      ctx.stroke();
      ctx.restore();

      const yVal = Math.round((maxVol * frac) / 10) * 10;
      ctx.save();
      ctx.font = fontStack(this.lang, '500', 8.5);
      ctx.fillStyle = PALETTE.ink3;
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      ctx.fillText(fmtInt(yVal, this.lang), plotX - 7, gy);

      if (hasAvg) {
        const aVal = maxAvg * frac;
        ctx.textAlign = 'left';
        ctx.fillStyle = PALETTE.conifer;
        ctx.fillText(fmtNum(aVal, 1, this.lang), plotX + plotW + 7, gy);
      }
      ctx.restore();
    }

    // Bars (Jan -> Dec left-to-right)
    const slotW = plotW / 12;
    const barW = Math.min(28, slotW * 0.58);

    items.forEach((item, idx) => {
      const cx = plotX + slotW * idx + slotW / 2;
      const bx = cx - barW / 2;
      let curY = plotY + plotH;

      const drawSeg = (val: number, color: string) => {
        if (val <= 0) return;
        const sh = (val / maxVol) * plotH;
        curY -= sh;
        ctx.fillStyle = color;
        ctx.fillRect(bx, curY, barW, sh);
      };

      drawSeg(item.delivered, PALETTE.blue);
      drawSeg(item.calves, PALETTE.green);
      drawSeg(item.self, PALETTE.hay);

      if (item.total > 0) {
        ctx.save();
        ctx.font = fontStack(this.lang, '600', 8);
        ctx.fillStyle = PALETTE.ink2;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'bottom';
        ctx.fillText(fmtInt(item.total, this.lang), cx, curY - 2);
        ctx.restore();
      }

      ctx.save();
      ctx.font = fontStack(this.lang, '500', 8.5);
      ctx.fillStyle = PALETTE.ink2;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.direction = this.isAr ? 'rtl' : 'ltr';
      ctx.fillText(item.label, cx, plotY + plotH + 7);
      ctx.restore();
    });

    // Yield curve overlay
    if (hasAvg) {
      const pts: Array<{ x: number; y: number }> = [];
      items.forEach((item, idx) => {
        if (item.avg != null && item.avg > 0) {
          const cx = plotX + slotW * idx + slotW / 2;
          const cy = plotY + plotH - (item.avg / maxAvg) * plotH;
          pts.push({ x: cx, y: cy });
        }
      });
      if (pts.length > 1) {
        ctx.save();
        ctx.strokeStyle = PALETTE.conifer;
        ctx.lineWidth = 2;
        ctx.beginPath();
        pts.forEach((pt, idx) => {
          if (idx === 0) ctx.moveTo(pt.x, pt.y);
          else ctx.lineTo(pt.x, pt.y);
        });
        ctx.stroke();
        ctx.restore();
      }
      pts.forEach((pt) => {
        ctx.save();
        ctx.fillStyle = PALETTE.white;
        ctx.strokeStyle = PALETTE.conifer;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, 3.2, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.restore();
      });
    }

    this.y += boxH + 14;
  }

  drawMonthlyTrendHistoryChart(buckets: MilkTrendBucket[]): void {
    const recent = buckets.slice(-15);
    if (recent.length < 2) return;
    const boxH = 212;
    this.ensureSpace(boxH + 14);
    const ctx = this.getCtx();

    ctx.fillStyle = PALETTE.white;
    roundRectPath(ctx, PAD_X, this.y, CONTENT_W, boxH, 7);
    ctx.fill();
    ctx.strokeStyle = PALETTE.line;
    ctx.lineWidth = 1;
    ctx.stroke();

    const plotX = PAD_X + 54;
    const plotY = this.y + 22;
    const plotW = CONTENT_W - 72;
    const plotH = boxH - 54;

    const maxVol = Math.max(10, ...recent.map((b) => b.total || 0)) * 1.15;
    const avgLine =
      recent.reduce((acc, b) => acc + (b.total || 0), 0) / Math.max(1, recent.length);

    for (let i = 0; i <= 4; i++) {
      const frac = i / 4;
      const gy = plotY + plotH - frac * plotH;
      ctx.save();
      ctx.strokeStyle = i === 0 ? PALETTE.ink3 : PALETTE.line;
      ctx.lineWidth = i === 0 ? 1 : 0.7;
      if (i > 0) ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(plotX, gy);
      ctx.lineTo(plotX + plotW, gy);
      ctx.stroke();
      ctx.restore();

      ctx.save();
      ctx.font = fontStack(this.lang, '500', 8.5);
      ctx.fillStyle = PALETTE.ink3;
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      ctx.fillText(fmtInt(Math.round((maxVol * frac) / 10) * 10, this.lang), plotX - 7, gy);
      ctx.restore();
    }

    const slotW = plotW / recent.length;
    const barW = Math.min(28, slotW * 0.56);

    recent.forEach((b, idx) => {
      const cx = plotX + slotW * idx + slotW / 2;
      const bx = cx - barW / 2;
      let curY = plotY + plotH;
      const segs: Array<[number, string]> = [
        [b.delivered || 0, PALETTE.blue],
        [b.calves_milk || 0, PALETTE.green],
        [b.self_milk || 0, PALETTE.hay],
      ];
      segs.forEach(([val, color]) => {
        if (val <= 0) return;
        const sh = (val / maxVol) * plotH;
        curY -= sh;
        ctx.fillStyle = color;
        ctx.fillRect(bx, curY, barW, sh);
      });

      const d = b.start ? fmtDate(b.start, this.lang) : b.key;
      const shortLbl = b.start
        ? new Date(
            Number(b.start.slice(0, 4)),
            Number(b.start.slice(5, 7)) - 1,
            1,
          ).toLocaleDateString(localeOf(this.lang), { month: 'short', year: '2-digit' })
        : d;

      ctx.save();
      ctx.font = fontStack(this.lang, '500', 8);
      ctx.fillStyle = PALETTE.ink2;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.direction = this.isAr ? 'rtl' : 'ltr';
      ctx.fillText(shortLbl, cx, plotY + plotH + 7);
      ctx.restore();
    });

    if (avgLine > 0) {
      const ay = plotY + plotH - (avgLine / maxVol) * plotH;
      ctx.save();
      ctx.strokeStyle = PALETTE.ink2;
      ctx.lineWidth = 1.4;
      ctx.setLineDash([6, 4]);
      ctx.beginPath();
      ctx.moveTo(plotX, ay);
      ctx.lineTo(plotX + plotW, ay);
      ctx.stroke();
      ctx.restore();
    }

    this.y += boxH + 14;
  }

  drawReportTrendChart(trend: Array<{ label: string; value: number | null }>): void {
    const pts = trend.filter((p) => p.value != null);
    if (!pts.length) return;
    const boxH = 185;
    this.ensureSpace(boxH + 14);
    const ctx = this.getCtx();

    ctx.fillStyle = PALETTE.white;
    roundRectPath(ctx, PAD_X, this.y, CONTENT_W, boxH, 7);
    ctx.fill();
    ctx.strokeStyle = PALETTE.line;
    ctx.lineWidth = 1;
    ctx.stroke();

    const plotX = PAD_X + 58;
    const plotY = this.y + 22;
    const plotW = CONTENT_W - 88;
    const plotH = boxH - 54;
    const maxVal = Math.max(10, ...pts.map((p) => Number(p.value || 0))) * 1.18;

    for (let i = 0; i <= 3; i++) {
      const frac = i / 3;
      const gy = plotY + plotH - frac * plotH;
      ctx.save();
      ctx.strokeStyle = i === 0 ? PALETTE.ink3 : PALETTE.line;
      ctx.lineWidth = i === 0 ? 1 : 0.7;
      if (i > 0) ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(plotX, gy);
      ctx.lineTo(plotX + plotW, gy);
      ctx.stroke();
      ctx.restore();

      ctx.save();
      ctx.font = fontStack(this.lang, '500', 8.5);
      ctx.fillStyle = PALETTE.ink3;
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      ctx.fillText(fmtInt(Math.round(maxVal * frac), this.lang), plotX - 8, gy);
      ctx.restore();
    }

    const coords = pts.map((p, idx) => {
      const cx =
        pts.length === 1
          ? plotX + plotW / 2
          : plotX + (idx / (pts.length - 1)) * plotW;
      const cy = plotY + plotH - (Number(p.value || 0) / maxVal) * plotH;
      return { x: cx, y: cy, label: p.label, val: Number(p.value || 0) };
    });

    if (coords.length > 1) {
      ctx.save();
      const grad = ctx.createLinearGradient(0, plotY, 0, plotY + plotH);
      grad.addColorStop(0, 'rgba(76, 154, 58, 0.28)');
      grad.addColorStop(1, 'rgba(76, 154, 58, 0.03)');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.moveTo(coords[0].x, plotY + plotH);
      coords.forEach((c) => ctx.lineTo(c.x, c.y));
      ctx.lineTo(coords[coords.length - 1].x, plotY + plotH);
      ctx.closePath();
      ctx.fill();

      ctx.strokeStyle = PALETTE.green;
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      coords.forEach((c, i) => {
        if (i === 0) ctx.moveTo(c.x, c.y);
        else ctx.lineTo(c.x, c.y);
      });
      ctx.stroke();
      ctx.restore();
    }

    coords.forEach((c) => {
      ctx.save();
      ctx.fillStyle = PALETTE.white;
      ctx.strokeStyle = PALETTE.green;
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      ctx.arc(c.x, c.y, 4, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      ctx.font = fontStack(this.lang, '700', 9);
      ctx.fillStyle = PALETTE.ink;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'bottom';
      ctx.fillText(`${fmtInt(c.val, this.lang)} ${tr('L')}`, c.x, c.y - 7);

      ctx.font = fontStack(this.lang, '500', 9);
      ctx.fillStyle = PALETTE.ink2;
      ctx.textBaseline = 'top';
      ctx.fillText(c.label, c.x, plotY + plotH + 8);
      ctx.restore();
    });

    this.y += boxH + 14;
  }

  toPdfBase64(): string {
    const total = this.pages.length;
    this.pages.forEach((pg, idx) => {
      this.ctx = pg.ctx;
      const fy = PAGE_H - 34;
      pg.ctx.strokeStyle = PALETTE.line;
      pg.ctx.lineWidth = 0.8;
      pg.ctx.beginPath();
      pg.ctx.moveTo(PAD_X, fy);
      pg.ctx.lineTo(PAD_X + CONTENT_W, fy);
      pg.ctx.stroke();

      this.drawText(tr('Animals farm'), this.edgeStart(PAD_X, CONTENT_W), fy + 9, {
        size: 8.5,
        color: PALETTE.ink3,
        align: 'start',
      });
      this.drawText(
        tr('Page {p} / {n}', { p: idx + 1, n: total }),
        this.edgeEnd(PAD_X, CONTENT_W),
        fy + 9,
        {
          size: 8.5,
          weight: '600',
          color: PALETTE.ink2,
          align: 'end',
        },
      );
    });

    const pdf = new jsPDF({
      orientation: 'portrait',
      unit: 'mm',
      format: 'a4',
      compress: true,
    });
    this.pages.forEach((pg, idx) => {
      if (idx > 0) pdf.addPage();
      const dataUrl = pg.canvas.toDataURL('image/png');
      pdf.addImage(dataUrl, 'PNG', 0, 0, 210, 297, undefined, 'FAST');
    });
    return arrayBufferToBase64(pdf.output('arraybuffer'));
  }
}

async function savePdf(filename: string, book: PdfBook): Promise<void> {
  const b64 = book.toPdfBase64();
  const gt = getGT();
  if (gt?.saveFile) {
    await gt.saveFile(filename, 'application/pdf', b64);
    return;
  }
  const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const blob = new Blob([bytes], { type: 'application/pdf' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => {
    a.remove();
    URL.revokeObjectURL(url);
  }, 400);
}

export function buildMilkReportBook(d: MilkPageData): PdfBook {
  const lang = getLang();
  const months = d.monthly?.months || [];
  const subtitle =
    d.recent_avg != null
      ? tr('Moyenne récente : {v} L par vache et par jour.', { v: fmtNum(d.recent_avg, 1, lang) })
      : tr('Année {y}', { y: d.year });

  const book = new PdfBook(
    tr('Production laitière mensuelle — {y}', { y: d.year }),
    subtitle,
    lang,
  );

  const totalDelivered = months.reduce((acc, x) => acc + (x.delivered || 0), 0);
  const activeMonths = months.filter((x) => (x.days || 0) > 0);
  let peakIdx = -1;
  let peakVal = 0;
  months.forEach((x, idx) => {
    if ((x.delivered || 0) > peakVal) {
      peakVal = x.delivered || 0;
      peakIdx = idx;
    }
  });

  book.drawKpiRow([
    {
      label: tr('Lait livré (L)'),
      value: `${fmtInt(totalDelivered, lang)} ${tr('L')}`,
      sub: tr('{n} mois saisis', { n: activeMonths.length }),
    },
    {
      label: tr('Rendement moyen'),
      value:
        d.monthly?.avg_day != null
          ? `${fmtNum(d.monthly.avg_day, 1, lang)} ${tr('L')}`
          : '—',
      sub: tr('L par vache et par jour'),
    },
    {
      label: tr('Production / lactation'),
      value:
        d.monthly?.l_per_cow_year != null
          ? `${fmtInt(d.monthly.l_per_cow_year, lang)} ${tr('L')}`
          : '—',
      sub: tr('Estimation annuelle'),
    },
    {
      label: tr('Mois record'),
      value: peakIdx >= 0 ? `${fmtInt(peakVal, lang)} ${tr('L')}` : '—',
      sub: peakIdx >= 0 ? monthName(peakIdx, lang) : '—',
    },
  ]);

  const monthlyBuckets = d.trends?.monthly || [];
  book.drawSectionTitle(
    tr('Graphique mensuel de production ({y})', { y: d.year }),
    tr('Lait livré (L)'),
  );
  book.drawMonthlyMilkChart(d.year, months, monthlyBuckets);

  if (monthlyBuckets.length >= 2) {
    book.drawSectionTitle(tr('Évolution mensuelle du troupeau'), tr('Tendances mensuelles'));
    book.drawMonthlyTrendHistoryChart(monthlyBuckets);
  }

  book.drawSectionTitle(tr('Détail mensuel — Année {y}', { y: d.year }));
  const totalDays = months.reduce((acc, x) => acc + (x.days || 0), 0);
  const lactVals = activeMonths.map((x) => x.lactating).filter((v): v is number => v != null);
  const avgLact =
    lactVals.length > 0 ? lactVals.reduce((a, b) => a + b, 0) / lactVals.length : null;

  const monthRows: TableRowSpec[] = months.map((x, idx) => ({
    cells: [
      { text: monthName(idx, lang), bold: true },
      { text: x.days ? fmtInt(x.days, lang) : '—' },
      { text: x.lactating != null ? fmtInt(x.lactating, lang) : '—' },
      { text: x.delivered ? fmtInt(x.delivered, lang) : '—' },
      { text: x.avg != null ? fmtNum(x.avg, 2, lang) : '—' },
    ],
  }));
  monthRows.push({
    isTotal: true,
    cells: [
      { text: tr('Total / Moyenne') },
      { text: fmtInt(totalDays, lang) },
      { text: avgLact != null ? fmtInt(avgLact, lang) : '—' },
      { text: fmtInt(totalDelivered, lang) },
      { text: d.monthly?.avg_day != null ? fmtNum(d.monthly.avg_day, 2, lang) : '—' },
    ],
  });

  book.drawTable(
    [
      { header: tr('Mois'), widthFrac: 2.2, align: 'start' },
      { header: tr('Jours saisis'), widthFrac: 1.3, align: 'end' },
      { header: tr('Vaches en lactation'), widthFrac: 1.7, align: 'end' },
      { header: tr('Lait livré (L)'), widthFrac: 1.6, align: 'end' },
      { header: tr('L / vache / jour'), widthFrac: 1.7, align: 'end' },
    ],
    monthRows,
  );

  const ranking = d.ranking || [];
  if (ranking.length > 0) {
    book.drawSectionTitle(
      tr('Vaches les plus productives'),
      tr('{n} vaches', { n: ranking.length }),
    );
    book.drawTable(
      [
        { header: tr('Numéro'), widthFrac: 1.6, align: 'start' },
        { header: tr('Moyenne 7 j (L)'), widthFrac: 1.5, align: 'end' },
        { header: tr('Moyenne 30 j (L)'), widthFrac: 1.5, align: 'end' },
        { header: tr('Meilleure journée (L)'), widthFrac: 1.6, align: 'end' },
        { header: tr('Dernier relevé'), widthFrac: 1.8, align: 'end' },
      ],
      ranking.slice(0, 30).map((r) => ({
        cells: [
          { text: String(r.number), bold: true },
          { text: r.avg7 != null ? fmtNum(r.avg7, 1, lang) : '—' },
          { text: r.avg30 != null ? fmtNum(r.avg30, 1, lang) : '—' },
          { text: r.best != null ? fmtNum(r.best, 1, lang) : '—' },
          { text: r.last_day ? fmtDate(r.last_day, lang) : '—' },
        ],
      })),
    );
  }

  return book;
}

function formatReportVal(v: unknown, lang: Lang): string {
  if (v == null) return '—';
  if (typeof v === 'number') return fmtNum(v, Number.isInteger(v) ? 0 : 2, lang);
  if (typeof v === 'object') {
    const entries = Object.entries(v as Record<string, unknown>);
    if (!entries.length) return '—';
    return entries
      .map(([k, x]) => `${tr(REPORT_KEY_LABELS[k] || k)} : ${formatReportVal(x, lang)}`)
      .join(' · ');
  }
  return tr(String(v));
}

export function buildHerdReportBook(d: ReportsPageData): PdfBook {
  const lang = getLang();
  const r = d.report;
  const p = r.period;
  const ind = r.indicators || {};
  const subtitle = `${fmtDate(p.start, lang)} → ${fmtDate(p.end, lang)} · ${tr('{n} jours', { n: p.days })}`;

  const book = new PdfBook(
    tr('Rapport {t}', { t: tr(d.period_name || d.period) }),
    subtitle,
    lang,
  );

  const marginVal = typeof ind.margin === 'number' ? ind.margin : null;
  book.drawKpiRow([
    { label: tr('Effectif'), value: fmtInt(ind.head_count as number | null, lang) },
    {
      label: tr('Lait total'),
      value: `${fmtInt(ind.milk_total as number | null, lang)} ${tr('L')}`,
    },
    {
      label: tr('L / vache / jour'),
      value: fmtNum(ind.milk_per_cow_day as number | null, 2, lang),
    },
    {
      label: tr('Marge'),
      value: `${fmtInt(marginVal, lang)} ${tr('DA')}`,
      tone: marginVal != null && marginVal < 0 ? 'danger' : 'normal',
    },
  ]);

  if (d.trend && d.trend.length > 0) {
    book.drawSectionTitle(tr('Tendance de la production'));
    book.drawReportTrendChart(d.trend);
  }

  const sections = r.sections || {};
  Object.keys(REPORT_SECTION_LABELS).forEach((secKey) => {
    const sec = sections[secKey];
    if (!sec || !Object.keys(sec).length) return;
    book.drawSectionTitle(tr(REPORT_SECTION_LABELS[secKey]));
    const rows: TableRowSpec[] = Object.entries(sec)
      .filter(([k]) => k !== 'by_category')
      .map(([k, v]) => ({
        cells: [
          { text: tr(REPORT_KEY_LABELS[k] || k.replace(/_/g, ' ')) },
          { text: formatReportVal(v, lang), bold: true },
        ],
      }));

    if (sec.by_category && typeof sec.by_category === 'object') {
      const catStr = Object.entries(sec.by_category as Record<string, unknown>)
        .map(([k, v]) => `${tr(k)} : ${v}`)
        .join(' · ');
      if (catStr) {
        rows.push({
          cells: [{ text: tr('Par catégorie') }, { text: catStr, bold: true }],
        });
      }
    }

    book.drawTable(
      [
        { header: tr('Indicateur'), widthFrac: 3, align: 'start' },
        { header: tr('Valeur'), widthFrac: 3, align: 'end' },
      ],
      rows,
    );
  });

  const compRows = (d.comparison || []).filter((c) => typeof c.value !== 'object');
  if (compRows.length > 0) {
    book.drawSectionTitle(tr('Comparaison avec la période précédente'));
    book.drawTable(
      [
        { header: tr('Indicateur'), widthFrac: 2.7, align: 'start' },
        { header: tr('Valeur'), widthFrac: 1.4, align: 'end' },
        { header: tr('Précédent'), widthFrac: 1.4, align: 'end' },
        { header: tr('Écart'), widthFrac: 1.4, align: 'end' },
      ],
      compRows.map((c) => {
        const diffStr =
          c.difference == null
            ? '—'
            : `${c.difference > 0 ? '+' : ''}${formatReportVal(c.difference, lang)}`;
        return {
          cells: [
            { text: tr(REPORT_KEY_LABELS[c.key] || c.key.replace(/_/g, ' ')) },
            { text: formatReportVal(c.value, lang), bold: true },
            { text: formatReportVal(c.previous, lang) },
            {
              text: diffStr,
              tone: c.difference != null && c.difference < 0 ? 'danger' : 'normal',
            },
          ],
        };
      }),
    );
  }

  return book;
}

export function buildHerdListBook(d: HerdPageData, ui?: HerdUiState): PdfBook {
  const lang = getLang();
  const kind = d.kind || 'cow';
  const kindLabel = tr(kind === 'cow' ? 'Vaches' : kind === 'heifer' ? 'Génisses' : 'Veaux');
  const q = (ui?.q || '').trim().toLowerCase();
  const filter = ui?.filter || 'all';
  const sortKey = ui?.key || 'number';
  const sortDir = ui?.dir ?? 1;

  let rows = (d.rows || []).filter((r) => !q || String(r.number).toLowerCase().includes(q));
  if (filter !== 'all') {
    rows = rows.filter((r) =>
      filter === 'alert'
        ? (r.alerts || []).length > 0
        : kind === 'calf'
          ? String(r.sex || '').toUpperCase().startsWith(filter)
          : r.phase === filter,
    );
  }

  rows = [...rows].sort((a, b) => {
    const x = (a as unknown as Record<string, unknown>)[sortKey];
    const y = (b as unknown as Record<string, unknown>)[sortKey];
    let cmp = 0;
    if (sortKey === 'number') {
      cmp = String(x || '').localeCompare(String(y || ''), undefined, { numeric: true });
    } else if (sortKey === 'alerts') {
      cmp = ((x as unknown[])?.length || 0) - ((y as unknown[])?.length || 0);
    } else if (x == null && y == null) {
      cmp = 0;
    } else if (x == null) {
      cmp = 1;
    } else if (y == null) {
      cmp = -1;
    } else if (typeof x === 'number' && typeof y === 'number') {
      cmp = x - y;
    } else {
      cmp = String(x).localeCompare(String(y));
    }
    return cmp * sortDir;
  });

  const book = new PdfBook(
    tr('État du troupeau — {k}', { k: kindLabel }),
    tr('{n} animal(aux) affiché(s)', { n: rows.length }),
    lang,
  );

  const alertCount = rows.filter((r) => (r.alerts || []).length > 0).length;
  book.drawKpiRow([
    { label: tr('Vaches'), value: fmtInt(d.counts?.cows ?? 0, lang) },
    { label: tr('Génisses'), value: fmtInt(d.counts?.heifers ?? 0, lang) },
    { label: tr('Veaux'), value: fmtInt(d.counts?.calves ?? 0, lang) },
    {
      label: tr('Avec alerte'),
      value: fmtInt(alertCount, lang),
      tone: alertCount > 0 ? 'danger' : 'ok',
    },
  ]);

  book.drawSectionTitle(kindLabel, tr('{n} ligne(s)', { n: rows.length }));

  const gt = getGT();
  const phaseMap = gt?.PHASE || {};
  const alertMap = gt?.ALERT || {};
  const fmtAlerts = (list?: string[]) =>
    (list && list.length ? list.map((a) => tr(alertMap[a] || a)).join(' · ') : '—');
  const fmtPhase = (p?: string) => (p ? tr(phaseMap[p] || p) : '—');

  if (kind === 'cow') {
    book.drawTable(
      [
        { header: tr('Numéro'), widthFrac: 1.1, align: 'start' },
        { header: tr('Race'), widthFrac: 1.3, align: 'start' },
        { header: tr('Lactation'), widthFrac: 0.9, align: 'end' },
        { header: tr('Jours depuis vêlage'), widthFrac: 1.2, align: 'end' },
        { header: tr('Statut'), widthFrac: 1.2, align: 'start' },
        { header: tr('IA'), widthFrac: 0.6, align: 'end' },
        { header: tr('Vêlage prévu'), widthFrac: 1.4, align: 'end' },
        { header: tr('Alertes'), widthFrac: 1.8, align: 'start' },
      ],
      rows.map((r) => ({
        cells: [
          { text: String(r.number), bold: true },
          { text: r.race || '—' },
          { text: fmtInt(r.lactation_no, lang) },
          { text: fmtInt(r.days_since_calving, lang) },
          { text: fmtPhase(r.phase) },
          { text: fmtInt(r.n_ia, lang) },
          { text: fmtDate(r.exp_calving, lang) },
          {
            text: fmtAlerts(r.alerts),
            tone: (r.alerts || []).length ? 'danger' : 'muted',
          },
        ],
      })),
    );
  } else if (kind === 'heifer') {
    book.drawTable(
      [
        { header: tr('Numéro'), widthFrac: 1.3, align: 'start' },
        { header: tr('Âge (mois)'), widthFrac: 1.1, align: 'end' },
        { header: tr('Statut'), widthFrac: 1.5, align: 'start' },
        { header: tr('IA'), widthFrac: 0.8, align: 'end' },
        { header: tr('Vêlage prévu'), widthFrac: 1.6, align: 'end' },
        { header: tr('Alertes'), widthFrac: 2.0, align: 'start' },
      ],
      rows.map((r) => ({
        cells: [
          { text: String(r.number), bold: true },
          { text: fmtNum(r.age_months, 1, lang) },
          { text: fmtPhase(r.phase) },
          { text: fmtInt(r.n_ia, lang) },
          { text: fmtDate(r.exp_calving, lang) },
          {
            text: fmtAlerts(r.alerts),
            tone: (r.alerts || []).length ? 'danger' : 'muted',
          },
        ],
      })),
    );
  } else {
    book.drawTable(
      [
        { header: tr('Numéro'), widthFrac: 1.2, align: 'start' },
        { header: tr('Sexe'), widthFrac: 0.9, align: 'start' },
        { header: tr('Mère'), widthFrac: 1.1, align: 'start' },
        { header: tr('Naissance'), widthFrac: 1.3, align: 'end' },
        { header: tr('Âge (mois)'), widthFrac: 1.0, align: 'end' },
        { header: tr('Sevrage prévu'), widthFrac: 1.3, align: 'end' },
        { header: tr('Alertes'), widthFrac: 1.7, align: 'start' },
      ],
      rows.map((r) => ({
        cells: [
          { text: String(r.number), bold: true },
          { text: r.sex ? tr(r.sex) : '—' },
          { text: r.mother || '—' },
          { text: fmtDate(r.birth, lang) },
          { text: fmtNum(r.age_months, 1, lang) },
          { text: fmtDate(r.weaning_date, lang) },
          {
            text: fmtAlerts(r.alerts),
            tone: (r.alerts || []).length ? 'danger' : 'muted',
          },
        ],
      })),
    );
  }

  return book;
}

export async function exportMilkReport(d: MilkPageData): Promise<void> {
  try {
    const book = buildMilkReportBook(d);
    await savePdf(`production_laitiere_${d.year}.pdf`, book);
  } catch (err) {
    getGT()?.toast?.(err instanceof Error ? err.message : tr("Impossible d'exporter le PDF."), {
      error: true,
    });
  }
}

export async function exportHerdReport(d: ReportsPageData): Promise<void> {
  try {
    const book = buildHerdReportBook(d);
    const start = d.report?.period?.start || todayIso();
    await savePdf(`rapport_troupeau_${d.period}_${start}.pdf`, book);
  } catch (err) {
    getGT()?.toast?.(err instanceof Error ? err.message : tr("Impossible d'exporter le PDF."), {
      error: true,
    });
  }
}

export async function exportHerdList(d: HerdPageData, ui?: HerdUiState): Promise<void> {
  try {
    const book = buildHerdListBook(d, ui);
    await savePdf(`troupeau_${d.kind || 'cow'}_${todayIso()}.pdf`, book);
  } catch (err) {
    getGT()?.toast?.(err instanceof Error ? err.message : tr("Impossible d'exporter le PDF."), {
      error: true,
    });
  }
}

if (typeof window !== 'undefined') {
  window.PdfExport = {
    exportMilkReport,
    exportHerdReport,
    exportHerdList,
  };
}
