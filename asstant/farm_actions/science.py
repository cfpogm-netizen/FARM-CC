"""Science benchmarks, farm evaluation and advisory handlers."""
from __future__ import annotations

import re
from datetime import date, timedelta
from statistics import mean
from typing import Any, Callable

from ._common import (
    L,
    _detect_lang,
    _html_table,
    _lbl,
    _render,
    _resolve_today,
)
from .health_reports import _assemble_report
from .profits import _profit_breakdown

def _default_science_benchmarks() -> dict[str, Any]:
    return {
        "lactation": {"acute_drop_pct": 15.0, "rolling_avg_days": 7, "acute_drop_window_days": 3, "dry_period_days": 60},
        "nutrition": {"concentrate_milk_ratio_min": 0.40, "concentrate_milk_ratio_max": 0.50, "sara_ratio_critical": 0.55, "cb_min_pct_dm": 17.0},
        "reproduction": {"vwp_days_min": 45, "vwp_days_max": 60, "open_days_warning": 100, "open_days_critical": 120, "open_day_cost_da": 350.0},
        "milk_quality": {"scc_healthy_max": 200000, "scc_warning_max": 400000, "scc_critical_min": 400000},
        "economics_algeria": {"reference_raw_milk_da": 50.0, "feed_cost_share_optimal_min_pct": 45.0, "feed_cost_share_optimal_max_pct": 55.0, "feed_cost_share_warning_pct": 60.0},
    }


