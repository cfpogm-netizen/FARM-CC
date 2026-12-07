"""Follow-up detection, polarity replies and tabular follow-ups."""
from __future__ import annotations

import re
from typing import Any

from ._common import (
    farm_actions,
    normalize_for_nlu,
)

class _FollowupMixin:
    _MEMORY_TURNS = 5


    _FOLLOWUP_KEEP_KEYS = (
        "sick_rows", "rows", "tables", "card", "report_status", "sick_count",
        "total_cows", "sick_pct", "report", "entities", "group", "lang", "status",
        "events", "events_count", "withdrawals", "open_tasks_rows", "due_tasks",
        "low_yield_cows", "cows_list", "active_cows", "mentioned_counts",
        "start_date", "end_date", "period", "period_label", "cows", "heifers", "calves",
        "print_doc",
    )


    @staticmethod
    def _loc(lang: str, ar: str, fr: str, en: str) -> str:
        return ar if lang == "ar" else fr if lang == "fr" else en


    @staticmethod
    def _esc_cell(value: Any) -> str:
        return (
            str("" if value is None else value)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )


    def _strip_prompt_echo(self, reply: str, user_message: str) -> str:
        """Remove a leading echo of the user's prompt from the assistant reply."""
        text = str(reply or "")
        user = str(user_message or "").strip()
        if not text or not user:
            return text
        text = re.sub(
            r"^\s*(?:vous avez demandé|you asked|لقد سألت|سألت)\s*[:\-–]\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )
        norm_user = re.sub(r"\s+", " ", normalize_for_nlu(user)).strip()
        norm_reply = re.sub(r"\s+", " ", normalize_for_nlu(text)).strip()
        if norm_user and (norm_reply == norm_user or norm_reply.startswith(norm_user + " ")):
            lines = text.splitlines()
            if len(lines) > 1:
                text = "\n".join(lines[1:]).strip()
            else:
                parts = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)
                text = parts[1].strip() if len(parts) > 1 else text
        return text.strip()


    _AFFIRMATIVE_TOKENS = {
        "نعم", "اي", "اه", "اجل", "اكيد", "طبعا", "تم", "موافق", "موافقه",
        "yes", "yeah", "yep", "yup", "ok", "okay", "sure", "certainly",
        "oui", "ouais", "daccord", "exactement", "volontiers",
    }


    _NEGATIVE_TOKENS = {
        "لا", "كلا", "ابدا", "non", "nope", "no", "pas", "jamais",
        "aucun", "aucune",
    }


    @classmethod
    def _polarity_kind(cls, text: str) -> str | None:
        """Return ``"yes"``/``"no"`` for a bare affirmative/negative reply."""
        norm = normalize_for_nlu(text)
        tokens = [t for t in norm.split() if t]
        if len(tokens) != 1:
            return None
        tok = tokens[0]
        if tok in cls._AFFIRMATIVE_TOKENS:
            return "yes"
        if tok in cls._NEGATIVE_TOKENS:
            return "no"
        return None


    def _polarity_reply(
        self,
        polarity: str,
        session_id: str,
        lang: str,
        ctx: dict[str, Any],
    ) -> dict[str, Any]:
        """Answer a bare ``yes``/``no`` without falling through to the fallback."""
        if polarity == "yes":
            reply = self._loc(
                lang,
                "نعم، تابع. ماذا تريد أن ترى أيضًا؟",
                "Oui, continuez. Que souhaitez-vous voir d’autre ?",
                "Yes, go ahead. What else would you like to see?",
            )
            action = "affirmative"
        else:
            reply = self._loc(
                lang,
                "حسنًا، لا مشكلة. أخبرني بما تحتاجه.",
                "Très bien, pas de problème. Dites-moi ce dont vous avez besoin.",
                "Alright, no problem. Let me know what you need.",
            )
            action = "negative"
        return {
            "reply": reply,
            "action": action,
            "data": {
                "status": "ok",
                "intent": action,
                "group": "chat",
                "entities": {},
                "lang": lang,
                "quick_actions": [],
            },
            "confidence": 0.99,
        }


    def _followup_kind(
        self,
        text: str,
        mem: dict[str, Any],
        entities: dict[str, Any],
    ) -> str | None:
        """Classify a follow-up request against the cached report context.

        Handles plural references ("them", "البقرات"), singular possessive
        references ("رقمها", "son numéro"), and explicit "last one" requests
        ("آخر واحدة", "the last one's report") across every cached collection,
        not only sick cows.
        """
        norm = normalize_for_nlu(text)
        if not norm:
            return None
        if entities.get("cow_count"):
            return None
        last_entities = mem.get("last_entities") or {}
        new_cow = entities.get("cow_id")
        if new_cow and str(new_cow) != str(last_entities.get("cow_id") or ""):
            return None
        new_group = entities.get("group_id")
        if new_group and str(new_group) != str(last_entities.get("group_id") or ""):
            return None

        report = mem.get("last_report") or {}
        data = dict(report.get("data") or mem.get("last_data") or {})
        active = mem.get("active_collections") or {}
        last_action = str(report.get("action") or mem.get("last_action") or "")
        health_ctx = (
            last_action in {"cow_health_report", "followup_report"}
            or bool(data.get("sick_rows") or data.get("active_cows"))
        )
        has_collection = (
            any(isinstance(v, list) and v for v in active.values())
            or bool(
                data.get("sick_rows")
                or data.get("rows")
                or data.get("cows_list")
                or data.get("events")
                or data.get("withdrawals")
                or data.get("open_tasks_rows")
            )
        )
        if not health_ctx and not has_collection:
            return None

        # A fresh filtered/general herd question ("كم بقرة حامل", "كم بقرة في
        # المزرعة") must go to the live compositional query, not be answered from
        # the previous sick-cow cache.  A pronoun ("عددهم", "لها", "them", …)
        # still marks a genuine follow-up.
        pronoun_ref = re.search(
            r"(?:هم|هن|لهم|لها|منهم|منها|\bthem\b|\bthese\b|\bthose\b|\bces\b|\bcelles?\b|\bles\b|"
            r"last one|اخر|الاخيره|السابقه|رقمها|تقريرها|اسمها|حالتها|علاجها)",
            norm,
        )
        if not pronoun_ref and re.search(
            r"(?:حامل|حوامل|جافه|جافات|حلوب|مفتوحه|pregnant|gestante|dry|tarie|lactating|ouverte|open)",
            norm,
        ):
            return None
        if not pronoun_ref and re.search(
            r"(?:في المزرعه|في المزرعة|dans la ferme|in the farm|au total|in total|how many cows|combien de vaches)",
            norm,
        ):
            return None

        plural_ref = re.search(
            r"(?:المريض|المريضات|المرضى|البقر|الابقار|بقرة|بقر|الحيوانات|المعنيه|المعنية|الحالات|الحرجه|الحرجة|الاسماء|الأسماء|ارقام|أرقام|"
            r"\bcelles?\b|\bces\b|\bvaches?\b|\bmalades?\b|\banimals?\b|\bthem\b|\bthese\b|\bthose\b|\bsick cows?\b|لها|لهم|هم|هن|\bleur\b|\bles\b)",
            norm,
        )
        singular_ref = re.search(
            r"(?:رقمها|رقمه|اسمها|اسمه|تقريرها|تقريره|حالتها|حاله|علاجها|علاجه|اعرضها|اظهرها|اعطنيها|هاتها|"
            r"آخر|اخر|الاخيره|السابقه|المريضه|المريضة|البقرة|بقرة|\bvache\b|"
            r"\bderniere\b|\bdernier\b|\bprecedente\b|\bprecedent\b|\bits\b|\bit\b|\bson\b|\bsa\b|last one|last one's)",
            norm,
        )
        health_ref = re.search(
            r"(?:المريض|المريضات|المرضى|البقر|الابقار|بقرة|بقر|الحيوانات|المعنيه|المعنية|الحالات|الحرجه|الحرجة|"
            r"malades?|vaches?|animals?|sick cows?|celles?|ces|them|these|those|لها|لهم|هم|هن)",
            norm,
        )
        action_word = re.search(
            r"(?:ماهي|ما هي|ما|اعطيني|اعطني|اعرض|اظهر|كم|تفاصيل|اكثر|جدول|علاج|تقرير|حالات|الحرجة|الحرجه|المعنية|المعنيه|الحيوانات|البقرات|ارقام|أرقام|اسماء|أسماء|رقم|اسم|"
            r"donne|affiche|montre|combien|details|table|give|show|how many|treatment|list|report|names?|ids?|number|num[ée]ro)",
            norm,
        )
        # Explicit follow-up phrases let a health context answer "how many are
        # there?" / "donne-moi les numéros" without hijacking a fresh request
        # such as "montre la composition du troupeau".
        followup_action = re.search(
            r"(?:كم عددهم|كم عددها|كم هم|كم هن|combien sont|how many are there|how many of them|"
            r"donne moi les numeros|donne-moi les numeros|اعطيني الارقام|اعطني الارقام|ماهي ارقام|"
            r"show me the ids|اعرضهم|اظهرهم|show them|afficher les|montre les)",
            norm,
        )
        if not (
            plural_ref
            or singular_ref
            or (health_ctx and (health_ref or followup_action))
        ):
            return None
        # A report word without a reference/action is a fresh request, not a follow-up.
        if re.search(r"(?:تقرير|rapport|report|bilan)", norm) and not (
            singular_ref or plural_ref or health_ref
        ):
            return None

        last_one = bool(
            re.search(
                r"(?:آخر|اخر|الاخيره|السابقه|last one|dernier|derniere|precedent|precedente)",
                norm,
            )
        )
        report_word = bool(re.search(r"(?:تقرير|rapport|report|bilan|fiche)", norm))
        possessive_report = bool(
            re.search(
                r"(?:تقريرها|تقريره|rapport de la|rapport du|report of the|its report|son rapport|sa fiche)",
                norm,
            )
        )
        if report_word and (last_one or possessive_report):
            return "report"
        if re.search(r"(?:كم|combien|how many|عدد|عددهم|عددها|عدده)", norm):
            return "count"
        if re.search(r"(?:علاج|traitement|treatment)", norm):
            return "treatment"
        if re.search(r"(?:جدول|tableau|table|اعرض|اظهر|afficher|affiche|show|montre)", norm):
            return "table"
        if re.search(
            r"(?:ارقام|اسماء|ids?|names?|num[ée]ros?|numbers?|donne|give|list|liste|اعطيني|اعطني|ماهي|ما هي|رقم|اسم)",
            norm,
        ):
            return "ids"
        if re.search(
            r"(?:تفاصيل|details|plus|اكثر|more|تقرير|حالات|الحرجة|الحرجه|المعنية|المعنيه|الحيوانات)",
            norm,
        ):
            return "details"
        if action_word or plural_ref or singular_ref or health_ref:
            return "details"
        return None


    def _followup_columns(self, lang: str, kind: str) -> list[str]:
        if kind == "treatment":
            return [
                self._loc(lang, "رقم البقرة", "N°", "ID"),
                self._loc(lang, "العلاج", "Traitement", "Treatment"),
            ]
        return [
            self._loc(lang, "رقم البقرة", "N°", "ID"),
            self._loc(lang, "الحالة الصحية", "État", "Condition"),
            self._loc(lang, "العلاج / الملاحظة", "Traitement / Note", "Treatment / Note"),
        ]


    def _followup_rows(
        self,
        rows: list[Any],
        kind: str,
        lang: str,
        fallback_date: Any,
    ) -> list[list[str]]:
        out: list[list[str]] = []
        for row in rows:
            if not isinstance(row, dict):
                out.append([str(row)])
                continue
            cow = str(row.get("cow_id") or row.get("id") or row.get("number") or "—")
            condition = str(row.get("symptom") or row.get("condition") or row.get("status") or "—")
            treatment = str(row.get("treatment") or "—")
            if kind == "treatment":
                out.append([cow, treatment])
            else:
                out.append([cow, condition, treatment])
        return out


    _FOLLOWUP_COLLECTION_ORDER = (
        "sick_cows", "cows_list", "events", "withdrawals", "open_tasks",
    )


    @staticmethod
    def _followup_item_id(item: Any) -> str:
        if isinstance(item, dict):
            return str(
                item.get("cow_id")
                or item.get("id")
                or item.get("number")
                or item.get("animal_id")
                or item.get("tag")
                or "—"
            )
        return str(item)


    def _followup_collection(
        self,
        text: str,
        mem: dict[str, Any],
        data: dict[str, Any],
        last_action: str,
    ) -> str:
        """Pick which cached collection a follow-up refers to."""
        norm = normalize_for_nlu(text)
        active = mem.get("active_collections") or {}
        if re.search(r"(?:احداث|حدث|event)", norm):
            return "events"
        if re.search(r"(?:مهام|مهمه|task)", norm):
            return "open_tasks"
        if re.search(r"(?:انتظار|سحب|withdrawal)", norm):
            return "withdrawals"
        health_word = bool(
            re.search(r"(?:مريض|مرض|علاج|health|sick|malade|treatment)", norm)
        )
        last_collection = str(mem.get("last_collection") or "")
        if last_collection in self._FOLLOWUP_COLLECTION_ORDER and active.get(last_collection):
            # Keep the current collection when the user filters it ("how many of
            # them are sick?") instead of jumping to a stale sick-cow cache.
            if not health_word or last_collection in {"sick_cows", "cows_list"}:
                return last_collection
        if health_word or last_action in {"cow_health_report", "followup_report"}:
            if active.get("sick_cows") or data.get("sick_rows"):
                return "sick_cows"
        for name in self._FOLLOWUP_COLLECTION_ORDER:
            if active.get(name):
                return name
        if data.get("sick_rows"):
            return "sick_cows"
        if data.get("cows_list"):
            return "cows_list"
        if data.get("events"):
            return "events"
        if data.get("withdrawals"):
            return "withdrawals"
        if data.get("open_tasks_rows"):
            return "open_tasks"
        return "sick_cows"


    def _followup_items(
        self,
        collection: str,
        mem: dict[str, Any],
        data: dict[str, Any],
    ) -> list[Any]:
        active = mem.get("active_collections") or {}
        key_map = {
            "sick_cows": ("sick_rows", active.get("sick_cows")),
            "cows_list": ("cows_list", active.get("cows_list")),
            "events": ("events", active.get("events")),
            "withdrawals": ("withdrawals", active.get("withdrawals")),
            "open_tasks": ("open_tasks_rows", active.get("open_tasks")),
        }
        key, active_items = key_map.get(collection, ("sick_rows", None))
        items = active_items if isinstance(active_items, list) and active_items else data.get(key)
        if not items and collection == "sick_cows" and data.get("active_cows"):
            items = [{"cow_id": cow} for cow in data.get("active_cows") or []]
        if not items and data.get("tables"):
            first = data["tables"][0]
            if isinstance(first, dict) and first.get("rows"):
                items = [
                    {"cow_id": row[0]} if row else {}
                    for row in first.get("rows") or []
                ]
        return list(items or [])


    def _followup_table(
        self,
        items: list[Any],
        kind: str,
        lang: str,
        collection: str,
    ) -> tuple[list[str], list[list[str]]]:
        if collection == "sick_cows":
            return self._followup_columns(lang, kind), self._followup_rows(items, kind, lang, None)
        if collection == "cows_list":
            columns = [
                self._loc(lang, "رقم البقرة", "N°", "Tag"),
                self._loc(lang, "المجموعة", "Groupe", "Group"),
                self._loc(lang, "المرحلة", "Phase", "Phase"),
                self._loc(lang, "متوسط الحليب (7ي)", "Lait moy. (7j)", "Milk avg (7d)"),
                self._loc(lang, "الحالة الصحية", "Santé", "Health"),
            ]
            rows = [
                [
                    str(r.get("number") or r.get("cow_id") or "—"),
                    str(r.get("group") or "—"),
                    str(r.get("phase_label") or r.get("phase") or "—"),
                    str(r.get("avg_milk") if r.get("avg_milk") is not None else "—"),
                    str(r.get("health") or "—"),
                ]
                for r in items
                if isinstance(r, dict)
            ]
            return columns, rows
        if collection == "events":
            columns = [
                self._loc(lang, "التاريخ", "Date", "Date"),
                self._loc(lang, "النوع", "Type", "Type"),
                self._loc(lang, "الحيوان", "Animal", "Animal"),
                self._loc(lang, "التفاصيل", "Détails", "Details"),
            ]
            rows = [
                [
                    str(r.get("event_date") or r.get("date") or "—"),
                    str(r.get("event_type") or r.get("type") or "—"),
                    str(r.get("animal_number") or r.get("cow_id") or "—"),
                    str(r.get("details") or "—"),
                ]
                for r in items
                if isinstance(r, dict)
            ]
            return columns, rows
        if collection == "withdrawals":
            columns = [
                self._loc(lang, "رقم البقرة", "N°", "Tag"),
                self._loc(lang, "النوع", "Type", "Type"),
                self._loc(lang, "التاريخ", "Date", "Date"),
                self._loc(lang, "حتى", "Jusqu'au", "Until"),
            ]
            rows = [
                [
                    str(r.get("animal_number") or r.get("cow_id") or "—"),
                    str(r.get("event_type") or "—"),
                    str(r.get("event_date") or "—"),
                    str(r.get("withdrawal_until") or "—"),
                ]
                for r in items
                if isinstance(r, dict)
            ]
            return columns, rows
        if collection == "open_tasks":
            columns = [
                self._loc(lang, "المهمة", "Tâche", "Task"),
                self._loc(lang, "الموعد", "Échéance", "Due"),
                self._loc(lang, "التفاصيل", "Détails", "Details"),
            ]
            rows = [
                [
                    str(r.get("title") or "—"),
                    str(r.get("due_date") or "—"),
                    str(r.get("details") or "—"),
                ]
                for r in items
                if isinstance(r, dict)
            ]
            return columns, rows
        return [self._loc(lang, "القيمة", "Valeur", "Value")], [[str(i)] for i in items]


    def _followup_reply(
        self,
        text: str,
        entities: dict[str, Any],
        session_id: str,
        lang: str,
        ctx: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Answer a follow-up from the cached report instead of the fallback."""
        with self._lock:
            mem = self._session_memory.get(session_id)
            if not mem:
                return None
            kind = self._followup_kind(text, mem, entities)
            if not kind:
                return None
            data = dict(mem.get("last_data") or {})
            last_action = str(mem.get("last_action") or "")
            last_entities = dict(mem.get("last_entities") or {})
            last_group = str(mem.get("last_group") or "")
            report = mem.get("last_report") or {}
            if report:
                data = dict(report.get("data") or data)
                last_action = str(report.get("action") or last_action)
                last_entities = dict(report.get("entities") or last_entities)
                last_group = str(report.get("group") or last_group)
            collection = self._followup_collection(text, mem, data, last_action)
            items = self._followup_items(collection, mem, data)

        if not items:
            return None

        norm = normalize_for_nlu(text)
        last_one = bool(
            re.search(
                r"(?:آخر|اخر|الاخيره|السابقه|last one|dernier|derniere|precedent|precedente)",
                norm,
            )
        )
        singular = bool(
            re.search(
                r"(?:رقمها|رقمه|اسمها|اسمه|تقريرها|تقريره|حالتها|حاله|علاجها|علاجه|"
                r"اعرضها|اظهرها|اعطنيها|هاتها|\bits\b|\bit\b|\bson\b|\bsa\b|last one)",
                norm,
            )
        ) or last_one
        selected = items[-1] if last_one else (items[0] if singular and len(items) == 1 else None)
        use_items = [selected] if selected is not None else items

        title_map = {
            "sick_cows": self._loc(lang, "الأبقار المريضة", "Vaches malades", "Sick cows"),
            "cows_list": self._loc(lang, "قائمة الأبقار", "Liste des vaches", "Cows list"),
            "events": self._loc(lang, "الأحداث", "Événements", "Events"),
            "withdrawals": self._loc(lang, "فترات الانتظار", "Délais d’attente", "Withdrawals"),
            "open_tasks": self._loc(lang, "المهام المفتوحة", "Tâches ouvertes", "Open tasks"),
        }
        title = title_map.get(collection, title_map["sick_cows"])
        count_label = {
            "sick_cows": self._loc(lang, "عدد الأبقار المريضة", "Nombre de vaches malades", "Number of sick cows"),
            "cows_list": self._loc(lang, "عدد الأبقار", "Nombre de vaches", "Number of cows"),
            "events": self._loc(lang, "عدد الأحداث", "Nombre d’événements", "Number of events"),
            "withdrawals": self._loc(lang, "عدد فترات الانتظار", "Nombre de délais d’attente", "Number of withdrawals"),
            "open_tasks": self._loc(lang, "عدد المهام المفتوحة", "Nombre de tâches ouvertes", "Number of open tasks"),
        }.get(collection, self._loc(lang, "العدد", "Nombre", "Count"))

        columns: list[str] = []
        table_rows: list[list[str]] = []
        out_tables: list[dict[str, Any]] = []

        if kind == "count":
            n = len(use_items)
            health_count = bool(re.search(r"(?:مريض|مرض|sick|malade)", norm))
            if health_count and collection != "sick_cows":
                count_label = self._loc(
                    lang,
                    "عدد الأبقار المريضة",
                    "Nombre de vaches malades",
                    "Number of sick cows",
                )
                filtered = [
                    r
                    for r in use_items
                    if isinstance(r, dict)
                    and re.search(
                        r"(?:مريض|مرض|sick|malade|health|condition|symptom)",
                        str(r.get("health") or r.get("symptom") or r.get("condition") or ""),
                        re.IGNORECASE,
                    )
                ]
                if filtered:
                    n = len(filtered)
            reply = self._loc(
                lang,
                f"{count_label}: {n}",
                f"{count_label} : {n}",
                f"{count_label}: {n}",
            )
            count = n
        elif kind == "report":
            if selected is None:
                return None
            cow_id = self._followup_item_id(selected)
            meta = self._intents_by_name.get("cow_lookup") or {
                "action_id": "lookup_cow",
                "templates": {},
            }
            report_entities = dict(entities)
            report_entities["cow_id"] = cow_id
            report_ctx = dict(ctx)
            report_ctx["lang"] = lang
            try:
                reply, report_data = farm_actions.lookup_cow(report_entities, meta, report_ctx)
            except Exception:
                return None
            out_data = dict(report_data or {})
            out_data.setdefault("intent", "cow_lookup")
            out_data.setdefault("group", "herd")
            out_data.setdefault("entities", report_entities)
            out_data.setdefault("lang", lang)
            out_data.setdefault("quick_actions", [])
            return {
                "reply": reply,
                "action": "lookup_cow",
                "data": out_data,
                "confidence": 0.95,
            }
        else:
            columns, table_rows = self._followup_table(use_items, kind, lang, collection)
            if not table_rows:
                return None
            if kind == "ids":
                ids = [self._followup_item_id(r) for r in use_items]
                if selected is not None:
                    reply = self._loc(
                        lang,
                        f"رقم البقرة: {ids[0]}",
                        f"Numéro de la vache : {ids[0]}",
                        f"Cow ID: {ids[0]}",
                    )
                else:
                    joined = "، ".join(ids) if lang == "ar" else ", ".join(ids)
                    reply = self._loc(
                        lang,
                        f"الأرقام: {joined}",
                        f"Numéros : {joined}",
                        f"IDs: {joined}",
                    )
            else:
                lead = {
                    "treatment": self._loc(lang, "علاجات الأبقار من التحليل السابق:", "Traitements des vaches de l’analyse précédente :", "Treatments from the previous report:"),
                    "table": self._loc(lang, "هذه القائمة من التحليل السابق:", "Voici la liste de l’analyse précédente :", "Here is the list from the previous report:"),
                }.get(kind, self._loc(lang, "هذه التفاصيل من التحليل السابق:", "Voici les détails de l’analyse précédente :", "Here are the details from the previous report:"))
                reply = lead
            out_tables = [{"title": title, "columns": columns, "rows": table_rows}]

        if kind != "count":
            count = len(table_rows)
        body_rows = "".join(
            "<tr>" + "".join(f"<td>{self._esc_cell(cell)}</td>" for cell in row) + "</tr>"
            for row in table_rows
        )
        body_head = "".join(f"<th>{self._esc_cell(col)}</th>" for col in columns)
        body_html = (
            f"<p>{self._esc_cell(reply)}</p>"
            + (
                f'<div class="table-wrap"><table class="t"><thead><tr>{body_head}</tr></thead>'
                f"<tbody>{body_rows}</tbody></table></div>"
                if columns and table_rows
                else ""
            )
        )
        card = {
            "badge": self._loc(lang, "السياق", "Contexte", "Context"),
            "title": title,
            "subtitle": last_action,
            "summary": reply,
            "fields": [
                {"label": self._loc(lang, "العدد", "Nombre", "Count"), "value": str(count)},
            ],
        }
        return {
            "reply": reply,
            "action": "followup_report",
            "data": {
                "status": "ok",
                "intent": "followup_report",
                "group": str(data.get("group") or last_group or last_action or "followup_report"),
                "card": card,
                "tables": out_tables,
                "sick_rows": items if collection == "sick_cows" else [],
                "active_cows": [self._followup_item_id(r) for r in items],
                "entities": {**last_entities, **dict(entities)},
                "lang": lang,
                "print_doc": {
                    "title": title,
                    "subtitle": last_action,
                    "body_html": body_html,
                    "chart": None,
                    "landscape": False,
                },
                "quick_actions": [],
            },
            "confidence": 0.95,
        }
