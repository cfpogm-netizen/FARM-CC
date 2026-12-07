"""RationMixin — Régles de ration par phase & rationnement.

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

from ._core import (
    DEFAULT_PHASE_RULES, L, _num,
    date, expose, log,
    normalize_rules, nutrition_service
)


class RationMixin:
    """Régles de ration par phase & rationnement."""
    # ------------------------------------------------- règles de ration par phase
    @expose
    def ration_rules(self) -> dict:
        """Règles de phase effectives (références INRA + réglages), pour l'écran
        « Paramètres → Règles de ration par phase »."""
        cfg = self._cfg()
        return {
            "rules": normalize_rules(self.db.inra_requirements(), cfg),
            "defaults": DEFAULT_PHASE_RULES,
            "dry_mandatory_vl14": bool(int(cfg.get("dry_mandatory_vl14", 1) or 0)),
        }

    @expose
    def save_ration_rules(self, data: dict) -> dict:
        """Valide puis persiste les règles de phase modifiées/ajoutées par
        l'utilisateur (inra_requirements.phase_rules). Le moteur de ration (api.ration
        → nutrition.ration_report) en use ensuite directement.

        Les seuils de jours (fin de phase 1/2/3, tarissement) sont des réglages de
        l'application (paramètres éditables, plan §6) : ils sont écrits dans la table
        des paramètres, pas dans la table des références INRA qui ne ferait que les
        ombrer (``normalize_rules`` applique toujours les valeurs de paramètres)."""
        data = data or {}
        if "dry_mandatory_vl14" in data and data["dry_mandatory_vl14"] is not None:
            self.db.set_setting("dry_mandatory_vl14", 1 if data["dry_mandatory_vl14"] else 0)
        current = normalize_rules(self.db.inra_requirements(), self._cfg())
        # clés de la table des paramètres pour chaque seuil éditable
        day_setting_keys = {
            "peak_max": "phase1_max_days",
            "declining_max": "phase2_max_days",
            "late_max": "phase3_max_days",
            "dry_before_calving": "dry_before_calving",
        }
        for k, v in (data.get("days") or {}).items():
            if k not in day_setting_keys or v in (None, ""):
                continue
            days_value = int(v)
            if days_value <= 0:
                raise ValueError(f"Seuil invalide : {k} doit être un nombre de jours positif.")
            self.db.set_setting(day_setting_keys[k], days_value)
        raw_tolerance = data.get("ufl_per_kg_dm_tolerance", current.get("ufl_per_kg_dm_tolerance", 0.05))
        if raw_tolerance in (None, ""):
            raw_tolerance = current.get("ufl_per_kg_dm_tolerance", 0.05)
        tolerance = float(raw_tolerance)
        if not (0.0 < tolerance <= 0.5):
            raise ValueError("Tolérance UFL/kg MS invalide : doit être entre 0 et 0,5.")
        # réglage de l'application (toujours appliqué par normalize_rules)
        self.db.set_setting("ufl_dm_tolerance", tolerance)
        phases: dict[str, dict] = {}
        for raw_key, raw in (data.get("phases") or current["phases"]).items():
            try:
                key = str(int(str(raw_key).strip()))
            except (TypeError, ValueError):
                raise ValueError("Numéro de phase invalide.")
            src = dict(raw or {})
            base = current["phases"].get(key) or DEFAULT_PHASE_RULES["phases"].get(key) or {}
            if key in ("1", "2", "3", "4") and base and not src:
                src = base
            pdin_ufl = src.get("pdin_ufl")
            if not (isinstance(pdin_ufl, (list, tuple)) and len(pdin_ufl) == 2):
                raise ValueError(f"Phase {key} : PDIN/UFL doit être un intervalle [min, max].")
            try:
                pdin_lo, pdin_hi = float(pdin_ufl[0]), float(pdin_ufl[1])
            except (TypeError, ValueError):
                raise ValueError(f"Phase {key} : PDIN/UFL min et max doivent être numériques.")
            if pdin_lo <= 0 or pdin_hi <= 0 or pdin_lo > pdin_hi:
                raise ValueError(f"Phase {key} : PDIN/UFL min doit être positif et ≤ max.")
            ufl = float(src.get("ufl_per_kg_dm") or 0)
            if ufl <= 0:
                raise ValueError(f"Phase {key} : UFL/kg MS doit être positif.")
            conc = float(src.get("concentrate_pct") or 0)
            hay = float(src.get("hay_pct") or 0)
            if conc < 0 or hay < 0 or conc + hay > 100:
                raise ValueError(
                    f"Phase {key} : les parts de concentré ({conc:.0f} %) et de foin ({hay:.0f} %) "
                    "doivent être comprises entre 0 et 100 et leur somme ≤ 100 %.")
            phases[key] = {
                "pdin_ufl": [pdin_lo, pdin_hi],
                "ufl_per_kg_dm": ufl,
                "concentrate_pct": conc,
                "hay_pct": hay,
                "remainder_pct": round(100.0 - conc - hay, 1),
            }
        for required in ("1", "2", "3", "4"):
            if required not in phases:
                raise ValueError(f"La règle de phase {required} est obligatoire (indéterminable).")
        payload = {
            "phases": phases,
        }
        self.db.set_inra_requirement("phase_rules", payload)
        self._fodder_invalidate()
        return self.ration_rules()

    @expose
    def reset_ration_rules(self) -> dict:
        """Rétablit les règles de phase par défaut (table du plan d'implémentation),
        y compris les seuils de jours (paramètres de l'application)."""
        self.db.set_inra_requirement("phase_rules", DEFAULT_PHASE_RULES)
        for key in ("phase1_max_days", "phase2_max_days", "phase3_max_days", "dry_before_calving",
                    "ufl_dm_tolerance"):
            self.db.set_setting(key, L.DEFAULT_SETTINGS[key])
        self._fodder_invalidate()
        return self.ration_rules()

    # ------------------------------------------------------------- rationnement
    def _ration_feeds_catalog(self, cfg: dict) -> list[dict]:
        self.db.sync_fodder_feeds_to_ration()
        fodder_by_idx = {
            int(r["idx"]): dict(r)
            for r in self.db.con.execute("SELECT * FROM fodder_feeds ORDER BY idx")
        }
        feeds = self.db.rows("feeds", "id")
        is_ar = str(cfg.get("language") or "fr").lower() == "ar"
        for feed in feeds:
            calc = L.feed_row_calc(feed)
            feed["ms_kg"] = round(calc.get("ms_kg") or 0, 2)
            feed["cost"] = round(calc.get("cost") or 0, 1)
            fidx = feed.get("fodder_idx")
            ff = fodder_by_idx.get(int(fidx)) if fidx is not None else None
            if ff is not None:
                stk_u = float(ff.get("stock_units") or 0.0)
                kgu = float(ff.get("kg_per_unit") or 1.0)
                feed["stock_units"] = stk_u
                feed["unit"] = ff.get("unit") or ""
                feed["kg_per_unit"] = kgu
                feed["stock_kg"] = round(stk_u * kgu, 1)
                feed["in_stock"] = stk_u > 0
                feed["for_cows"] = int(fidx) not in (16, 22)
                feed["display_name"] = (ff.get("name_ar") or feed["name"]) if is_ar else (ff.get("name_fr") or feed["name"])
            else:
                qty_v = float(feed.get("qty") or 0.0)
                feed["in_stock"] = qty_v > 0
                feed["for_cows"] = True
                feed["display_name"] = (feed.get("name_ar") or feed["name"]) if is_ar else (feed.get("name_fr") or feed["name"])
        feeds.sort(key=lambda f: (0 if f.get("in_stock") else 1, f.get("fodder_idx") if f.get("fodder_idx") is not None else 999, f["id"]))
        return feeds

    def _nursrie_virtual_group(self, cfg: dict) -> dict:
        from services.core import is_nursrie_eligible, nursrie_max_age_days
        self.db.ensure_nursrie_pen()
        self.db.assign_calves_to_nursrie(self.today)
        max_age = nursrie_max_age_days(cfg)
        is_ar = str(cfg.get("language") or "fr").lower() == "ar"
        calves = self.db.rows("calves", "number")
        nursrie_calves = [c for c in calves if is_nursrie_eligible(c.get("birth"), self.today, max_age, cfg)]
        return {
            "id": "NURSRIE",
            "name": "NURSRIE",
            "is_nursrie": True,
            "physio_state": "nursrie",
            "physio_state_label": (f"العجول (0–{max_age} يوم)" if is_ar else f"Veaux (0–{max_age} j)"),
            "phase_days": f"0–{max_age} j",
            "weight": 65.0,
            "milk_target": 0.0,
            "intake_min": None,
            "intake_max": None,
            "nursrie_max_age_days": max_age,
            "occupied": len(nursrie_calves),
            "dry_mandatory_active": False,
        }

    def _normalize_calf_ration(self, raw_report: dict, feeds: list[dict], cfg: dict) -> dict:
        from logic import _classify_supply_vs_need
        report = dict(raw_report or {})
        name_by_id = {f["id"]: f.get("display_name") or f.get("name") for f in feeds}
        per_feed = []
        total_brut = 0.0
        for item in report.get("per_feed") or []:
            kg_brut = float(item.get("kg_brut") if item.get("kg_brut") is not None else item.get("kg_as_fed") or 0.0)
            kg_ms = float(item.get("kg_ms") if item.get("kg_ms") is not None else item.get("kg_dm") or 0.0)
            total_brut += kg_brut
            per_feed.append({
                **item,
                "name": name_by_id.get(item.get("id")) or item.get("name") or "Aliment",
                "kg_brut": round(kg_brut, 3),
                "kg_ms": round(kg_ms, 3),
                "%_ms": round(float(item.get("%_ms") or 0.0), 2),
                "cost": round(float(item.get("cost") or 0.0), 2),
            })
        totals = report.get("totals") or {}
        needs = report.get("needs") or {}
        svn, deviations, unmet = _classify_supply_vs_need(totals, needs, cfg)
        report.update({
            "per_feed": per_feed,
            "total_brut": round(total_brut, 3),
            "total_ms": round(float(report.get("total_ms") or sum(x["kg_ms"] for x in per_feed)), 3),
            "milk_target": 0.0,
            "milk_achieved": 0.0,
            "cost_per_litre": None,
            "cb_percent": 0.0,
            "pdin_ufl": (totals["pdin"] / totals["ufl"]) if totals.get("ufl") else None,
            "supply_vs_need": svn,
            "coverage_deviations": deviations,
            "unmet_nutrients": unmet,
            "is_nursrie": True,
            "dry_mandatory_vl14": False,
        })
        return report

    @expose
    def ration(self, group_id: int | str | None = None) -> dict:
        cfg = self._cfg()
        self.db.ensure_default_cow_groups()
        feeds = self._ration_feeds_catalog(cfg)
        is_ar = str(cfg.get("language") or "fr").lower() == "ar"
        groups = [self._enrich_record("cow_groups", row) for row in self.db.rows("cow_groups", "name")]
        for gr in groups:
            gr["dry_mandatory_active"] = bool(L.is_precalving_dry_group(gr, cfg) and int(cfg.get("dry_mandatory_vl14", 1) or 0))
        nursrie_group = self._nursrie_virtual_group(cfg)
        groups_with_nursrie = groups + [nursrie_group]

        selected = None
        wanted = group_id if group_id not in (None, "", 0) else cfg.get("ration_group")
        if str(wanted or "").strip().upper() == "NURSRIE":
            selected = nursrie_group
        elif wanted not in (None, "", 0):
            selected = next((g for g in groups if str(g["id"]) == str(wanted)), None)
        if selected is None and groups:
            selected = groups[0]

        if selected and selected.get("is_nursrie"):
            calf_feeds = [f for f in feeds if f.get("in_stock") or float(f.get("qty") or 0) > 0]
            # Expose qty > 0 from stock for LP solver on in-stock feeds when qty was 0
            lp_feeds = [{**f, "qty": max(float(f.get("qty") or 0), float(f.get("stock_kg") or 0) if f.get("in_stock") else 0.0)} for f in calf_feeds]
            raw_calf = nutrition_service.calf_ration(
                lp_feeds, "C1", weight_kg=float(selected.get("weight") or 65.0),
                gmq_g_day=500.0, reference=self.db.inra_requirements(),
            )
            report = self._normalize_calf_ration(raw_calf, feeds, cfg)
            group_needs = {k: round(float(v), 2) for k, v in (report.get("needs") or {}).items() if k in L.NUTRIENT_NAMES}
            summary = {
                "brut": round(float(report.get("total_brut") or 0.0), 2),
                "ms": round(float(report.get("total_ms") or 0.0), 2),
                "cost": round(float(report.get("cost") or 0.0), 2),
            }
            usable = calf_feeds
        else:
            summary = L.ration_totals(feeds, cfg, selected)
            group_needs = L.group_nutrient_needs(cfg, selected) if selected else {}
            usable = [feed for feed in feeds if L._is_ration_candidate(feed)]
            report = None
            if selected:
                if len(usable) >= 2:
                    try:
                        report = nutrition_service.ration_report(feeds, selected, cfg,
                                                                 reference=self.db.inra_requirements())
                    except Exception as error:                  # noqa: BLE001 - moteur externe facultatif
                        log.warning("rationnement indisponible : %s", error)
                        report = {"status": "infeasible",
                                  "message": ("محرك التحسين غير متاح في هذا التثبيت. تبقى الاحتياجات والحصة الحالية محسوبة."
                                              if is_ar else
                                              "Le moteur d'optimisation n'est pas disponible sur cette "
                                              "installation. Les besoins et la ration actuelle restent calculés.")}
                else:
                    report = {"status": "infeasible",
                              "message": ("يجب توفر مادتين غذائيتين على الأقل في «مخزون الأعلاف» (المخزون > 0) لحساب الخلطة المثلى."
                                          if is_ar else
                                          "Au moins deux aliments en stock (Stock > 0 dans Stock des fourrages) sont requis pour calculer le mélange optimal.")}
        in_stock_cow_feeds = [f for f in feeds if f.get("in_stock") and f.get("for_cows", True)]
        return {
            "feeds": feeds,
            "groups": groups_with_nursrie,
            "nursrie_group": nursrie_group,
            "selected": selected,
            "group_needs": group_needs,
            "summary": summary,
            "report": report,
            "in_stock_count": len(in_stock_cow_feeds),
            "usable_count": len(usable),
            "settings": cfg,
            "rations": self.db.rows("rations", "date DESC")[:20],
        }

    def _resolve_ration_group(self, group_id: int | str) -> dict:
        if str(group_id or "").strip().upper() == "NURSRIE":
            return self._nursrie_virtual_group(self._cfg())
        group = next(
            (g for g in self.db.rows("cow_groups") if str(g["id"]) == str(group_id)), None
        )
        if group is None:
            raise ValueError("Groupe introuvable.")
        return group

    @expose
    def evaluate_ration(self, group_id: int | str, quantities: dict) -> dict:
        """Recalcule la couverture nutritionnelle pour des quantités manuelles (sans modifier la base)."""
        cfg = self._cfg()
        group = self._resolve_ration_group(group_id)
        feeds = self._ration_feeds_catalog(cfg)
        qty_map: dict[int, float] = {}
        for k, v in (quantities or {}).items():
            if v in (None, ""):
                continue
            val = _num(v, "Quantité")
            if val < 0:
                raise ValueError("La quantité d'un aliment ne peut pas être négative.")
            if val > 0:
                qty_map[int(k)] = val
        if group.get("is_nursrie"):
            calf_needs = nutrition_service.growth_requirement(
                "C1", float(group.get("weight") or 65.0), 500.0, self.db.inra_requirements()
            )
            calf_group = {
                "id": "NURSRIE", "name": "NURSRIE", "physio_state": "nursrie",
                "weight": float(group.get("weight") or 65.0), "milk_target": 0.0,
                "intake_min": calf_needs["intake_min_kg_dm"],
                "intake_max": calf_needs["intake_max_kg_dm"],
                "needs_override": calf_needs,
            }
            # Evaluate manual quantities against calf growth needs
            is_ar = str(cfg.get("language") or "fr").lower() == "ar"
            res = nutrition_service.evaluate_manual_ration(
                feeds=feeds, quantities=qty_map, group=calf_group,
                cfg={**cfg, "dry_mandatory_vl14": 0},
                reference=self.db.inra_requirements(),
            )
            # Re-evaluate against growth needs specifically
            totals = res.get("totals") or {}
            svn, deviations, unmet = L._classify_supply_vs_need(totals, calf_needs, cfg)
            res["supply_vs_need"] = svn
            res["coverage_deviations"] = deviations
            res["unmet_nutrients"] = unmet
            res["is_nursrie"] = True
            res["dry_mandatory_vl14"] = False
            res["status"] = "optimal" if (not res.get("cap_violations") and not unmet) else "infeasible"
            if res.get("cap_violations"):
                res["message"] = res["cap_violations"][0]["message"]
            elif unmet:
                res["message"] = (
                    "حصة العجول (NURSRIE) غير كافية لتغطية احتياجات النمو."
                    if is_ar else
                    "La ration saisie pour NURSRIE ne couvre pas les besoins de croissance."
                )
            elif deviations:
                res["message"] = (
                    "تغطية حصة NURSRIE مع فائض في بعض العناصر الغذائية."
                    if is_ar else
                    "Ration NURSRIE recalculée : sur-couverture sur certains nutriments."
                )
            else:
                res["message"] = (
                    "حصة العجول (NURSRIE) متوازنة ضمن الحدود المسموح بها."
                    if is_ar else
                    "Ration NURSRIE équilibrée et conforme aux limites."
                )
            return res
        return nutrition_service.evaluate_manual_ration(
            feeds=feeds, quantities=qty_map, group=group, cfg=cfg,
            reference=self.db.inra_requirements(),
        )

    @expose
    def suggest_ration_adjustment(self, group_id: int | str, current_quantities: dict | None = None) -> dict:
        """Propose une ration corrigée (goal-LP). requires_confirmation=True, applied=False."""
        cfg = self._cfg()
        group = self._resolve_ration_group(group_id)
        feeds = self._ration_feeds_catalog(cfg)
        qty_map = None
        if current_quantities:
            qty_map = {}
            for k, v in current_quantities.items():
                if v in (None, ""):
                    continue
                val = _num(v, "Quantité")
                if val < 0:
                    raise ValueError("La quantité d'un aliment ne peut pas être négative.")
                if val > 0:
                    qty_map[int(k)] = val
        if group.get("is_nursrie"):
            lp_feeds = [{**f, "qty": max(float(f.get("qty") or 0), float(f.get("stock_kg") or 0) if f.get("in_stock") else 0.0)}
                        for f in feeds if f.get("in_stock") or float(f.get("qty") or 0) > 0]
            raw_calf = nutrition_service.calf_ration(
                lp_feeds, "C1", weight_kg=float(group.get("weight") or 65.0),
                gmq_g_day=500.0, reference=self.db.inra_requirements(),
            )
            norm = self._normalize_calf_ration(raw_calf, feeds, cfg)
            base_map = qty_map or {}
            changes = []
            explanations = []
            for item in norm["per_feed"]:
                fid = str(item["id"])
                before_kg = round(float(base_map.get(int(item["id"]), base_map.get(fid, 0.0)) or 0.0), 2)
                after_kg = round(float(item["kg_brut"]), 2)
                delta_kg = round(after_kg - before_kg, 2)
                if abs(delta_kg) >= 0.01:
                    changes.append({
                        "id": item["id"], "name": item["name"],
                        "before_kg": before_kg, "after_kg": after_kg, "delta_kg": delta_kg,
                        "at_cap": False, "max_kg": None,
                        "reason": "ajustement croissance NURSRIE (C1)",
                    })
                    explanations.append(f"{item['name']}: {before_kg:.2f} → {after_kg:.2f} kg ({delta_kg:+.2f})")
            return {
                "status": norm["status"],
                "requires_confirmation": True,
                "applied": False,
                "message": "Proposition NURSRIE calculée. Confirmez pour appliquer.",
                "per_feed": norm["per_feed"],
                "quantities": {str(x["id"]): round(x["kg_brut"], 2) for x in norm["per_feed"] if x["kg_brut"] > 1e-6},
                "totals": norm["totals"],
                "total_ms": norm["total_ms"],
                "total_brut": norm["total_brut"],
                "cost": norm["cost"],
                "supply_vs_need": norm["supply_vs_need"],
                "coverage_deviations": norm["coverage_deviations"],
                "unmet_nutrients": norm["unmet_nutrients"],
                "capped_feeds": [],
                "ration_cap_hit": False,
                "changes": changes,
                "explanations": explanations,
                "dry_mandatory_vl14": False,
            }
        return nutrition_service.suggest_ration_adjustment(
            feeds=feeds, group=group, cfg=cfg,
            current_quantities=qty_map,
            reference=self.db.inra_requirements(),
        )

    @expose
    def save_ration(self, group_id: int | str, feed_quantities: dict, date_value: str | None = None,
                    notes: str | None = None, phase_conflicts: list | None = None) -> int:
        group = self._resolve_ration_group(group_id)
        per_feed = []
        for key, value in (feed_quantities or {}).items():
            quantity = _num(value, "Quantité", allow_empty=True)
            if quantity and quantity > 0:
                per_feed.append({"id": int(key), "kg_brut": quantity})
        if not per_feed:
            raise ValueError("Aucune quantité à enregistrer.")
        conflicts = phase_conflicts if isinstance(phase_conflicts, list) else None
        if conflicts and not all(isinstance(c, dict) for c in conflicts):
            conflicts = None
        return self.db.save_ration(group["name"], per_feed, date_value or self.today,
                                   notes=notes or "Ration enregistrée depuis l'interface web",
                                   physio_state=group.get("physio_state"),
                                   phase_conflicts=conflicts)

    @expose
    def apply_ration(self, quantities: dict) -> int:
        updates = []
        for key, value in (quantities or {}).items():
            quantity = _num(value, "Quantité", allow_empty=True)
            if quantity is not None and quantity >= 0:
                updates.append((int(key), {"qty": quantity}))
        if not updates:
            raise ValueError("Aucune quantité à appliquer.")
        self.db.update_many("feeds", updates)
        return len(updates)

    @expose
    def record_feed_cost(self, group_id: int, quantities: dict, heads, days, date_value: str | None = None) -> int:
        group = next((g for g in self.db.rows("cow_groups") if str(g["id"]) == str(group_id)), None)
        if group is None:
            raise ValueError("Groupe introuvable.")
        head_count, span = _num(heads, "Têtes"), _num(days, "Jours")
        if head_count <= 0 or span <= 0:
            raise ValueError("Têtes et jours doivent être positifs.")
        per_feed = [{"id": int(key), "kg_brut": _num(value, "Quantité")}
                    for key, value in (quantities or {}).items() if _num(value, "Quantité", allow_empty=True)]
        if not per_feed:
            raise ValueError("Aucune quantité à facturer.")
        return self.db.record_feed_cost(group["name"], per_feed, head_count, span,
                                        date_value or self.today,
                                        notes="Coût alimentaire calculé depuis l'interface web")

