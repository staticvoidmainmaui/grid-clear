# Model

## Houses
- **Design house:** the AWS RoboMaker Small House occupancy map (5 cm, Nav2-ready, MIT-0) with 9 hand-placed nodes on
  free cells and door edges between them.
- **Held-out houses:** 20 ProcTHOR test houses (5–10 rooms, Apache-2.0), loaded from JSON (no Unity needed). *W* and
  the policies are re-solved per house; nothing is learned.

## State space
- Patrol state *s = (v, b, ρ)*: node, battery, pending fetch request: **396 states**.
- One response MDP per fall room *j*, state *(v, b, phase)*: **198 states** each.
- Doors block with probability *q* per step. With a free blocked try (`blocked_cost = 0`) the response is
  almost-sure, not sure.

## Hard tier (guarantees)
- *R_j* = almost-sure attractor (nested fixed point) for "reach *j*, then the dock, never stranded".
- *W* = greatest fixed point inside ⋂ *R_j*. The shield keeps patrol in *W*.
- On a fall the robot switches to the reach strategy: the SSP-optimal action among those that stay in *R_j*. A
  positive step cost makes the policy proper, so *j* is reached with probability 1.

## Soft tier (usefulness)
- Discounted value iteration (γ = 0.95) over shielded actions maximizes fetches.
- Risk-aware variant: each fetch also earns λ × the resident's walking risk it avoids, plus a readiness term μ for
  waiting near likely fall rooms.

## MaxSat fallback
Outside *R_j*, value iteration with γ = 1 maximizes Pr(reach *j*, then dock). With `blocked_cost = 1`, *W* is empty
at every battery size and MaxSat gives about 0.9997 from the dock.

## Simulator and monitors
`gridclear/sim.py` (batch) and `web/app.js` (live) share the same step rules. LTL runtime monitors check every run:

| Monitor | Formula | Meaning |
|---|---|---|
| M1 | G(b > 0 ∨ dock) | never stranded |
| M2 | G(fall_j → F at_j) | every fall reached |
| M3 | G(at_j → F dock) | back to the dock after a response |
| M4 | G(patrol → s ∈ W) | shield held while patrolling |

## Fall prior (use case)
The resident is an older adult with a walker, just home from the hospital. A toe-contact table gives the chance
that a toe catches an obstacle on one stride, by obstacle height (about 1 in 578 strides touch a 1 cm obstacle;
Frontiers in Human Neuroscience 2014, doi:10.3389/fnhum.2014.00243; table in `homeclear_contact_table/`).
Each furniture model maps to a hazard kind and height; a room's prior is (sum of per-stride contact chances) ×
(strides per day in that room).

| Hazard | Height | Per stride | Source |
|---|---|---|---|
| cord | 5 mm | 2.41e-4 | table |
| rug edge | 10 mm | 1.68e-3 | table |
| bath mat | 15 mm | 3.02e-3 | table |
| chair narrowing | 12.5 mm equiv. | 2.42e-3 | assumption |
| clutter | 20 mm | 3.81e-3 | assumption |
| toy | 30 mm | 4.42e-3 | assumption |
| room floor (thresholds) | 5 mm | 2.41e-4 | assumption |

`python run.py prior` writes `out/prior.csv` and `out/prior_hazards.csv`. *W* depends only on which rooms have
π > 0, not on the values, so the safe set and heatmap do not change with the prior.

## Limits
- **L1, free waiting.** If a blocked try costs battery, no state is safe; only MaxSat remains.
- **L2, eventual, not a deadline.** A door can stay blocked arbitrarily long.
- **L3, recovery gap.** Right after a response the robot may be below *W* while recharging; a second fall then has
  no probability-1 guarantee. Every stranding of a shielded robot happens here (1 of 200 risk-blind runs; 37 of
  8000 runs in the fat-tail study).
- **L4, forced blocks.** The guarantee assumes doors block at random. A door held shut on purpose is outside the model
  (viewer button *Force block*). With a free blocked try the robot just waits (0 of 232 starts strand); with a costly
  one it can strand.
- ProcTHOR houses have no rugs, so no rug-edge hazards. Medication timing (LTL product) and escorting are not built.
