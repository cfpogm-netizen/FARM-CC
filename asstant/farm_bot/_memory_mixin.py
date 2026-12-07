"""Cross-turn memory buffer."""
from __future__ import annotations

import re
from typing import Any

from ._common import dialogue_planner

class _MemoryMixin:
    def _remember_turn(
        self,
        session_id: str,
        user_message: str,
        result: dict[str, Any],
    ) -> None:
        """Persist a sliding window of turns plus working memory & active collections."""
        data = result.get("data") or {}
        last_data = {k: data[k] for k in self._FOLLOWUP_KEEP_KEYS if k in data}
        with self._lock:
            mem = self._session_memory.setdefault(
                session_id,
                {
                    "turns": [], "last_action": "", "last_data": {},
                    "last_entities": {}, "last_group": "", "last_report": {},
                    "active_collections": {}, "active_timeframe": {}, "mentioned_counts": {},
                    "last_user": "", "last_assistant": "", "last_question": "",
                    "last_collection": "",
                },
            )
            mem["turns"].append({"role": "user", "text": str(user_message or "")})
            mem["turns"].append(
                {
                    "role": "assistant",
                    "text": str(result.get("reply") or ""),
                    "action": str(result.get("action") or ""),
                }
            )
            max_turns = max(1, int(self._MEMORY_TURNS)) * 2
            if len(mem["turns"]) > max_turns:
                mem["turns"] = mem["turns"][-max_turns:]
            mem["last_user"] = str(user_message or "")
            mem["last_assistant"] = str(result.get("reply") or "")
            reply_text = str(result.get("reply") or "")
            if re.search(r"\?|؟|هل\s|تقصد|did you mean|voulez-vous|souhaitez-vous|do you want", reply_text):
                mem["last_question"] = reply_text
            else:
                mem["last_question"] = ""
            action_name = str(result.get("action") or "")
            if action_name != "fallback":
                mem["last_action"] = action_name
                mem["last_data"] = last_data
                mem["last_entities"] = dict(data.get("entities") or {})
                mem["last_group"] = str(data.get("group") or "")

            if action_name not in {
                "fallback",
                "disabled",
                "clarification",
                "did_you_mean",
                "greeting",
                "affirmative",
                "negative",
            }:
                se = self._session_entities.setdefault(session_id, {})
                inferred_domain = dialogue_planner.infer_domain_from_result(action_name, data)
                if inferred_domain:
                    se["last_domain"] = inferred_domain
                se["last_intent"] = str(data.get("intent") or action_name)
                se["last_action"] = action_name
                if data.get("operation"):
                    se["last_operation"] = str(data["operation"])
                elif action_name != "followup_report":
                    se["last_operation"] = "summary"
                if isinstance(data.get("filters"), dict):
                    se["last_filters"] = dict(data["filters"])

                turn_ents = dict(data.get("entities") or {})
                explicit_cow = data.get("cow_number") or turn_ents.get("cow_id") or data.get("cow_id")
                if explicit_cow:
                    se["last_cow_id"] = data.get("cow_id") or explicit_cow
                    se["last_cow_number"] = str(data.get("cow_number") or explicit_cow)
                    se["cow_id"] = str(data.get("cow_number") or explicit_cow)
                elif not data.get("resolved_from_memory") and action_name != "followup_report":
                    se.pop("last_cow_id", None)
                    se.pop("last_cow_number", None)
                    se.pop("cow_id", None)

                explicit_group = turn_ents.get("group_id") or data.get("group_id")
                if explicit_group:
                    se["last_group_id"] = str(explicit_group)
                    se["group_id"] = str(explicit_group)
                elif not data.get("resolved_from_memory") and action_name != "followup_report":
                    se.pop("last_group_id", None)
                    se.pop("group_id", None)

                if data.get("start_date") and data.get("end_date"):
                    se["last_period"] = {
                        "code": str(data.get("period") or turn_ents.get("period") or "custom"),
                        "days": turn_ents.get("days"),
                        "start_date": str(data["start_date"]),
                        "end_date": str(data["end_date"]),
                    }
                elif data.get("period"):
                    se["last_period"] = {
                        "code": str(data["period"]),
                        "days": turn_ents.get("days"),
                    }

                if len(self._session_entities) > 200:
                    oldest_se = next(iter(self._session_entities))
                    if oldest_se != session_id:
                        self._session_entities.pop(oldest_se, None)

            if isinstance(data.get("mentioned_counts"), dict):
                mem.setdefault("mentioned_counts", {}).update(data["mentioned_counts"])
            if "cows" in data and isinstance(data["cows"], (int, float)):
                mem.setdefault("mentioned_counts", {})["cows"] = int(data["cows"])
            if "events_count" in data and isinstance(data["events_count"], (int, float)):
                mem.setdefault("mentioned_counts", {})["events"] = int(data["events_count"])

            if data.get("start_date") and data.get("end_date"):
                mem["active_timeframe"] = {
                    "start_date": str(data["start_date"]),
                    "end_date": str(data["end_date"]),
                    "period": data.get("period"),
                }

            cols = mem.setdefault("active_collections", {})
            if "events" in data and isinstance(data["events"], list):
                cols["events"] = list(data["events"])
                mem["last_collection"] = "events"
            if "sick_rows" in data and isinstance(data["sick_rows"], list):
                cols["sick_cows"] = list(data["sick_rows"])
                mem["last_collection"] = "sick_cows"
            if "cows_list" in data and isinstance(data["cows_list"], list):
                cols["cows_list"] = list(data["cows_list"])
                mem["last_collection"] = "cows_list"
            if "withdrawals" in data and isinstance(data["withdrawals"], list):
                cols["withdrawals"] = list(data["withdrawals"])
                mem["last_collection"] = "withdrawals"
            if "open_tasks_rows" in data and isinstance(data["open_tasks_rows"], list):
                cols["open_tasks"] = list(data["open_tasks_rows"])
                mem["last_collection"] = "open_tasks"

            if (
                last_data.get("sick_rows")
                or last_data.get("tables")
                or last_data.get("report")
                or last_data.get("events") is not None
                or last_data.get("cows_list") is not None
                or last_data.get("print_doc")
            ):
                mem["last_report"] = {
                    "action": action_name,
                    "data": last_data,
                    "entities": dict(data.get("entities") or {}),
                    "group": str(data.get("group") or ""),
                }
            if len(self._session_memory) > 200:
                oldest = next(iter(self._session_memory))
                if oldest != session_id:
                    self._session_memory.pop(oldest, None)
