"""Noyau du package webui.api — extrait de webui/api.py (comportement inchangé).

En-tête de module (imports, registres, helpers de niveau module) plus FarmApiCore
(__init__, dispatch, helpers et métadonnées de la classe).
"""
from __future__ import annotations
from __future__ import annotations

import base64
import json
import logging
import math
import os
import re
import secrets
import tempfile
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import logic as L
import asstant as farm_bot
from db import ANIMAL_TYPES as DB_ANIMAL_TYPES, TABLES as DB_TABLES
from services import costs as costs_service
from services import effectif as effectif_service
from services import farm_expansion as fe
from services import fodder_engine
from services import genealogy as genealogy_service
from services import nutrition as nutrition_service
from services import reports as reports_service
from services.effectif import CATEGORY_CODES as EFFECTIF_CATEGORIES
from services.effectif import CATEGORY_LABELS as EFFECTIF_CATEGORY_LABELS
from services.effectif import PHASE_LABELS as LACTATION_PHASE_LABELS
from services.effectif import category_label as effectif_category_label
from services.effectif import lactation_phase
from services.ration_planner import DEFAULT_PHASE_RULES, normalize_rules, phase_for_group, timeframe_for_state
from services.repro import REPRO_RULES  # noqa: F401 - importé pour la parité des règles
from webui import schema

log = logging.getLogger("webui.api")
API_VERSION = 2

_EXPOSED: dict[str, Callable] = {}

# Moteur d'optimisation (scipy/NumPy) : son premier import coûte ~0,6 s. À froid,
# la première ouverture de « Rationnement » (ou tout calcul de mélange) gelait
# l'interface le temps de cet import. On le préchauffe en arrière-plan dès le
# démarrage : l'import se fait hors du fil de rendu et le calcul est instantané.
_LP_WARMED = False
_LP_WARMING = False


def warm_lp_engine() -> None:
    """Importe scipy/NumPy dans un thread d'arrière-plan (sans bloquer l'UI).

    Désactivé sous pytest (Python 3.15 + scipy provoque une violation d'accès
    dans le thread d'arrière-plan lors de l'import de _ccallback).
    """
    import sys
    if "pytest" in sys.modules:          # test runner : ne pas lancer le thread scipy
        return
    global _LP_WARMED, _LP_WARMING
    if _LP_WARMED or _LP_WARMING:
        return
    _LP_WARMING = True

    def _run() -> None:
        global _LP_WARMED, _LP_WARMING
        try:
            from scipy.optimize import linprog  # noqa: F401
            _LP_WARMED = True
        except Exception:                            # noqa: BLE001 - repli pur-Python
            log.info("scipy indisponible : repli sur le solveur intégré")
        finally:
            _LP_WARMING = False

    threading.Thread(target=_run, name="gt-lp-warm", daemon=True).start()


def expose(fn: Callable) -> Callable:
    _EXPOSED[fn.__name__] = fn
    return fn


HEALTH_LABELS = {
    "disease": "Maladie", "treatment": "Traitement", "vet_visit": "Visite vétérinaire",
    "vaccination": "Vaccination", "mastitis": "Mammite", "somatic_cell_count": "Cellules somatiques",
}
REPRO_LABELS = {
    "insemination": "Insémination", "heat": "Chaleur", "pregnancy_check": "Diagnostic de gestation",
    "calving": "Vêlage", "abortion": "Avortement suspecté",
}
KIND_TABLE = {"cow": "cows", "heifer": "heifers", "calf": "calves"}
TABLE_KIND = {v: k for k, v in KIND_TABLE.items()}


def _seen_utc(value) -> datetime | None:
    """Horodatage « dernière activité » -> datetime UTC conscient du fuseau.

    Les dates sont enregistrées par ``DB._utc_now()`` (UTC, avec décalage), mais
    une valeur sans fuseau peut arriver d'une base plus ancienne : on la lit
    comme de l'UTC pour pouvoir la comparer à l'heure courante."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        stamp = datetime.fromisoformat(text.replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def _iso(d) -> str | None:
    return d.isoformat() if d else None


def _clean(value: Any) -> Any:
    """Rend une valeur sérialisable JSON (dates, NaN, tuples)."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_clean(v) for v in value]
    return value


def _num(value, name="valeur", *, allow_empty=False):
    if value in (None, ""):
        if allow_empty:
            return None
        raise ValueError(f"{name} : saisissez un nombre.")
    try:
        number = float(str(value).replace(",", "."))
    except ValueError:
        raise ValueError(f"{name} : « {value} » n'est pas un nombre.") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} : nombre invalide.")
    return number


