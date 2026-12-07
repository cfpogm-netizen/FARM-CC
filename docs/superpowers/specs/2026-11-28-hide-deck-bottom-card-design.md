# Hide stacked cards behind the top card in the assistant deck

## Intent & why
When an assistant reply produces 2+ cards (summary, advices, chart, tables), they render as a
stacked deck (`gt-deck`). The card behind the top one is offset down 9px at ~97% scale, so its
content (e.g. numbers from a table) peeks out at the bottom. Users find this confusing — they
read numbers that belong to a card they are not looking at.

## Goals / non-goals
- Goal: only the top card is visible; the next card is revealed by swiping (or arrows/dots/tabs).
- Goal: keep the existing swipe/slide animation, counter, dots, tabs, RTL behavior unchanged.
- Non-goal: do not change the deck's height/layout (hidden slides keep occupying space so the
  swipe animation and stage height stay the same).
- Anti-goal: no partial sliver of the bottom card may remain visible.

## Approach
Chosen (only sensible one): CSS-only change in `server/webui/static/app.css`.
Rejected: removing the stacked slides from the DOM (would break the slide transition), and
`display: none` on hidden slides (would collapse the stage height and change layout).

## Implementation
In `.gt-deck-slide[data-depth="1"|"2"|"3"]`: set `opacity: 0` and remove the `translate3d(0, Npx, 0)`
offset (keep the scale so the incoming slide still animates smoothly). `data-depth="0"` is untouched.

## Verification
Open the webui, trigger a reply with 2 cards (e.g. ask the assistant something that returns a
summary + table), confirm no sliver of the second card is visible, then swipe / press the next
arrow and confirm the second card slides in fully.