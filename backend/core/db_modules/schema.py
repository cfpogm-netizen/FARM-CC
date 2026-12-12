"""Schéma SQLite de base, liste des tables autorisées et constantes héritées."""
from __future__ import annotations

SCHEMA = """
CREATE TABLE IF NOT EXISTS cows(
  id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT NOT NULL, race TEXT, lactation_no INTEGER,
  prev_calving TEXT, last_calving TEXT, heat1 TEXT,
  ia1 TEXT, ia2 TEXT, ia3 TEXT, ia4 TEXT, ia5 TEXT, ia6 TEXT, ia7 TEXT,
  iaf TEXT, dry_date TEXT, notes TEXT, photo_path TEXT);
CREATE TABLE IF NOT EXISTS heifers(
  id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT NOT NULL, birth TEXT,
  ia1 TEXT, ia2 TEXT, ia3 TEXT, ia4 TEXT, ia5 TEXT, iaf TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS calves(
  id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT NOT NULL, sex TEXT, mother TEXT, birth TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS milk(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL UNIQUE, lactating REAL, delivered REAL,
  calves_count REAL, calves_milk REAL, self_milk REAL);
CREATE TABLE IF NOT EXISTS feeds(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, ms REAL, uel REAL, ufl REAL, pdin REAL,
  pdie REAL, p REAL, ca REAL, cb REAL, price REAL, qty REAL DEFAULT 0, analysis_date TEXT);
CREATE TABLE IF NOT EXISTS cow_groups(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, weight REAL, milk_target REAL,
  intake_min REAL, intake_max REAL, physio_state TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS cow_milk(
  id INTEGER PRIMARY KEY AUTOINCREMENT, cow_number TEXT NOT NULL, day TEXT NOT NULL, liters REAL NOT NULL,
  fat REAL, protein REAL, somatic_cell_count REAL,
  UNIQUE(cow_number, day));
CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL UNIQUE, created TEXT NOT NULL,
  category TEXT, severity TEXT, title TEXT, message TEXT, is_read INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS alerts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL,
  animal_id INTEGER,
  message_ar TEXT NOT NULL,
  severity TEXT NOT NULL DEFAULT 'info',
  due_date TEXT,
  status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CHECK(status IN ('open', 'done', 'dismissed')),
  CHECK(severity IN ('info', 'warning', 'critical'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_alerts_open_dedupe
  ON alerts(type, animal_id, message_ar, status)
  WHERE status = 'open';
CREATE TABLE IF NOT EXISTS growth_targets(
  category TEXT PRIMARY KEY,
  min_gmq REAL NOT NULL,
  target_end_weight_kg REAL NOT NULL,
  notes TEXT
);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, animal_type TEXT NOT NULL, animal_id INTEGER NOT NULL,
  event_type TEXT NOT NULL, event_date TEXT NOT NULL, details TEXT, user TEXT, legacy_field TEXT,
  withdrawal_until TEXT, somatic_cell_count REAL,
  sire TEXT, straw_serial TEXT, straw_type TEXT, inseminator TEXT, result TEXT, calving_ease TEXT, calf_sex TEXT, calf_weight REAL,
  linked_calf_id INTEGER,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(animal_type, animal_id, legacy_field));
CREATE INDEX IF NOT EXISTS idx_events_animal_date ON events(animal_type, animal_id, event_date, id);
CREATE TABLE IF NOT EXISTS health_campaigns(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, campaign_type TEXT NOT NULL,
  campaign_date TEXT NOT NULL, details TEXT);
CREATE TABLE IF NOT EXISTS transactions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, category TEXT NOT NULL,
  amount REAL NOT NULL, cow_number TEXT, description TEXT, animal_type TEXT, animal_id INTEGER);
CREATE TABLE IF NOT EXISTS weights(
  id INTEGER PRIMARY KEY AUTOINCREMENT, animal_type TEXT NOT NULL, animal_id INTEGER NOT NULL,
  day TEXT NOT NULL, weight REAL NOT NULL, details TEXT,
  UNIQUE(animal_type,animal_id,day));
CREATE TABLE IF NOT EXISTS care_tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, animal_type TEXT NOT NULL, animal_id INTEGER NOT NULL,
  title TEXT NOT NULL, due_date TEXT NOT NULL, completed INTEGER NOT NULL DEFAULT 0, details TEXT);
CREATE TABLE IF NOT EXISTS app_users(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, role TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT, table_name TEXT NOT NULL, row_id INTEGER NOT NULL,
  action TEXT NOT NULL, before_json TEXT, after_json TEXT, user TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, undone INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS milk_center_payments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, liters REAL NOT NULL,
  price_per_liter REAL NOT NULL, amount_paid REAL NOT NULL DEFAULT 0, details TEXT);
CREATE TABLE IF NOT EXISTS animals(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  number TEXT NOT NULL UNIQUE,
  dam_id INTEGER,
  sire_id INTEGER,
  sire_or_semen TEXT,
  birth_date TEXT,
  sex TEXT,
  status TEXT,
  current_category_code TEXT,
  current_pen_id INTEGER,
  FOREIGN KEY(dam_id) REFERENCES animals(id));
CREATE TABLE IF NOT EXISTS categories(
  code TEXT PRIMARY KEY,
  name_ar TEXT,
  start_rule TEXT,
  end_rule TEXT,
  type TEXT CHECK(type IN ('age', 'event'))
);
CREATE TABLE IF NOT EXISTS pens(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  name TEXT,
  category_code TEXT,
  capacity INTEGER,
  status TEXT DEFAULT 'available'
);
CREATE TABLE IF NOT EXISTS pen_movements(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_id INTEGER NOT NULL,
  from_pen_id INTEGER,
  to_pen_id INTEGER,
  date TEXT NOT NULL,
  reason TEXT
);
CREATE TABLE IF NOT EXISTS repro_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_id INTEGER NOT NULL,
  event_type TEXT NOT NULL,
  date TEXT NOT NULL,
  sire_or_semen TEXT,
  inseminator TEXT,
  result TEXT,
  notes TEXT
);
CREATE TABLE IF NOT EXISTS milk_records(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_id INTEGER NOT NULL,
  date TEXT NOT NULL,
  kg REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS costs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL,
  category TEXT NOT NULL,
  amount REAL NOT NULL,
  animal_group_code TEXT,
  notes TEXT
);
CREATE TABLE IF NOT EXISTS rations(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  group_name TEXT,
  physio_state TEXT,
  date TEXT NOT NULL,
  notes TEXT
);
CREATE TABLE IF NOT EXISTS ration_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ration_id INTEGER NOT NULL,
  feed_id INTEGER NOT NULL,
  kg_as_fed REAL NOT NULL,
  FOREIGN KEY(ration_id) REFERENCES rations(id)
);
CREATE TABLE IF NOT EXISTS inra_requirements(
  key_name TEXT PRIMARY KEY,
  value_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL,
  period_start TEXT,
  period_end TEXT,
  payload_json TEXT
);
CREATE TABLE IF NOT EXISTS category_history(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_id INTEGER NOT NULL,
  from_code TEXT,
  to_code TEXT,
  date TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_repro_events_animal_date ON repro_events(animal_id, date);
CREATE INDEX IF NOT EXISTS idx_pen_movements_animal_date ON pen_movements(animal_id, date);
CREATE TABLE IF NOT EXISTS effectif_monthly(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  month TEXT NOT NULL,
  category TEXT NOT NULL,
  head_count INTEGER NOT NULL DEFAULT 0,
  notes TEXT,
  UNIQUE(month, category)
);
CREATE INDEX IF NOT EXISTS idx_effectif_monthly_month ON effectif_monthly(month, category);
CREATE TABLE IF NOT EXISTS expected_births(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL,
  number_of_births INTEGER NOT NULL DEFAULT 0,
  notes TEXT,
  UNIQUE(date)
);
CREATE INDEX IF NOT EXISTS idx_expected_births_date ON expected_births(date);
CREATE TABLE IF NOT EXISTS agricultural_plans(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_name TEXT NOT NULL,
  plot_number TEXT NOT NULL,
  coordinates TEXT NOT NULL,
  boundary_coords TEXT,
  map_url TEXT,
  area_ha REAL NOT NULL,
  season TEXT NOT NULL,
  current_status TEXT NOT NULL,
  target_crop TEXT NOT NULL,
  previous_crop TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_agricultural_plans_plot ON agricultural_plans(plot_number);
"""