_AR_CACHE: dict[str, str] | None = None
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_NOTIF_PREFIXES_AR = {
    "Alerte insémination": "تنبيه التلقيح",
    "4+ inséminations sans gestation": "4+ تلقيحات دون حمل",
    "À diagnostiquer (vaches)": "للتشخيص (الأبقار)",
    "Tarissement proche": "تجفيف قريب",
    "Vêlage proche": "ولادة قريبة",
    "Génisses : 4+ inséminations sans gestation": "العجلات: 4+ تلقيحات دون حمل",
    "Autres espèces : 4+ inséminations sans gestation": "أنواع أخرى: 4+ تلقيحات دون حمل",
    "Génisses à diagnostiquer": "عجلات للتشخيص",
    "Génisses : vêlage proche": "العجلات: ولادة قريبة",
    "Sevrage proche (veaux)": "فطام قريب (العجول)",
    "Lait à écarter": "حليب يجب إبعاده",
    "Campagnes sanitaires à venir": "حملات صحية قادمة",
    "Retour en chaleur à vérifier": "عودة شبق للمراقبة",
    "Avortement suspecté": "إجهاض مشتبه به",
    "Baisse soudaine de lait": "انخفاض مفاجئ في الحليب",
    "Tâches à faire aujourd'hui": "مهام مستحقة اليوم",
    "Vaccination officielle": "تلقيح رسمي",
    "Dépistage": "فحص",
    "Autre": "أخرى",
    "Campagne": "حملة",
}


def _ar_map() -> dict[str, str]:
    global _AR_CACHE
    if _AR_CACHE is None:
        loaded: dict[str, str] = {}
        try:
            src = (Path(__file__).resolve().parent.parent.with_name("static") / "i18n.js").read_text(encoding="utf-8")
            block = re.search(r"var AR\s*=\s*\{(.*?)\n  \};", src, re.S)
            if block:
                for m in re.finditer(
                    r"""(?:^|[\n,])\s*(?:"((?:\\.|[^"\\])*)"|'((?:\\.|[^'\\])*)')\s*:\s*(?:"((?:\\.|[^"\\])*)"|'((?:\\.|[^'\\])*)')""",
                    block.group(1),
                    re.M,
                ):
                    key = (m.group(1) if m.group(1) is not None else m.group(2)).replace("\\'", "'").replace('\\"', '"')
                    val = (m.group(3) if m.group(3) is not None else m.group(4)).replace("\\'", "'").replace('\\"', '"')
                    if val:
                        loaded[key] = val
        except OSError:
            loaded = {}
        _AR_CACHE = loaded
    return _AR_CACHE


def _ar_text(text: str, language: str = "fr") -> str:
    if language != "ar" or not text:
        return text
    s = str(text)
    if s in _NOTIF_PREFIXES_AR:
        return _NOTIF_PREFIXES_AR[s].translate(_AR_DIGITS)
    ar = _ar_map()
    if s in ar:
        return ar[s].translate(_AR_DIGITS)
    return s


