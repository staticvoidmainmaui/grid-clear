# Scenario bundle

Eleven seeded scenarios in `web/scenarios.js`, each tied to a thesis claim and checked automatically. Run them in the
viewer (box under the map: **Run scenario** / **Run all presets**) or headless with `python run.py scenarios`
(writes `out/scenarios.csv`).

## Claims

| Claim | Meaning |
|---|---|
| T1 | never stranded (probability 1) |
| T2 | every fall reached, then the dock (probability 1) |
| L1 | probability 1 needs free waiting |
| L2 | eventual response, not a deadline |
| L3 | recovery gap |
| L4 | forced door blocks are outside the model |

Each scenario has a **role**: `supports` (ours meets the claim), `contrast` (a baseline fails, showing why the
shield is needed) or `limit` (documents where the guarantee does not apply).

## How a run is judged

1. **Reproduced:** every `expect` line held, so the experiment went as predicted.
2. **Objectives:** never stranded (M1), fall reached (M2), back to dock (M3), shield held (M4), guarantee available
   (MaxSat = 1), shown regardless of what was expected. The greedy contrast run reproduces but shows a red M1.
3. **Meaning:** one sentence tying the outcome to the claim.

## Writing your own

```
start kitchen 4
at 1 fall bedroom
at 3 block hall_arch 6
steps 30
expect M1 ok; stranded no; answered>=1
```

The full syntax is in the viewer's collapsible note. **Copy table (Markdown / LaTeX)** exports the last
*Run all*; **Save map PNG** saves the current map as a figure.