TABLES = {"cows", "heifers", "calves", "milk", "feeds", "cow_groups", "cow_milk", "notifications", "events",
          "health_campaigns", "transactions", "weights", "care_tasks", "app_users", "audit_log",
          "milk_center_payments", "animals", "categories", "pens", "pen_movements", "repro_events",
          "milk_records", "costs", "rations", "ration_items", "inra_requirements", "reports",
          "category_history", "alerts", "alert_history", "growth_targets",
          "effectif_monthly", "expected_births",
          "mobile_clients", "mobile_pairing_sessions",
          "workers", "worker_sync_queue", "worker_jobs", "worker_special_tasks",
          "worker_special_items", "worker_job_log", "worker_milk_cows",
          "assistant_training",
          "fodder_settings", "fodder_cow_groups", "fodder_calves", "fodder_feeds",
          "fodder_rations", "fodder_plots", "fodder_suppliers", "fodder_supply_lines",
          "fodder_dismissed_alerts",
          "animal_types", "species_animals", "animal_groups", "species_inseminations",
          "species_nutrition_logs", "species_health_logs",
          "species_production_logs", "species_settings", "species_feed_links", "species_custom_logs",
          "crop_types", "crop_cultivations", "crop_care_logs",
          "crop_harvests", "warehouse_items", "warehouse_movements", "farm_personnel",
          "soil_analyses", "soil_sensors", "soil_page_elements", "agricultural_plans",
          "lego_block_types", "lego_templates", "lego_page_blocks"}


ANIMAL_TYPES = {"cows": "cow", "heifers": "heifer", "calves": "calf"}


CATEGORY_FR_NAMES = {
    "C1": "Veaux (0–3 mois)",
    "C2": "Génisses 1 (3–6 mois)",
    "C3": "Génisses 2 (6–9 mois)",
    "C4": "Génisses (9–12 mois)",
    "C5": "Génisses ≥ 12 mois",
    "C6": "Génisses gestantes",
    "COW": "Vaches laitières",
}


HEALTH_EVENT_TYPES = {"disease", "treatment", "vet_visit", "vaccination", "mastitis", "somatic_cell_count"}


LEGACY_EVENT_FIELDS = {
    "cows": {
        "prev_calving": "calving", "last_calving": "calving", "heat1": "heat",
        **{f"ia{i}": "insemination" for i in range(1, 8)},
        "iaf": "insemination", "dry_date": "dry_off",
    },
    "heifers": {
        **{f"ia{i}": "insemination" for i in range(1, 6)},
        "iaf": "insemination",
    },
    "calves": {"birth": "birth"},
}