def _translate_notif(text: str, language: str = "fr") -> str:
    if language != "ar" or not text:
        return text
    s = str(text)
    for fr, ar in _NOTIF_PREFIXES_AR.items():
        if s == fr:
            return ar
        if s.startswith(fr + " — "):
            return (ar + " — " + s[len(fr) + 3:]).translate(_AR_DIGITS)
    m = re.fullmatch(r"Vache (.+) : (\d+) jours après vêlage, sans chaleur ni insémination\.", s)
    if m:
        return f"البقرة {m[1]}: مضى {m[2]} يومًا على الولادة دون شبق أو تلقيح."
    m = re.fullmatch(r"Vache (.+) : dernière IA le (.+) \((\d+) j\) — diagnostic de gestation à faire\.", s)
    if m:
        return f"البقرة {m[1]}: آخر تلقيح بتاريخ {m[2]} (منذ {m[3]} يومًا) — يجب فحص الحمل."
    m = re.fullmatch(r"Génisse (.+) : dernière IA le (.+) \((\d+) j\) — diagnostic à faire\.", s)
    if m:
        return f"العجلة {m[1]}: آخر تلقيح بتاريخ {m[2]} (منذ {m[3]} يومًا) — يجب فحص الحمل."
    m = re.fullmatch(r"(Vache|Génisse) (.+) : (\d+) inséminations sans gestation — consulter le vétérinaire ou changer la paillette\.", s)
    if m:
        animal = "البقرة" if m[1] == "Vache" else "العجلة"
        return f"{animal} {m[2]}: {m[3]} تلقيحات دون حدوث حمل — يجب عرض الحيوان على الطبيب البيطري أو تغيير القشة."
    m = re.fullmatch(r"(Vache|Génisse) (.+) : (tarissement|vêlage) prévu le (.+) \((.+)\)\.", s)
    if m:
        animal = "البقرة" if m[1] == "Vache" else "العجلة"
        event = "موعد التجفيف" if m[3] == "tarissement" else "موعد الولادة"
        when = m[5]
        days = re.fullmatch(r"dans (\d+) j", when)
        if days:
            when = f"خلال {days[1]} يومًا"
        elif (days := re.fullmatch(r"en retard de (\d+) j", when)):
            when = f"متأخر {days[1]} يومًا"
        return f"{animal} {m[2]}: {event} المتوقع في {m[4]} ({when})."
    m = re.fullmatch(r"Veau (.+) : sevrage prévu le (.+) \((.+)\)\.", s)
    if m:
        when = m[3]
        days = re.fullmatch(r"dans (\d+) j", when)
        if days:
            when = f"خلال {days[1]} يومًا"
        elif (days := re.fullmatch(r"en retard de (\d+) j", when)):
            when = f"متأخر {days[1]} يومًا"
        return f"العجل {m[1]}: موعد الفطام المتوقع في {m[2]} ({when})."
    m = re.fullmatch(r"Lait de (.+) à écarter jusqu'au (.+) \(événement du (.+)\)\.", s)
    if m:
        return f"يجب استبعاد حليب {m[1]} حتى {m[2]} (حدث بتاريخ {m[3]})."
    m = re.fullmatch(r"Vache (.+) : surveiller un retour en chaleur environ 21 jours après l'IA\.", s)
    if m:
        return f"البقرة {m[1]}: راقب عودة الشبق بعد نحو 21 يومًا من التلقيح."
    m = re.fullmatch(r"Vache (.+) : production passée de (.+) à (.+) L \((.+) de baisse\)\.", s)
    if m:
        return f"البقرة {m[1]}: انخفض الإنتاج من {m[2]} إلى {m[3]} لتر (انخفاض {m[4]})."
    m = re.fullmatch(r"(.+) : avortement suspecté le (.+)\.", s)
    if m:
        return f"{m[1]}: اشتباه بالإجهاض بتاريخ {m[2]}."
    m = re.fullmatch(r"(.+) : (.+) le (.+) \((.+)\)\.", s)
    if m:
        when = m[4]
        if (days := re.fullmatch(r"dans (\d+) j", when)):
            when = f"خلال {days[1]} يومًا"
        elif (days := re.fullmatch(r"en retard de (\d+) j", when)):
            when = f"متأخر {days[1]} يومًا"
        return f"{_ar_text(m[1], 'ar')}: {m[2]} بتاريخ {m[3]} ({when})."
    m = re.fullmatch(r"Tâche en retard ou à faire aujourd'hui : (.+) \((.+)\)\.", s)
    if m:
        return f"مهمة متأخرة أو مستحقة اليوم: {m[1]} ({m[2]})."
    return _ar_text(s, language).translate(_AR_DIGITS)


# ---------------------------------------------------------- moteur santé
# ``server/asstant/dataset/health_system/health_engine`` (M4) : KB vétérinaire hors-ligne +
# pipelines TF-IDF/SGD par espèce. Chargement paresseux et mis en cache :
# l'import du moteur ne doit ni ralentir le démarrage ni planter l'API si le
# package (ou scikit-learn) manque — les endpoints santé répondent alors
# « indisponible » (code ``invalid``) au lieu d'une erreur interne.
_HEALTH_SYSTEM_DIR = (
    Path(__file__).resolve().parent.parent.parent / "asstant" / "dataset" / "health_system"
)
_HEALTH_ENGINE = None
_HEALTH_ENGINE_FAILED = False


def _health_engine():
    """Moteur santé (le package ``health_engine``) ou ``None`` s'il est absent."""
    global _HEALTH_ENGINE, _HEALTH_ENGINE_FAILED
    if _HEALTH_ENGINE is not None:
        return _HEALTH_ENGINE
    if _HEALTH_ENGINE_FAILED:
        return None
    import sys
    if str(_HEALTH_SYSTEM_DIR) not in sys.path:
        sys.path.insert(0, str(_HEALTH_SYSTEM_DIR))
    try:
        import health_engine as _he
    except Exception:  # noqa: BLE001 — repli « indisponible », jamais d'exception
        _HEALTH_ENGINE_FAILED = True
        return None
    _HEALTH_ENGINE = _he
    return _HEALTH_ENGINE


