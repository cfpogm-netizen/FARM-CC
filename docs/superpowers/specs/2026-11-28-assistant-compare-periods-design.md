# Assistant: compare-periods intent (day/month comparisons)

## Intent & why
Arabic questions like "تقييم اليوم مقارنة بلامس / البارحة", "مقارنة اليوم بليوم السابق", "this month vs another month" currently fall back (19–23% confidence). The assistant should recognize them and answer with a real comparison.

## Goals / non-goals
- Goal: one new intent `compare_periods` (AR-first examples, FR/EN too) + handler `compare_periods` in `farm_actions.py` (ACTION_REGISTRY).
- Goal: handler extracts the two periods (today/yesterday/exact date; this month/last month/explicit month), compares milk (cow_milk), events count, alerts; returns localized reply + card + comparison table.
- Non-goal: no new neural training in this change (examples added to bot_knowledge.json; refit happens via existing dev flow).
- Anti-goal: no regex intent router.

## Approaches
Chosen: single `compare_periods` intent + slot extraction in the handler.
Rejected: per-phrasing intents (data-hungry); regex pre-router (retired pipeline).

## Builder's calls
- Period extraction: Arabic/FR/EN keywords (اليوم/البارحة/أمس/الأمس/الشهر الماضي/شهر X; today/yesterday/this month/last month/Month YYYY).
- Data: milk liters per day (SUM cow_milk), events count, active alerts (db.active_withdrawals).
- Output: reply text + `card` (title, summary, fields) + `tables[0]` (rows = metrics, columns = [metric, period A, period B, change]).

## Verification
Ask the three example questions in Arabic → non-fallback reply with card + table. `pytest` (farm_actions tests) + `node --check` unaffected.