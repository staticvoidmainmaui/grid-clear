# TurtleBot3 + Nav2 backend (Sprint 2, #10)

The **same** policy, shield and M1–M4 monitors run unchanged on TurtleBot3 + Nav2 in the AWS Small House (Gazebo).
This is a proof of concept, not a statistics source: every table and figure in the report comes from the graph sim.

## Setup (once, Ubuntu 22.04 in WSL2)

```
wsl --install -d Ubuntu-22.04                     # Windows terminal, then create the Linux user
bash ros/setup_wsl.sh --tex                       # inside Ubuntu-22.04, from the repo (/mnt/c/.../grid-clear)
```

It installs ROS 2 Humble, Nav2, TurtleBot3, Gazebo Classic 11 and `aws-robomaker-small-house-world` (ros2 branch,
built in `~/gc_ws`). `--tex` adds LaTeX + IEEEtran to compile `out/report/main.tex`. Optional:
`C:\Users\<you>\.wslconfig` with `[wsl2]` / `memory=10GB`, then `wsl --shutdown`.

## Run

```
# every Ubuntu-22.04 terminal, from the repo folder: ROS + Gazebo paths (also works in non-interactive shells)
. ros/env.sh

# terminal 1: simulator + Nav2 on our map (ready when the log says "lifecycle_manager_navigation ... active")
ros2 launch ros/launch/gridclear_sim.launch.py            # headless:=true for no Gazebo window

# terminal 2 (Ubuntu-22.04, repo folder)
python3 run.py calibrate --hops 10                        # open-door check per edge -> out/nav2/calibration.csv
python3 run.py nav2 --scenario 1 --record                 # one preset, clip in out/nav2/clips/
python3 run.py nav2 --demo-all --record                   # presets 1, 2, 4, 3 in a row
```

`out/nav2/compare.csv` puts graph and Nav2 verdicts side by side for the same seed.
After `calibrate`, `python run.py export` adds the viewer preset "q calibrated in Nav2".

## Design (why Nav2 matches the graph model)

- **One hop per goal.** Nav2 only ever receives the adjacent node's waypoint (`ros/waypoints.yaml`, map frame,
  clearance checked), never a far room, so it cannot reroute through rooms the MDP did not plan for.
- **Door blocking uses the graph's rule.** Gazebo doors stay open. The same `q_e` draw from the same RNG decides
  "blocked" *before* a goal is sent: blocked means no goal, robot stays. A real Nav2 failure is also treated as blocked
  (logged as `nav2_fail`) and the robot is driven back onto the node it left.
- **Timing cannot break a guarantee.** Battery stays logical (one unit per hop), monitors count logical steps, and a
  hop is aborted only after 20 s without 5 cm of progress (Nav2 recoveries run first), then retried once.
- **Calibration.** `calibrate` drives every edge `--hops` times with doors open. Calibrated
  `q_e = 1 - (1 - q_model)(1 - fail_rate)` (random blocking and navigation failure are independent); loading that preset
  re-solves W and the policies, so routes may change, but move execution does not.

Code: `gridclear/backend_nav2.py` (Nav2 only, imported lazily), `gridclear/waypoints.py`, `gridclear/scenarios.py`
(shared runner, pluggable mover), `ros/launch/gridclear_sim.launch.py`, `ros/nav2_params.yaml`,
`ros/overhead_camera.sdf`, `ros/record_overhead.py`.

## Nav2 parameters (`ros/nav2_params.yaml`)

Humble's `nav2_bringup/params/nav2_params.yaml` with these changes (also in the report's Nav2 table):

| Parameter | Default | Ours | Why |
|---|---|---|---|
| `amcl.set_initial_pose`, `initial_pose` | false | true, dock (-1.0, 0.5, yaw 0) | localised at start, no RViz click |
| `inflation_radius` (both costmaps) | 0.55 m | 0.35 m | AWS doorways are ~0.8 m wide |
| `cost_scaling_factor` (both costmaps) | 3.0 | 4.0 | cost falls off faster next to walls |
| `xy_goal_tolerance` | 0.25 m | 0.25 m (kept) | a hop succeeds within 25 cm of the node |

The overhead camera publishes `/overhead/image_raw` (1280×720, 10 Hz); clips are re-encoded to H.264 when ffmpeg is present.

## Clips (`run.py nav2 --record`)

`ros/record_overhead.py` draws an overlay on every frame (`ros/clip_overlay.py`) from the runner's state, which
`run.py` writes to `out/nav2/clips/.status.json` on every move:

- a circle and name at every node, the dock as a square;
- a red star with **FALL** on the fall room while the robot is on its way, green **fall reached** once it arrives;
- the current hop as a yellow line to a yellow ring on the target node;
- a blocked try as a red edge with an X (**door blocked**), held on screen for 3 s since a blocked try takes no time
  in Nav2; a forced block as a thick red edge (**door held shut**);
- a panel with the scenario, step, mode, battery bar and M1–M4 dots.

The clip starts when the scenario starts (the drive to the start node is not recorded). It is then retimed:
1× for the first 2 s, 4× (badge in the corner), 1× from 2 s before the robot first reaches the fall room until 2 s
after it starts moving again, 4×, and 1× for the last 3 s. The camera mapping was checked against the robot's AMCL pose
at five nodes (within ~10 px).

## Door fallback (only if needed)

If `nav2_fail` stays above 10% on an edge after tuning, add a keepout mask or move that doorway's waypoints, then re-run
`calibrate`.

## Future work

Automatic node placement for new houses (map → room segmentation → nodes + door edges → re-solve).