def _engine_unavailable() -> None:
    raise ValueError("Le moteur santé est indisponible (asstant/dataset/health_system non installé).")


class FarmApiCore:
    """Façade de lecture/écriture sur l'application existante."""

    def __init__(self, db, hooks: dict[str, Callable] | None = None, frontend: str = "web"):
        self.db = db
        self.hooks = hooks or {}
        self.frontend = frontend
        self._fodder_cache: dict[str, Any] | None = None
        self._dev_unlocked = False
        self._ensure_farm_id(self._cfg())
        self.heartbeat = farm_bot.HeartbeatMonitor(db, today_fn=lambda: self.today)
        if frontend != "test":
            self.heartbeat.start()
        warm_lp_engine()          # préchauffe le solveur (scipy) sans bloquer l'UI

    # ------------------------------------------------------------ dispatch
    def call(self, name: str, args: list | None = None) -> dict:
        fn = _EXPOSED.get(name)
        if fn is None:
            return {"ok": False, "error": f"Méthode inconnue : {name}", "code": "unknown_method"}
        try:
            return {"ok": True, "data": _clean(fn(self, *(args or [])))}
        except (ValueError, TypeError, KeyError) as error:
            log.info("api %s refusé : %s", name, error)
            return {"ok": False, "error": str(error), "code": "invalid"}
        except Exception as error:                      # noqa: BLE001 - la frontière ne doit jamais planter
            log.exception("api %s en erreur", name)
            return {"ok": False, "error": f"Erreur interne : {error}", "code": "internal"}

    def call_json(self, name: str, args_json: str = "[]") -> str:
        try:
            args = json.loads(args_json or "[]")
        except json.JSONDecodeError:
            return json.dumps({"ok": False, "error": "Arguments illisibles.", "code": "invalid"})
        return json.dumps(self.call(name, args), ensure_ascii=False)

    # ------------------------------------------------------------- helpers
    @property
    def today(self) -> date:
        return date.today()

    def _cfg(self) -> dict:
        return self.db.settings()

    def _cow_row(self, cow: dict, cfg: dict, weight: float | None = None) -> dict:
        st = L.cow_status(cow, self.today, cfg)
        ias = cow.get("_cycle_ia_dates") or [cow.get(f"ia{i}") for i in range(1, 8) if cow.get(f"ia{i}")]
        if cow.get("iaf"):
            phase = "pregnant"
        elif cow.get("dry_date") and (L._d(cow, "dry_date") or self.today) <= self.today and not cow.get("iaf"):
            phase = "dry"
        elif ias:
            phase = "inseminated"
        elif cow.get("heat1"):
            phase = "heat"
        else:
            phase = "open"
        return {
            "id": cow["id"], "kind": "cow", "number": cow["number"], "race": cow.get("race") or "",
            "lactation_no": cow.get("lactation_no"), "last_calving": cow.get("last_calving"),
            "days_since_calving": st["days_since_calving"], "n_ia": st["n_ia"], "phase": phase,
            "exp_calving": _iso(st["exp_calving"]), "exp_dry": _iso(st["exp_dry"]),
            "days_to_calving": st["days_to_calving"], "days_to_dry": st["days_to_dry"],
            "alerts": st["alerts"], "has_photo": bool(cow.get("photo_path")),
            "weight": weight,
        }

    def _heifer_row(self, h: dict, cfg: dict) -> dict:
        st = L.heifer_status(h, self.today, cfg)
        birth = L._d(h, "birth")
        phase = "pregnant" if h.get("iaf") else ("inseminated" if st["n_ia"] else "open")
        return {
            "id": h["id"], "kind": "heifer", "number": h["number"], "birth": h.get("birth"),
            "age_months": round((self.today - birth).days / 30.4, 1) if birth else None,
            "n_ia": st["n_ia"], "phase": phase, "exp_calving": _iso(st["exp_calving"]),
            "days_to_calving": (st["exp_calving"] - self.today).days if st["exp_calving"] else None,
            "alerts": st["alerts"],
        }

    def _calf_row(self, c: dict, cfg: dict) -> dict:
        from services.core import is_nursrie_eligible, nursrie_max_age_days
        st = L.calf_status(c, self.today, cfg)
        max_age = nursrie_max_age_days(cfg)
        eligible = is_nursrie_eligible(c.get("birth"), self.today, max_age, cfg)
        pen_code = None
        pen_id = None
        if c.get("number"):
            urow = self.db.con.execute(
                "SELECT a.current_pen_id, p.code FROM animals a LEFT JOIN pens p ON p.id=a.current_pen_id WHERE a.number=?",
                (str(c["number"]).strip(),),
            ).fetchone()
            if urow:
                pen_id = urow["current_pen_id"]
                pen_code = urow["code"]
        if pen_code is None and eligible:
            pen_code = "NURSRIE"
        return {
            "id": c["id"], "kind": "calf", "number": c["number"], "sex": c.get("sex") or "",
            "mother": c.get("mother") or "", "birth": c.get("birth"), "age_months": st["age_months"],
            "weaning_date": _iso(st["weaning_date"]), "days_to_weaning": st["days_to_weaning"],
            "alerts": st["alerts"], "phase": "calf", "pen_id": pen_id, "pen_code": pen_code,
            "in_nursrie": pen_code == "NURSRIE" or eligible,
        }

    def _enriched_cows_heifers(self) -> tuple[list[dict], list[dict]]:
        return self.db.enrich_insemination_counts(self.db.rows("cows", "number"), self.db.rows("heifers", "number"))

    def _herd(self):
        cfg = self._cfg()
        self.db.assign_cows_to_groups(self.today)
        latest_weights = {}
        for weight in self.db.rows("weights", "day,id"):
            if weight.get("animal_type") == "cow" and weight.get("animal_id") is not None:
                latest_weights[int(weight["animal_id"])] = weight.get("weight")
        raw_cows, raw_heifers = self._enriched_cows_heifers()
        cows = [self._cow_row(c, cfg, latest_weights.get(int(c["id"]))) for c in raw_cows]
        heifers = [self._heifer_row(h, cfg) for h in raw_heifers]
        calves = [self._calf_row(c, cfg) for c in self.db.rows("calves", "number")]
        return cfg, cows, heifers, calves

    # ---------------------------------------------------------------- meta
    @expose
    def meta(self) -> dict:
        cfg = self._cfg()
        return {
            "api_version": API_VERSION, "frontend": self.frontend, "today": self.today.isoformat(),
            "language": cfg.get("language", "fr"), "milk_price": cfg.get("milk_price"),
            "app_name": str(cfg.get("farm_name") or "Animals farm"),
            "can_print": "print_html" in self.hooks, "can_save_file": "save_file" in self.hooks,
            "can_pick_folder": "pick_folder" in self.hooks, "can_notify": "notify" in self.hooks,
            "version": "2.0",
            "health_labels": HEALTH_LABELS, "repro_labels": REPRO_LABELS,
            "unread": self.db.unread_count() + self.db.unread_alert_history_count(),
            "unread_heartbeat": self.db.unread_alert_history_count(),
            "assistant_enabled": bool(int(cfg.get("assistant_enabled", 1) or 0)),
            "farm_id": self._ensure_farm_id(cfg),
            "farm": self._farm_view(cfg),
            "print": self._print_view(cfg),
            "notif_interval": int(float(cfg.get("notif_interval") or 30)),
            "dev_mode_enabled": bool(int(cfg.get("dev_mode_enabled", 0) or 0)),
            "dev_unlocked": bool(self._dev_unlocked or int(cfg.get("dev_mode_enabled", 0) or 0)),
            "animal_types": fe.list_animal_types(self.db),
            "crop_types": fe.list_crop_types(self.db),
            "icon_catalog": fe.ICON_CATALOG,
            "habitat_types": list(fe.HABITAT_TYPES),
            "habitat_shapes": list(fe.HABITAT_SHAPES),
            "production_catalog": fe.PRODUCTION_TYPES_CATALOG,
            "production_calculation_methods": fe.PRODUCTION_CALCULATION_METHODS,
            "module_catalog": fe.ANIMAL_MODULE_CATALOG,
            "species_templates": fe.list_species_templates(),
        }

    @expose
    def tables(self) -> list:
        return [{"table": table, "label": self._table_label(table), "noun": schema.spec(table).get("noun", "élément"),
                 "intro": schema.spec(table).get("intro", "")}
                for table in schema.TABLES]

    @expose
    def ready(self) -> bool:
        """Appelé par le JS une fois l'interface affichée (sonde de démarrage)."""
        import os
        if os.environ.get("GT_FAIL_WEB") == "bridge":      # simulation de test : le pont ne confirme jamais
            return True
        hook = self.hooks.get("ready")
        if hook:
            hook()
        return True

    @expose
    def ping(self) -> dict:
        return {"pong": True, "animals": self.db.count("cows") + self.db.count("heifers") + self.db.count("calves")}

    @expose
    def set_language(self, language: str) -> str:
        if language not in ("fr", "ar"):
            raise ValueError("Langue non prise en charge.")
        self.db.set_setting("language", language)
        self._fodder_invalidate()
        return language

