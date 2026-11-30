# grid-clear: household robot with a probability-1 fall response (work in progress)

A TurtleBot3-style home robot patrols a house graph, fetches things, and responds to falls of an elderly resident. Falls are drawn from a HomeClear fall-risk prior.

## Quick start
```bash
pip install -r requirements.txt
python run.py all        # solve, figures, 4-policy sim, held-out sweep, viewer data (~1 min)
```
Then open `web/index.html` by double-clicking it (all data is embedded). If your browser blocks `file://`, run `cd web && python -m http.server 8765` and open http://127.0.0.1:8765.

| Command | Output |
|---|---|
| `python run.py solve` | \|W\|, min battery per room, state counts |
| `python run.py figures` | **Fix 2**: `out/figA_heatmap.png`, `out/figB_sweep.png`, `out/sweep.csv` |
| `python run.py sim` | `out/metrics.csv` (4 policies × 200 runs) |
| `python run.py heldout` | `out/heldout.csv`, `out/figC_heldout.png` (ProcTHOR) |
| `python run.py export` | `web/data.js` for the viewer |
| `python -m pytest tests` | sanity checks (10 tests) |

### Scenario bundle (viewer, below the map)
There are 9 seeded presets in `web/scenarios.js`, one per slide claim. Each one checks its expected outcome automatically:
1. Probability-1 response
2. Door blocked mid-response
3. Greedy stranded
4. Shielded recovery
5. W empty → MaxSat
6. Recovery gap
7. Tight-battery heatmap
8. Held-out ProcTHOR
9. Long random run

Use **Run scenario** for one preset or **Run all presets** for the whole bundle. You can also edit the text box to write your own, e.g. `at 3 fall kitchen`, `at 1 block hall_arch 6`, `expect M2 ok; stranded no`.

Flags: `--B 10 --kappa 2 --q 0.2 --blocked-cost 0 --p-u 0.02 --p-r 0.15`

## Model (instructor comments addressed)
- **Houses**
  - Main (design): the **AWS RoboMaker Small House** occupancy map (5 cm, Nav2-ready, MIT-0), with 9 hand-placed nodes on free cells. This replaces the SLAM step.
  - Held-out: **20 ProcTHOR test houses** (5–10 rooms, Apache-2.0), loaded from JSON with no Unity needed.
- **State space:** patrol s = (v, b, ρ) has **396 states**. Each fall room j has a response MDP (v, b, phase) with 198 states. This fits the suggested 100–500 range.
- **Doors** are blocked with probability q each step. With blocked_cost = 0, the response is *almost-sure*, not sure.
- **Hard tier** (comment 1: staying in W ≠ reaching):
  - R_j = almost-sure attractor (nested fixed point) for "reach j, then dock, never stranded".
  - W = greatest fixed point inside ⋂_j R_j, and the shield keeps the robot in W.
  - On a fall the robot **switches to the reach strategy**: the SSP-optimal action among actions that stay in R_j. Positive step cost makes that policy proper, so the robot reaches j with probability 1.
- **Soft tier:** discounted value iteration over shielded actions.
  - Scenario (b) adds λ × resident-risk-avoided to each fetch, plus a readiness term μ.
- **Fix 1:** outside R_j, MaxSat value iteration with γ = 1 maximizes Pr(reach j, then dock).
- **Simulator** (comment 2: no GAMMS): custom graph sim in `gridclear/sim.py`, plus the live browser sim in `web/app.js`. LTL runtime monitors M1–M4 check every run.

## Findings so far (B=10, κ=2, q=0.2)
- W covers 204 of 396 patrol states. Min battery to be in W is 4 at the dock and 6 in the far rooms. W = ∅ for B ≤ 3.
- **blocked_cost = 1 makes W empty at every B.** Repeated blocking can drain the battery, so only MaxSat (about 0.99 from the dock at B ≥ 8) is available. This is the Fix 1 story.
- Shielded policies: 0 stranded, 0 monitor violations, 0 unanswered falls in 200 runs. Greedy (no shield): stranded in 198/200 runs.
- Risk-aware vs risk-blind: mean response 2.86 vs 3.08 steps, with slightly more fetches.
- **Limit found:** after a response the robot can return to the dock *below* W, and a fall during that recovery window has no probability-1 guarantee. It happened 4–10 times in 200 runs. This is logged as `falls_in_recovery`.

## Honest caveats
- The HomeClear prior (`gridclear/prior.py`) is a **stub** with placeholder constants. The real numbers come from the earlier report.
- "Held-out" means the pipeline and parameters are tested on unseen houses. W and the policy are **re-solved per house** (model-based); nothing is learned.
- ProcTHOR has no rugs, so its houses have no rug-edge hazards.
- Meds (LTL product) and Escort are **not built**. See the GitHub feature issues.

## Layout
`gridclear/` house · prior · mdp · hard · soft · maxsat · solve · sim · monitors · figures · export · houses/{aws_small_house, procthor}
`web/` viewer · `assets/` AWS map, ProcTHOR sample · `ros/` Nav2 notes · `tests/`
