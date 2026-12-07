# Post-move Inventory & DB Source Report — Consolidation 3.0

Date: 2026-11-30 · Database: `Data/animals_farm.db` · Frontend: `webui/static` (shared by desktop app and dev server)

Scope: consolidation of legacy animal/fodder storage (`#/fodder`, `fodder_*` tables) into the central **Warehouse & Inventory** (`#/warehouse`, `warehouse_items` / `warehouse_movements` / `species_feed_links`), per `plan.md`.

---

## 1. What is currently in Animal Storage (`#/fodder`)

The fodder page now keeps the **planning domain** (rations, stock/price reference, actuals, engine alerts, dry-matter self-sufficiency analysis). Stock quantities, prices, plots, suppliers and due dates have moved out. Since the 2026-12-01 Cows restructure, `#/fodder` is the « Stock des aliments » entry of the Cows sidebar and the two former redirect banners (Troupeau, Fournisseurs) are removed; ration optimization remains one click away at `#/ration`.

| UI section / tab | DB table(s) | Key columns | Rows / state |
|---|---|---|---|
| 1. Troupeau (cow groups & calves) — **UI now on the Herd page, « Planification » tab (`#/herd/plan`); the former fodder tab is removed** | `fodder_cow_groups`, `fodder_calves` | `group_type`/`lactation_phase`; `band`, `weight_kg` | 17 groups · 9 calves (**all rows intact — move was UI-only**) |
| 2. Rations (per-phase composition & cost) | `fodder_rations` | `phase_idx`, `feed_idx`, `kg_per_day` | 57 rows |
| 3. Stock et prix (feed catalog: unit, kg/unit, price, dry matter) | `fodder_feeds` | `idx`, `unit`, `kg_per_unit`, `price_per_kg`, `dry_matter_pct`, `stock_units` | 23 feeds · **`stock_units` = 0 on every row (migrated)** · 21/23 have `price_per_kg > 0` |
| 4. Surfaces fourragères — **UI moved to `#/forage` (Cultures fourragères); `#/fodder` tab removed and replaced by a banner** | `fodder_plots` | `id`, `label`, `crop_feed_idx`, `area_ha`, `harvest_date`, `yield_fresh_t_ha`, `storage_loss_pct`, `exported_to_warehouse`, `warehouse_item_id` | 3 plots · **all `exported_to_warehouse = 0`** (Nord 6.5 ha, Sud 4 ha, Est 7.5 ha) |
| 5. Fournisseurs et échéances (moved to the Warehouse page; former fodder tab removed) | `fodder_suppliers`, `fodder_supply_lines` | `payment_term_days`; `supplier_id`, `feed_idx`, `agreed_price_per_kg`, `delivered_units`, `delivery_date`, `paid_amount` | 3 suppliers · 5 lines |
| 6. Consommation réelle | `fodder_settings` + `fodder_feeds.actual_consumed_units` | `actual_period_start/end` | 1 settings row |
| Notifications & alertes | `fodder_dismissed_alerts` (engine alerts are computed, not stored) | `alert_key` | 0 rows |
| Autonomie fourragère en MS — **UI moved to `#/forage` (Cultures fourragères)** | computed by `fodder_engine` from `fodder_feeds` + `fodder_plots` | — | (live calculation, unchanged) |

Non-fodder legacy tables with small counts (other species / pre-migration): `cow_groups` (4), `calves` (5), `rations` (2) — kept as-is.

**Source of truth after the move:** the planner reads real stock and unit costs through the `DB.fodder_get_state()` overlay, which re-injects `warehouse_items.quantity` (batches `fodder-migration-<idx>`) as `stock_units` / `warehouse_stock_kg`, and `unit_cost` as `price_per_kg` when the warehouse price is known. No planning change runs on zeroed legacy stock.

## 2. What is currently in Warehouse & Inventory (`#/warehouse`)

