<div align="center">

# 🏠 grid-clear

### A home robot that is *guaranteed* to never strand and to reach every fall,<br>while still doing as many useful fetches as possible.

<p>
<img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
<img alt="NumPy" src="https://img.shields.io/badge/NumPy-013243?logo=numpy&logoColor=white">
<img alt="Matplotlib" src="https://img.shields.io/badge/Matplotlib-11557C">
<img alt="ROS 2 Humble" src="https://img.shields.io/badge/ROS%202-Humble-22314E?logo=ros&logoColor=white">
<img alt="Nav2" src="https://img.shields.io/badge/Nav2-navigation-22314E?logo=ros&logoColor=white">
<img alt="Gazebo" src="https://img.shields.io/badge/Gazebo-11-F58113">
<img alt="TurtleBot3" src="https://img.shields.io/badge/TurtleBot3-Waffle%20Pi-2E8B57">
<img alt="JavaScript" src="https://img.shields.io/badge/Viewer-JavaScript-F7DF1E?logo=javascript&logoColor=black">
<img alt="LaTeX" src="https://img.shields.io/badge/Report-IEEE%20LaTeX-008080?logo=latex&logoColor=white">
<img alt="pytest" src="https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white">
</p>

<img src="docs/media/nav2_door_blocked.gif" width="760" alt="TurtleBot3 on Nav2 in the AWS Small House: a fall in the study, a door held shut, the robot detours and reaches the fall">

<sub>TurtleBot3 + Nav2 in Gazebo running the verified policy: a fall in the study, the hall door held shut, the robot waits it out, reaches the fall, and returns to the dock.</sub>

</div>

---

## What it is

An assistive robot shares a house with an older adult who walks with a walker. It fetches things, must reach the
resident after a fall, and must never run out of battery away from its dock. **grid-clear** turns that into a
Markov decision process over the house and *proves* the safety part instead of hoping for it:

- **Safe set with a probability-1 guarantee.** An almost-sure attractor computes the set *W* of states from which
  every possible fall room, and then the dock, is reached with probability 1, even though doors block at random.
- **Shield + optimizer.** A shield keeps patrol inside *W*; inside it, value iteration maximizes useful fetches,
  optionally weighted by a fall-risk prior so the robot waits near the rooms where falls are most likely.
- **Graceful fallback.** When no state is safe, a MaxSat solver gives the best achievable probability instead.
- **Runtime monitors.** Four LTL monitors (never stranded, every fall reached, back to dock, shield held) check
  every run, in simulation and on the robot.
- **Evidence-based fall risk.** Room risk comes from a toe-contact model of obstacle heights (rugs, cords, mats)
  for walker users, mapped onto the furniture of the house.
- **Same policy on a real robot stack.** The policy and monitors run unchanged on TurtleBot3 + Nav2 in Gazebo, one
  graph edge per navigation goal, so Nav2 never takes a route the model did not plan.

## Results

| | |
|---|---|
| Safe set *W* (AWS Small House, B = 10) | **204 of 396** patrol states |
| Shielded risk-aware robot, 200 runs | **0 strandings, 0 monitor violations**, every fall answered |
| Greedy robot without the shield | stranded in **199 / 200** runs |
| Risk-aware vs risk-blind waiting | mean response **2.80 vs 3.07 steps** (p95 5 vs 6), slightly more fetches |
| 20 unseen ProcTHOR houses (5–10 rooms) | a safe set exists in **all 20** from B = 7, solved in < 0.12 s each |
| Nav2 in Gazebo, doors open | **100 / 100** single-edge hops succeed |
| Demo scenarios on Nav2 | **4 / 4** give the same monitor verdicts as the model |

Known limits are measured, not hidden: a fall during the short recharge window right after a response has no
probability-1 guarantee (all strandings of the shielded robots happen there), and a door held shut on purpose is
outside the model. See [docs/model.md](docs/model.md#limits).

<p align="center">
<img src="docs/media/viewer.png" width="860" alt="Browser viewer: house map shaded by the minimum battery needed to be in W, live state, LTL monitors">
<br><sub>Browser viewer: the house shaded by the battery needed to stay safe, live robot state and the four LTL monitors.</sub>
</p>

## Quick start

```bash
pip install -r requirements.txt
python run.py all            # solve, simulate, sweep, held-out houses, viewer data, report kit (~2 min)
```

Then open `web/index.html` (double-click; all data is embedded). Pick a scenario under the map and press
**Run scenario**, or **Run all presets** to check all 11 at once.

| Command | What it does |
|---|---|
| `python run.py solve` | compute *W*, minimum battery per room, state counts |
| `python run.py sim` | 4 policies × 200 runs → `out/metrics.csv` |
| `python run.py tails` | risk-aware vs risk-blind under a correct and wrong fall prior |
| `python run.py heldout` | re-solve 20 unseen ProcTHOR houses |
| `python run.py scenarios` | run the scenario bundle headless |
| `python -m pytest` | 30 tests |

Parameters: `--B 10 --kappa 2 --q 0.2 --blocked-cost 0 --p-u 0.02 --p-r 0.15`.

**On the robot stack** (Ubuntu 22.04 / WSL2, ROS 2 Humble): `bash ros/setup_wsl.sh` once, then
`. ros/env.sh && ros2 launch ros/launch/gridclear_sim.launch.py` and `python3 run.py nav2 --demo-all --record`.
Details in [ros/README.md](ros/README.md).

## Repository

```
gridclear/    model: house graph, fall prior, MDP, attractor + shield, value iteration, MaxSat, simulator, monitors
web/          browser viewer and scenario bundle
ros/          Nav2 launch, parameters, waypoints, overhead recorder
assets/       AWS Small House map, ProcTHOR sample
tests/        unit, scenario and design tests
docs/         model, scenarios, report kit
```

## More

- [docs/model.md](docs/model.md): the model, fall prior, assumptions and limits
- [docs/scenarios.md](docs/scenarios.md): the scenario bundle and how runs are judged
- [docs/report.md](docs/report.md): figures, tables and the IEEE report kit
- [ros/README.md](ros/README.md): TurtleBot3 + Nav2 backend, calibration and clips

<sub>Data: AWS RoboMaker Small House (MIT-0), ProcTHOR-10k (Apache-2.0), toe-contact table from Frontiers in Human
Neuroscience 2014 (doi:10.3389/fnhum.2014.00243).</sub>
