# TurtleBot3 / Nav2 (stretch, not run yet)

There is no SLAM step: the AWS Small House ships a ready map.
- Repo: https://github.com/aws-robotics/aws-robomaker-small-house-world (archived; branch `ros2`). LICENSE is MIT-0, but `package.xml` says Apache-2.0.
- Map: `maps/turtlebot3_waffle_pi/map.yaml` (copied to `assets/aws_small_house/`), 0.05 m/px, origin (-12.5, -12.5).
- Gazebo Classic world: `worlds/small_house.world`. The target is Humble + Gazebo 11. The repo README says Dashing, so Jazzy needs porting. You spawn the TurtleBot3 yourself.

Plan:
1. `ros2 launch aws_robomaker_small_house_world small_house.launch.py`, then spawn a `turtlebot3_waffle_pi`.
2. `ros2 launch nav2_bringup bringup_launch.py map:=.../map.yaml`
3. Graph nodes become Nav2 goals. The coordinates in `gridclear/houses/aws_small_house.py` are already in the map frame, so the policy table maps each node action to a `NavigateToPose` goal.
4. Measure door-blocking and edge-traversal outcomes over repeated runs to recalibrate q_e and the move costs.
