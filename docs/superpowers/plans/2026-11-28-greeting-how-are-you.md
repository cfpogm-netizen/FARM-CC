# Greeting "How Are You" + Farm Status Suggestion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The assistant recognizes "كيف حالك" / "كيف الحال" and equivalents as greetings, and the greeting response offers to show the farm's status.

**Architecture:** Extend the existing `greeting` intent with how-are-you phrasings (bot_knowledge.json + per-language training.json) and extend the `greeting` handler in farm_actions.py with one status-offering sentence and a primary "Farm status" quick action. Rebuild assistant.bin.

**Tech Stack:** Python 3, JSON datasets, pure-NumPy bundle build (`scripts/build_jev_router.py`).

**Spec:** `server/docs/superpowers/specs/2026-11-28-greeting-how-are-you-design.md`

## Global Constraints

- All edits inside `server/asstant/` only (update-surface rule).
- Handler signature unchanged: `greeting(entities, intent_meta, context) -> (reply, data)`.
- Reply/labels localized via existing `_lbl(en, fr, ar, lang)` / `_loc`-style helpers in farm_actions.py.
- No new dependencies. No UI changes (quick_actions already render on phone + server).

## Review Focus

- "كيف حالك" with a DB in context must classify `greeting`, not fallback/did-you-mean (Task 2 test).
- Existing greeting transcript tests ("اهلا") must stay green (Task 1 suite run).
- The new quick action's target must be an existing farm_report example so tapping it classifies (Task 1 test asserts target text is in farm_report examples).

---

### Task 1: Greeting handler — status sentence + quick action

**Files:**
- Modify: `asstant/farm_actions.py` (`greeting`, ~line 1185)
- Test: `server/tests/test_farm_assistant.py` (add one test)

**Interfaces:**
- Consumes: `_lbl(en, fr, ar, lang)`, `_render(intent_meta, "ok", lang, {})` — both exist.
- Produces: greeting reply containing a status offer; `data["quick_actions"]` with a primary item whose `target` is `"give me a quick farm overview"` (en) / `"bilan du troupeau aujourd'hui"` (fr) / `"عرض تقرير المزرعة"` (ar).

- [x] **Step 1: Write the failing test** in `tests/test_farm_assistant.py` (class `AssistantHandlerTests`, which has `self._ask`):

```python
def test_greeting_offers_farm_status(self) -> None:
    res = self._ask("كيف حالك", lang="ar")
    self.assertEqual(res["action"], "greeting", res)
    qa = res["data"].get("quick_actions") or []
    self.assertTrue(qa, res)
    self.assertEqual(qa[0].get("kind"), "ask")
    self.assertIn("المزرعة", qa[0].get("label", ""))
    farm_examples = ["عرض تقرير المزرعة", "ملخص الأبقار الحوامل والمرضى",
                     "تقرير حالة القطيع اليوم"]
    self.assertIn(qa[0]["target"], farm_examples)
```

- [x] **Step 2: Run, expect FAIL** — `python -m pytest tests/test_farm_assistant.py::AssistantHandlerTests::test_greeting_offers_farm_status -q` → FAIL (action is fallback/did_you_mean, or no quick_actions).

- [x] **Step 3: Implement** in `greeting()`: append to the reply one localized sentence — ar «هل تريد أن أعرض حالة المزرعة؟» / fr « Voulez-vous voir l'état de la ferme ? » / en "Want me to show the farm's status?" — and insert a new primary quick action `{kind: "ask", target: <farm_report example per lang>, primary: True}` before the existing three (drop `primary: True` from the Milk Graph item).

- [x] **Step 4: Run tests, expect PASS** — the new test passes; `python -m pytest tests/test_farm_assistant.py -q` fully green.

- [x] **Step 5: Commit** (skip if no git).

### Task 2: Dataset phrasings + bundle rebuild

**Files:**
- Modify: `asstant/dataset/bot_knowledge.json` (greeting examples), `asstant/dataset/{arabic,french,english}/training.json` (greeting list)
- Rebuild: `asstant/assistant.bin`

**Interfaces:** Consumes nothing; produces training data + rebuilt bundle.

- [x] **Step 1:** Append to `greeting.examples` in bot_knowledge.json and the `greeting` key of each training.json: كيف حالك، كيف الحال، كيفك، كيف الأحوال، شنو أحوالك، comment ça va، ça va، how are you، how's it going، how are things. Validate all four files load with `json.load`.

- [x] **Step 2: Rebuild** — `python scripts/build_jev_router.py` (system python; no .venv on this machine). Expected: "Done in …s", encrypted=True.

- [x] **Step 3: Verify classification** — `python -c "from asstant.farm_bot import FarmAssistant; b=FarmAssistant(); print(b.ask('كيف حالك', context={'lang':'ar'})['action'], b.ask('كيف الحال', context={'lang':'ar'})['action'], b.ask('comment ça va', context={'lang':'fr'})['action'])"` → `greeting greeting greeting`.

- [x] **Step 4: Full suite** — `python -m pytest tests/test_farm_assistant.py tests/test_compare_periods.py -q` → all pass; `python -c "from asstant import validate_knowledge; print(validate_knowledge()['valid'])"` → True.

- [x] **Step 5: Commit** (skip if no git).

---

## Execution notes (2026-11-29)

- Test helper: `AssistantHandlerTests._ask` gained an optional `lang` parameter (default `"fr"`) so the new test can ask in Arabic; existing callers are unchanged.
- Build environment: system Python 3.15.0b1 crashes (`numpy.random` access violation) on this machine, so the bundle was rebuilt with `.venv\Scripts\python.exe` (Python 3.12 + all build deps). Result: `Done in 7.61s | 16.57 MB / 50 MB max | encrypted=True`.
- Full suite ran under `.venv`: `70 passed, 111 subtests passed`. `validate_knowledge()["valid"]` → `True`.
- Commit skipped: the workspace is not a git repository.
- Observed: tapping the Arabic/French quick-action targets (`عرض تقرير المزرعة`, `bilan du troupeau aujourd'hui`) yields a `clarification` ("which report?") because those phrases overlap `printable_report`; English classifies directly as `get_farm_report`. Targets kept exactly as specified.