| Section / feature | DB table(s) | State |
|---|---|---|
| **Inventaire** tab: items, batch, category, location, expiry, quantity, low-stock threshold, **unit cost (DA)** | `warehouse_items`, `warehouse_movements` | **18 items, 159,245 kg total** — every `batch_id` is `fodder-migration-<idx>`; 18 movements (`in` / `ref_type='migration'`); 18 `species_feed_links` (all `cows`) |
| **Parcelles fourragères** — moved to `#/forage` (Cultures fourragères): plot list, net fresh/DM tonnes, export status, « Exporter la récolte » / « Ajouter au stock ». The warehouse keeps the resulting stock only. | `fodder_plots` + export → `warehouse_items` (`fodder-plot-<id>`), `warehouse_movements` (`ref_type='plot_harvest'`), `species_feed_links` | 3 plots, none exported yet; export flow is idempotent (marker-based upsert, re-export without quantity = no-op, explicit quantity = top-up of the same item) |
| **Fournisseurs & échéances** tab (new): suppliers, supply lines, value/balance, **due date = delivery_date + payment_term_days** with status (Réglé / En retard / Échéance / À venir), « Livrer au stock » / « Payer » | `fodder_suppliers`, `fodder_supply_lines` + delivery → `warehouse_items` (`fodder-migration-<idx>` top-up), `warehouse_movements` (`ref_type='supplier_delivery'`) | 3 suppliers (15/30/45-day terms) · 5 lines; no recorded deliveries yet |
| Prices surfaced | `warehouse_items.unit_cost` | populated for all 18 migrated items (e.g. Paille 25 DA/kg, Ensilage Méteil 18 DA/kg, CMV 220 DA/kg); catalog prices propagate only when `unit_cost = 0` (explicit warehouse price always wins) |

Idempotency guarantees: batch markers (`fodder-migration-<idx>`, `fodder-plot-<id>`) + upsert semantics — re-running migrations or re-recording flows never duplicates items; `species_feed_links` enforces `UNIQUE(animal_type_code, warehouse_item_id)` with `ON CONFLICT DO NOTHING`.

## 3. Keep vs. Move recommendations

**KEEP in animal storage (`#/fodder`) — species-specific planning domain:**
- `fodder_settings` (planning period, lactation/calf targets) — **UI moved to the Herd page « Planification » tab (2026-11-30)**
- `fodder_cow_groups`, `fodder_calves` (herd structure) — **UI moved to the Herd page « Planification » tab (`#/herd/plan`); the former fodder « Troupeau » tab is removed; `fodder_rations` (per-phase feeding rules) stays on the fodder page**
- `fodder_feeds` **as catalog/reference data**: `unit`, `kg_per_unit`, `dry_matter_pct`, `price_per_kg` (reference price only — the operative price is the warehouse `unit_cost`)
- `fodder_dismissed_alerts` (per-user alert state)
- Dry-matter self-sufficiency analysis — **moved to `#/forage` (Cultures fourragères)**; it reads plot + warehouse stock and stays a live calculation.

**MOVED (done in this consolidation):**
- Stock quantities and unit costs → `warehouse_items` (+ movements); planner overlay in `fodder_get_state`.
- Plot management UI + harvest→stock flow → **`#/forage` (Cultures fourragères)**, then `warehouse_items` via `fodder-export`.
- Supplier & due-date UI, delivery→stock flow, payment tracking → warehouse « Fournisseurs & échéances » tab.
- Fodder page plot tab removed; a banner links to `#/forage`. Warehouse plot tab removed as well (the tab title no longer exists).

**Watch / future:**
- `crop_harvests` (0 rows, `exported_to_storage` column): the generic crop module's harvest table — keep there until real data appears; its export-to-warehouse flow (`export_harvest_to_storage`) is already wired.
- Legacy `cow_groups` / `calves` / `rations` (2–5 rows): if unused by other species, a future pass could merge them into the `fodder_*` names; do not delete while other species may still read them.
- When plots/suppliers get real usage in the live DB, verify the `fodder-plot-*` / `supplier_delivery` movements appear in the Inventaire movements table — the flows exist and are covered by `tests/test_warehouse_fodder_integration.py` (8 tests) and `tests/test_herd_plan_exposure.py` (8 tests, post-move herd-plan exposure & zero data loss; 35 tests green across the four fodder/warehouse suites).