def evaluate_farm_operations(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Comprehensive scientific audit across milk yield, quality, nutrition, repro, and IOFC."""
    lang = _detect_lang(context)
    db = context.get("db")
    if db is None:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}

    today = _resolve_today(context)
    cfg = db.settings()
    bm = context.get("benchmarks") or _default_science_benchmarks()
    lac_bm = bm.get("lactation") or {}
    nut_bm = bm.get("nutrition") or {}
    rep_bm = bm.get("reproduction") or {}
    mq_bm = bm.get("milk_quality") or {}
    ec_bm = bm.get("economics_algeria") or {}

    cows = db.rows("cows")
    heifers = db.rows("heifers")
    calves = db.rows("calves")
    if not cows and not db.rows("milk") and not db.rows("cow_milk"):
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}

    pregnant_cows = sum(1 for c in cows if c.get("iaf"))
    dry_cows = sum(1 for c in cows if c.get("dry_date") and (L._d(c, "dry_date") or today) <= today and not c.get("iaf"))

    bottlenecks: list[dict[str, Any]] = []
    actions_list: list[str] = []
    penalty = 0

    # 1. Milk curve & >15% acute drop check (last 3d vs prior 7d rolling)
    milk_rows = db.con.execute(
        "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk WHERE day <= ? ORDER BY day DESC LIMIT 10",
        (today.isoformat(),),
    ).fetchall()
    per_cow_series: list[float] = []
    for r in reversed(milk_rows):
        tot = float(r["delivered"] or 0) + float(r["calves_milk"] or 0) + float(r["self_milk"] or 0)
        lac = float(r["lactating"] or 0)
        if lac > 0 and tot > 0:
            per_cow_series.append(tot / lac)
        elif tot > 0 and cows:
            per_cow_series.append(tot / max(1, len(cows) - dry_cows))
    milk_drop_pct = 0.0
    avg_cow_milk = mean(per_cow_series[-3:]) if per_cow_series else 0.0
    baseline_milk = mean(per_cow_series[:-3] or per_cow_series) if per_cow_series else 0.0
    drop_limit = float(lac_bm.get("acute_drop_pct", 15.0))
    if baseline_milk > 0 and len(per_cow_series) >= 4:
        milk_drop_pct = max(0.0, (baseline_milk - avg_cow_milk) / baseline_milk * 100.0)
        if milk_drop_pct > drop_limit:
            penalty += 22
            bottlenecks.append({
                "severity": "critical",
                "pillar": "lactation",
                "title": _lbl("Acute milk yield drop", "Chute brutale de production laitière", "انخفاض حاد في إنتاج الحليب", lang),
                "detail": _lbl(
                    f"3d avg {avg_cow_milk:.1f} L/cow vs 7d baseline {baseline_milk:.1f} L (-{milk_drop_pct:.1f}% > {drop_limit:.0f}%).",
                    f"Moy. 3 j = {avg_cow_milk:.1f} L/vache contre {baseline_milk:.1f} L (-{milk_drop_pct:.1f}% > {drop_limit:.0f}%).",
                    f"متوسط 3 أيام = {avg_cow_milk:.1f} ل/بقرة مقابل {baseline_milk:.1f} ل (-{milk_drop_pct:.1f}% > {drop_limit:.0f}%).",
                    lang,
                ),
            })
            actions_list.append(_lbl(
                "Inspect depressed cows for mastitis (CMT), SARA acidosis, or THI heat stress.",
                "Contrôlez les vaches en baisse (test mammite CMT, acidose SARA, abreuvement).",
                "افحص الأبقار المتأثرة لالتهاب الضرع (CMT) أو الحماض الكرشي أو نقص الماء.",
                lang,
            ))

    # 2. Udder health, SCC & active milk withdrawals
    withdrawals = db.active_withdrawals(today)
    scc_rows = db.con.execute(
        "SELECT cow_number, somatic_cell_count, day FROM cow_milk WHERE somatic_cell_count IS NOT NULL ORDER BY day DESC LIMIT 30"
    ).fetchall()
    scc_warn = float(mq_bm.get("scc_warning_max", 200000))
    scc_crit = float(mq_bm.get("scc_critical_min", 400000))
    high_scc = [r for r in scc_rows if float(r["somatic_cell_count"] or 0) > scc_warn]
    crit_scc = [r for r in high_scc if float(r["somatic_cell_count"] or 0) >= scc_crit]
    if crit_scc:
        penalty += 20
        top_scc = max(float(r["somatic_cell_count"] or 0) for r in crit_scc)
        bottlenecks.append({
            "severity": "critical",
            "pillar": "milk_quality",
            "title": _lbl("Critical SCC / Mastitis risk", "Cellules somatiques critiques (Mammite)", "خلايا جسدية حرجة (التهاب الضرع)", lang),
            "detail": _lbl(
                f"{len(crit_scc)} record(s) >= {int(scc_crit):,}/mL (peak {int(top_scc):,}/mL).",
                f"{len(crit_scc)} relevé(s) >= {int(scc_crit):,}/mL (pic {int(top_scc):,}/mL).",
                f"{len(crit_scc)} قياس >= {int(scc_crit):,}/مل (الذروة {int(top_scc):,}/مل).",
                lang,
            ),
        })
        actions_list.append(_lbl(
            "Isolate high-SCC cows at milking tail and verify post-dipping hygiene.",
            "Traire les vaches à fort CCS en dernier et renforcer le post-trempage.",
            "احلب الأبقار مرتفعة الخلايا أخيرًا وشدّد التغطيس بعد الحلب.",
            lang,
        ))
    elif high_scc or withdrawals:
        penalty += 8
        bottlenecks.append({
            "severity": "warning",
            "pillar": "milk_quality",
            "title": _lbl("Udder vigilance / active withdrawals", "Vigilance qualité lait & délais d'attente", "مراقبة جودة الحليب وفترة الانتظار", lang),
            "detail": _lbl(
                f"{len(withdrawals)} active withdrawal(s), {len(high_scc)} elevated SCC (>200k).",
                f"{len(withdrawals)} délai(s) d'attente actif(s), {len(high_scc)} CCS > 200 000/mL.",
                f"{len(withdrawals)} فترة انتظار جارية، {len(high_scc)} حالة خلايا > 200,000/مل.",
                lang,
            ),
        })

    # 3. Nutrition & concentrate-to-milk ratio (SARA check)
    feeds = db.rows("feeds")
    active_feeds = [f for f in feeds if float(f.get("qty") or 0) > 0]
    conc_kg = sum(float(f.get("qty") or 0) for f in active_feeds if str(f.get("category") or "").lower() == "concentrate")
    dm_total = sum(float(f.get("qty") or 0) * float(f.get("ms") or 0) / 100.0 for f in active_feeds)
    cb_dm = sum((float(f.get("qty") or 0) * float(f.get("ms") or 0) / 100.0) * (float(f.get("cb") or 0) / 100.0) for f in active_feeds)
    cb_pct = (cb_dm / dm_total * 100.0) if dm_total > 0 else 0.0
    conc_milk_ratio = (conc_kg / avg_cow_milk) if (conc_kg > 0 and avg_cow_milk > 0) else 0.0
    sara_crit = float(nut_bm.get("sara_ratio_critical", 0.55))
    cb_min = float(nut_bm.get("cb_min_pct_dm", 17.0))
    if conc_milk_ratio > sara_crit:
        penalty += 18
        bottlenecks.append({
            "severity": "critical",
            "pillar": "nutrition",
            "title": _lbl("SARA acidosis risk (high concentrate/milk)", "Risque d'acidose SARA (ratio concentré/lait)", "خطر الحماض الكرشي (ارتفاع نسبة المركز)", lang),
            "detail": _lbl(
                f"{conc_milk_ratio:.2f} kg concentrate/L milk (> {sara_crit:.2f} kg/L limit), crude fiber {cb_pct:.1f}% DM.",
                f"Ratio concentré/lait = {conc_milk_ratio:.2f} kg/L (> {sara_crit:.2f}), cellulose brute {cb_pct:.1f}% MS.",
                f"نسبة المركز/الحليب = {conc_milk_ratio:.2f} كغ/ل (> {sara_crit:.2f})، الألياف {cb_pct:.1f}% م.ج.",
                lang,
            ),
        })
        actions_list.append(_lbl(
            "Split concentrate meals, add long hay (>=17% CF DM) and 150-200 g sodium bicarbonate.",
            "Fractionnez les concentrés, remontez le foin long (>=17% CB) et ajoutez 150-200 g de bicarbonate.",
            "قسّم المركزات وارفع الدريس الخشن (>=17% ألياف) وأضف 150-200 غ بيكربونات الصوديوم.",
            lang,
        ))
    elif active_feeds and dm_total > 0 and cb_pct < cb_min:
        penalty += 10
        bottlenecks.append({
            "severity": "warning",
            "pillar": "nutrition",
            "title": _lbl("Low structural fiber (<17% CF DM)", "Déficit en fibres (<17% CB/MS)", "نقص الألياف الهيكلية (<17%)", lang),
            "detail": _lbl(
                f"Current ration fiber is {cb_pct:.1f}% DM (target >= {cb_min:.0f}%).",
                f"Cellulose brute actuelle : {cb_pct:.1f}% MS (seuil >= {cb_min:.0f}%).",
                f"نسبة الألياف الحالية {cb_pct:.1f}% (الحد الأدنى >= {cb_min:.0f}%).",
                lang,
            ),
        })

    # 4. Reproduction: open days > 100 / 120 + economic loss
    open_warn = int(rep_bm.get("open_days_warning", 100))
    open_crit = int(rep_bm.get("open_days_critical", 120))
    open_cost = float(rep_bm.get("open_day_cost_da", 350.0))
    long_open: list[tuple[str, int]] = []
    for c in cows:
        if c.get("iaf"):
            continue
        lc = L._d(c, "last_calving")
        if lc is None:
            continue
        dim = (today - lc).days
        if dim > open_warn:
            long_open.append((str(c.get("number") or c["id"]), dim))
    extra_days = sum(max(0, d - open_warn) for _, d in long_open)
    repro_loss_da = round(extra_days * open_cost, 0)
    crit_open = [x for x in long_open if x[1] > open_crit]
    if crit_open:
        penalty += 15
        bottlenecks.append({
            "severity": "critical" if len(crit_open) >= 2 else "warning",
            "pillar": "reproduction",
            "title": _lbl("Extended open days (>100–120 d)", "Jours ouverts excessifs (>100–120 j)", "تجاوز الأيام المفتوحة (>100–120 يومًا)", lang),
            "detail": _lbl(
                f"{len(long_open)} open cow(s) >{open_warn}d (loss ~{int(repro_loss_da):,} DA).",
                f"{len(long_open)} vache(s) > {open_warn} j ouverts (manque à gagner ~{int(repro_loss_da):,} DA).",
                f"{len(long_open)} بقرة تجاوزت {open_warn} يومًا مفتوحًا (خسارة ~{int(repro_loss_da):,} دج).",
                lang,
            ),
        })
        actions_list.append(_lbl(
            "Check cows >100 DIM for silent heat/anestrus and schedule veterinary/AI intervention.",
            "Examinez les vaches >100 DEL (anoestrus/chaleurs silencieuses) et programmez l'IA.",
            "افحص الأبقار المتجاوزة 100 يوم (ضعف الشبق) وبرمج الفحص البيطري والتلقيح.",
            lang,
        ))
    elif long_open:
        penalty += 8
        bottlenecks.append({
            "severity": "warning",
            "pillar": "reproduction",
            "title": _lbl("Open days approaching critical zone", "Jours ouverts > 100 j à surveiller", "أيام مفتوحة > 100 يوم للمتابعة", lang),
            "detail": _lbl(
                f"{len(long_open)} cow(s) between {open_warn} and {open_crit} open days (~{int(repro_loss_da):,} DA).",
                f"{len(long_open)} vache(s) entre {open_warn} et {open_crit} j (~{int(repro_loss_da):,} DA).",
                f"{len(long_open)} بقرة بين {open_warn} و{open_crit} يومًا (~{int(repro_loss_da):,} دج).",
                lang,
            ),
        })

    # 5. Economics (30-day IOFC & feed cost share % of revenue)
    start_30 = today - timedelta(days=29)
    bd = _profit_breakdown(db, start_30, today)
    rev = float(bd["revenue"])
    feed_cost = float(bd["feed_cost"])
    iofc = round(rev - feed_cost, 2)
    feed_share_rev = (feed_cost / rev * 100.0) if rev > 0 else float(bd["feed_share_pct"])
    warn_share = float(ec_bm.get("feed_cost_share_warning_pct", 60.0))
    if rev > 0 and iofc < 0:
        penalty += 20
        bottlenecks.append({
            "severity": "critical",
            "pillar": "economics",
            "title": _lbl("Negative 30d IOFC margin", "Marge IOFC (30 j) négative", "هامش العلف IOFC (30 يومًا) سلبي", lang),
            "detail": _lbl(
                f"Revenue {rev:,.0f} DA vs feed cost {feed_cost:,.0f} DA (IOFC {iofc:,.0f} DA).",
                f"Recettes lait {rev:,.0f} DA vs alimentation {feed_cost:,.0f} DA (IOFC {iofc:,.0f} DA).",
                f"مداخيل الحليب {rev:,.0f} دج مقابل العلف {feed_cost:,.0f} دج (IOFC {iofc:,.0f} دج).",
                lang,
            ),
        })
        actions_list.append(_lbl(
            "Verify dairy center payments/ONIL bonus (14 DA/L) and reformulate least-cost ration.",
            "Vérifiez les paiements laiterie/prime ONIL (14 DA/L) et recalculez la ration moindre coût.",
            "راجع مدفوعات الملبنة ومنحة ONIL (14 دج/ل) وأعد ضبط الحصة الأقل تكلفة.",
            lang,
        ))
    elif (rev > 0 or feed_cost > 0) and feed_share_rev > warn_share:
        penalty += 12
        bottlenecks.append({
            "severity": "warning",
            "pillar": "economics",
            "title": _lbl("Feed cost share > 60%", "Part alimentation élevée (> 60%)", "ارتفاع حصة التغذية (> 60%)", lang),
            "detail": _lbl(
                f"Feed absorbs {feed_share_rev:.1f}% (healthy target 45–55%).",
                f"L'alimentation représente {feed_share_rev:.1f}% (cible optimale 45–55%).",
                f"تمثل التغذية {feed_share_rev:.1f}% (المعيار الأمثل 45–55%).",
                lang,
            ),
        })

    milk_price = float(cfg.get("milk_price") or 0)
    ref_price = float(ec_bm.get("reference_raw_milk_da", 50.0))
    if 0 < milk_price < ref_price - 5:
        actions_list.append(_lbl(
            f"Recorded milk price ({milk_price:.0f} DA/L) is below ONIL ~50 DA/L reference; verify tripartite 14 DA/L subsidy.",
            f"Prix lait saisi ({milk_price:.0f} DA/L) inférieur à la référence ONIL (~50 DA/L) : vérifiez l'inclusion de la prime 14 DA/L.",
            f"سعر الحليب المسجل ({milk_price:.0f} دج/ل) أقل من المرجع ONIL (~50 دج/ل): تحقق من منحة 14 دج/ل.",
            lang,
        ))

    if not actions_list:
        actions_list.append(_lbl(
            "Keep daily milk logs, body weights, and 60-day dry-off transitions up to date.",
            "Maintenez le suivi quotidien du lait, les pesées veaux en NURSRIE et le tarissement à -60 j.",
            "حافظ على تسجيل الحليب يوميًا وأوزان العجول في NURSRIE والتجفيف قبل 60 يومًا.",
            lang,
        ))

    crit_count = sum(1 for b in bottlenecks if b["severity"] == "critical")
    warn_count = sum(1 for b in bottlenecks if b["severity"] == "warning")
    score = max(0, min(100, 100 - penalty))
    status = "critical" if crit_count > 0 else ("warning" if warn_count > 0 else "good")

    pillar_rows = [
        {
            "pillar_icon": "🥛",
            "pillar_name": _lbl("Milk Curve (3d vs 7d)", "Courbe lait (3 j / 7 j)", "منحنى الحليب (3 مقابل 7 أيام)", lang),
            "pillar_summary": _lbl(
                f"{avg_cow_milk:.1f} L/cow/d (drop {milk_drop_pct:.1f}%)" if avg_cow_milk else "No daily milk log",
                f"{avg_cow_milk:.1f} L/vache/j (variation -{milk_drop_pct:.1f}%)" if avg_cow_milk else "Aucun relevé laitier",
                f"{avg_cow_milk:.1f} ل/بقرة/يوم (تغير -{milk_drop_pct:.1f}%)" if avg_cow_milk else "لا قراءات حليب",
                lang,
            ),
        },
        {
            "pillar_icon": "🧪",
            "pillar_name": _lbl("Udder Quality & SCC", "Qualité & Cellules CCS", "الجودة والخلايا الجسدية", lang),
            "pillar_summary": _lbl(
                f"{len(withdrawals)} active withdrawal(s), {len(high_scc)} SCC > 200k",
                f"{len(withdrawals)} délai(s) actif(s), {len(high_scc)} CCS > 200 000",
                f"{len(withdrawals)} فترة انتظار، {len(high_scc)} خلايا > 200 ألف",
                lang,
            ),
        },
        {
            "pillar_icon": "🌾",
            "pillar_name": _lbl("Nutrition (INRA / SARA)", "Ration (INRA / SARA)", "التغذية (INRA / SARA)", lang),
            "pillar_summary": (
                _lbl(
                    f"Conc/Milk {conc_milk_ratio:.2f} kg/L · CF {cb_pct:.1f}% DM",
                    f"Concentré/Lait {conc_milk_ratio:.2f} kg/L · CB {cb_pct:.1f}% MS",
                    f"المركز/الحليب {conc_milk_ratio:.2f} كغ/ل · الألياف {cb_pct:.1f}%",
                    lang,
                )
                if active_feeds
                else _lbl("No active ration configured", "Aucune ration active", "لا توجد حصة مفعّلة", lang)
            ),
        },
        {
            "pillar_icon": "🧬",
            "pillar_name": _lbl("Reproduction", "Reproduction", "التكاثر", lang),
            "pillar_summary": _lbl(
                f"{len(long_open)} cow(s) > {open_warn} open days (~{int(repro_loss_da):,} DA)",
                f"{len(long_open)} vache(s) > {open_warn} j ouverts (~{int(repro_loss_da):,} DA)",
                f"{len(long_open)} بقرة > {open_warn} يومًا مفتوحًا (~{int(repro_loss_da):,} دج)",
                lang,
            ),
        },
        {
            "pillar_icon": "💰",
            "pillar_name": _lbl("Economics (30d IOFC)", "Économie (IOFC 30 j)", "الاقتصاد (IOFC 30 يومًا)", lang),
            "pillar_summary": _lbl(
                f"IOFC {iofc:,.0f} DA · Feed share {feed_share_rev:.1f}%",
                f"IOFC {iofc:,.0f} DA · Part aliments {feed_share_rev:.1f}%",
                f"IOFC {iofc:,.0f} دج · حصة العلف {feed_share_rev:.1f}%",
                lang,
            ),
        },
    ]

    bottleneck_rows = [
        {
            "severity_icon": "🚨" if b["severity"] == "critical" else "⚠️",
            "title": b["title"],
            "detail": b["detail"],
        }
        for b in bottlenecks
    ]
    action_rows = [{"action_text": a} for a in actions_list]

    report_md = str(context.get("report_md") or "")
    base_values = {
        "date": today.isoformat(),
        "total_cows": len(cows),
        "pregnant_cows": pregnant_cows,
        "dry_cows": dry_cows,
        "heifers_count": len(heifers),
        "calves_count": len(calves),
        "health_score": score,
        "warning_count": warn_count,
        "critical_count": crit_count,
    }
    report = (
        _assemble_report(
            report_md,
            base_values,
            status_block=f"status_{status}",
            row_items={"pillar_row": pillar_rows, "bottleneck_row": bottleneck_rows, "action_row": action_rows},
            alerts=[],
        )
        if report_md
        else "\n".join(f"{p['pillar_icon']} {p['pillar_name']}: {p['pillar_summary']}" for p in pillar_rows)
    )

    headline = (
        bottlenecks[0]["title"]
        if bottlenecks
        else _lbl("All 5 dairy pillars aligned with FAO/INRA/ITElv targets.", "Les 5 piliers sont alignés sur les repères FAO/INRA/ITElv.", "المحاور الخمسة مطابقة لمعايير FAO/INRA/ITElv.", lang)
    )
    reply = _render(intent_meta, "ok", lang, {"date": today.isoformat(), "health_score": score, "headline": headline})
    if bottlenecks:
        reply = reply + "\n" + "\n".join(f"{'🚨' if b['severity'] == 'critical' else '⚠️'} {b['title']} — {b['detail']}" for b in bottlenecks[:4])
    else:
        reply = reply + "\n" + "\n".join(f"{p['pillar_icon']} {p['pillar_name']} : {p['pillar_summary']}" for p in pillar_rows[:3])

    card = {
        "badge": _lbl("Scientific Farm Audit", "Audit Scientifique (FAO / INRA / ITElv)", "التقييم العلمي (FAO / INRA / ITElv)", lang),
        "title": _lbl(f"Farm Health Score: {score}/100", f"Score global de l'exploitation : {score}/100", f"مؤشر أداء المزرعة: {score}/100", lang),
        "subtitle": headline,
        "fields": [
            {"label": p["pillar_name"], "value": p["pillar_summary"]}
            for p in pillar_rows[:4]
        ],
        "steps": actions_list[:4],
        "footer": _lbl("Sources: FAO, INRA/INRAE, ONIL, MADR, BADR, ITElv", "Sources : FAO, INRA/INRAE, ONIL, MADR, BADR, ITElv", "المصادر: FAO، INRA/INRAE، ONIL، MADR، BADR، ITElv", lang),
    }

    print_rows = [[p["pillar_name"], p["pillar_summary"]] for p in pillar_rows]
    data = {
        "status": "ok",
        "report_status": status,
        "health_score": score,
        "critical_count": crit_count,
        "warning_count": warn_count,
        "bottlenecks": bottlenecks,
        "pillars": pillar_rows,
        "kpis": {
            "avg_cow_milk": round(avg_cow_milk, 2),
            "milk_drop_pct": round(milk_drop_pct, 1),
            "concentrate_milk_ratio": round(conc_milk_ratio, 2),
            "cb_pct_dm": round(cb_pct, 1),
            "open_days_over_100": len(long_open),
            "repro_loss_da": repro_loss_da,
            "iofc_30d_da": iofc,
            "feed_share_pct": round(feed_share_rev, 1),
        },
        "report": report,
        "card": card,
        "print_doc": {
            "title": _lbl("Scientific Farm Audit Report", "Audit scientifique de la ferme", "تقرير التقييم العلمي للمزرعة", lang),
            "subtitle": f"{today.isoformat()} · Score {score}/100",
            "body_html": _html_table(
                [_lbl("Pillar", "Pilier", "المحور", lang), _lbl("Diagnostic", "Diagnostic", "التشخيص", lang)],
                print_rows,
                "—",
            ),
            "landscape": False,
        },
        "quick_actions": [
            {"label": _lbl("Print Audit", "Imprimer l'audit", "طباعة التقييم", lang), "kind": "print", "primary": True},
            {"label": _lbl("Open Alerts", "Ouvrir Alertes", "فتح التنبيهات", lang), "kind": "nav", "target": "#/alerts"},
            {"label": _lbl("Open Rationing", "Ouvrir Rationnement", "فتح الحصص", lang), "kind": "nav", "target": "#/ration"},
        ],
    }
    return reply, data


def science_advisory(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Return the closest FAO/INRA/ONIL/ITElv scientific advisory card."""
    lang = _detect_lang(context)
    card_data = context.get("matched_card")
    similarity = float(context.get("matched_similarity") or 0.0)

    if not isinstance(card_data, dict):
        cards = context.get("knowledge_cards") or []
        msg = str(context.get("message") or "").lower()
        best_card = None
        best_score = -1.0
        for c in cards:
            c_lang = str(c.get("lang") or "")
            score = 0.2 if c_lang == lang else 0.0
            for kw in c.get("keywords") or []:
                kw_l = str(kw).lower()
                if kw_l and kw_l in msg:
                    score += 1.0
            for tok in re.findall(r"[\w؀-ۿ]{3,}", str(c.get("title") or "").lower()):
                if tok in msg:
                    score += 0.35
            if score > best_score:
                best_score = score
                best_card = c
        card_data = best_card
        similarity = min(0.95, max(0.0, best_score / 3.0)) if best_card else 0.0

    if not isinstance(card_data, dict):
        return _render(intent_meta, "no_match", lang, {}), {"status": "no_match"}

    cat = str(card_data.get("category") or "science")
    cat_labels = {
        "cattle_management": _lbl("Cattle Management", "Conduite du Troupeau", "تسيير القطيع", lang),
        "milk_quality": _lbl("Milk Quality", "Qualité du Lait", "جودة الحليب", lang),
        "nutrition_rationing": _lbl("Nutrition & INRA Rationing", "Nutrition & Rationnement INRA", "التغذية ونظام INRA", lang),
        "farm_economics": _lbl("Farm Economics & IOFC", "Économie & IOFC", "اقتصاد المزرعة وIOFC", lang),
        "algeria_dairy_system": _lbl("Algeria Dairy System", "Filière Lait Algérie", "شعبة الحليب بالجزائر", lang),
    }
    badge = cat_labels.get(cat, _lbl("Scientific Advisory", "Conseil Scientifique", "الاستشارة العلمية", lang))
    title = str(card_data.get("title") or "")
    principle = str(card_data.get("scientific_principle") or "")
    advice = str(card_data.get("practical_advice") or "")
    dz = str(card_data.get("algeria_context") or "")
    source = str(card_data.get("source_reference") or "FAO / INRA / ITElv")

    reply = _render(
        intent_meta,
        "ok",
        lang,
        {
            "title": title,
            "scientific_principle": principle,
            "practical_advice": advice,
            "algeria_context": dz,
            "source_reference": source,
        },
    )
    if not reply or reply == "—":
        reply = f"{title}\n• {principle}\n• {advice}\n• {dz}"

    nav_by_cat = {
        "cattle_management": "#/herd",
        "milk_quality": "#/health",
        "nutrition_rationing": "#/ration",
        "farm_economics": "#/costs",
        "algeria_dairy_system": "#/alerts",
    }
    ui_card = {
        "badge": badge,
        "title": title,
        "subtitle": source,
        "summary": principle,
        "fields": [
            {"label": _lbl("Practical Action", "Conduite pratique", "التطبيق العملي", lang), "value": advice},
            {"label": _lbl("Algeria Context", "Contexte Algérie", "السياق الجزائري", lang), "value": dz},
        ],
        "footer": f"Source : {source}" if lang == "fr" else (f"المصدر: {source}" if lang == "ar" else f"Source: {source}"),
    }
    data = {
        "status": "ok",
        "card_id": str(card_data.get("card_id") or ""),
        "topic_id": str(card_data.get("topic_id") or ""),
        "category": cat,
        "similarity": round(similarity, 4),
        "card": ui_card,
        "quick_actions": [
            {
                "label": _lbl("Evaluate my farm", "Évaluer ma ferme", "تقييم مزرعتي", lang),
                "kind": "ask",
                "target": _lbl("evaluate my farm", "évalue ma ferme", "قيّم مزرعتي", lang),
                "primary": True,
            },
            {
                "label": _lbl("Open Module", "Ouvrir le module", "فتح القسم", lang),
                "kind": "nav",
                "target": nav_by_cat.get(cat, "#/dashboard"),
            },
        ],
    }
    return reply, data
