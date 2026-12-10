# Source in any (also non-interactive) Ubuntu-22.04 shell: . ros/env.sh
source /opt/ros/humble/setup.bash
[ -f ~/gc_ws/install/setup.bash ] && source ~/gc_ws/install/setup.bash
source /usr/share/gazebo/setup.sh
export TURTLEBOT3_MODEL=waffle_pi
export GAZEBO_MODEL_PATH=$GAZEBO_MODEL_PATH:/usr/share/gazebo-11/models:$HOME/gc_ws/src/aws-robomaker-small-house-world/models:/opt/ros/humble/share/turtlebot3_gazebo/models
