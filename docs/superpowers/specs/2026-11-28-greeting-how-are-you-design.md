# Greeting "How are you" + Farm Status Suggestion — Short Design

**Date:** 2026-11-28
**Status:** Approved

## Intent and why

The phone/server assistant recognizes literal hellos (مرحبا، أهلا، bonjour…) at 100%, but "كيف حالك" falls to fallback (57%) and "كيف الحال" produces a wrong did-you-mean. The user wants these recognized as greetings, and the greeting response to offer showing the farm's status when asked how things are going.

## Goals

- "كيف حالك" / "كيف الحال" and equivalents (fr/en) classify as `greeting`.
- Greeting reply offers the farm status (one sentence + quick action button).

## Non-goals

- No new intent; no changes to other handlers.
- No UI changes (phone/server render quick_actions already).

## Approaches

1. **New `how_are_you` intent** — rejected: greeting already exists; a second intent splits training data and needs new templates/responds files.
2. **Extend `greeting` intent + handler** (picked) — add phrasings to the existing intent's examples and one sentence/button to the existing handler. Cheapest, follows the established pattern.
3. **Pure UI change** — rejected: classification is the actual failure; UI already renders quick_actions.

## The change (all inside `server/asstant/`)

1. `dataset/bot_knowledge.json` — append to `greeting.examples`: كيف حالك، كيف الحال، كيفك، كيف الأحوال، شنو أحوالك، comment ça va، ça va، how are you، how's it going، how are things.
2. `dataset/{arabic,french,english}/training.json` — same phrasings under `greeting`.
3. `farm_actions.py:greeting()` — reply gains one localized sentence offering the status; quick_actions gains a primary "حالة المزرعة / État de la ferme / Farm status" button targeting «عرض تقرير المزرعة» / «bilan du troupeau aujourd'hui» / "give me a quick farm overview" (existing farm_report examples).
4. Rebuild `assistant.bin` (`python scripts/build_jev_router.py`), validate, run `tests/test_farm_assistant.py`.

## Constraints

- Update-surface rule: `asstant/` only. No new dependencies. Reply via `_loc`/existing `_lbl` helpers.