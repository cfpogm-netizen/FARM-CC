# Phone app: deck sizing + chart/table fullscreen & rotate

## Intent & why
On the phone (`/phone`, the same webui served on a small screen), an assistant answer with 2+ cards should behave like the server deck — one card visible, swipe for the next — but the deck currently sizes to the tallest card, leaving a large empty gap on a small screen. Also, charts/tables are small inline SVGs with no way to see them big; the user wants to tap a chart or table to view it fullscreen, rotate it (the chart/table, not the phone), and close it.

## Goals / non-goals
- Goal: on phone (width ≤ 840px), deck height = top card only; swipe unchanged.
- Goal: tap chart/table on phone → fullscreen overlay with ✕ close and ↻ rotate (90° steps).
- Goal: charts get a visible expand affordance; tables tap-to-expand.
- Non-goal: no device-orientation/phone rotation logic.
- Non-goal: server (>840px) deck behavior unchanged.
- Anti-goal: no empty gap under the top card on phone.

## Approaches
Chosen: in-page overlay viewer (CSS/JS in the shared webui).
Rejected: CSS-only deck fix (gap is structural — tallest card sets height); native Fullscreen API (unreliable in the phone WebView).

## Implementation (builder's call on details)
- CSS: `@media (max-width: 840px)` — `.gt-deck-slide[data-depth="1..3"] { height: 0; }`; `.gt-asst-chart { cursor: zoom-in; }`; overlay styles (`.gt-fs-*`), rotated state class.
- JS: `openChartFullscreen(spec)` / `openTableFullscreen(tbl)` overlay (close ✕, rotate ↻, re-render at larger dims, rotate via CSS class); tap handlers on `.gt-asst-chart` and `.gt-asst-table` (phone only); close on ✕ / backdrop / Esc.
- All new UI strings via `t()` with FR/AR.

## Verification
Phone-width run: ask a 2-card question → no gap, swipe works; tap chart → fullscreen, rotate, close; tap table → same. Server width unchanged. `node --check` + `pytest tests_web`.