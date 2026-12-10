#!/usr/bin/env bash
# grid-clear Sprint 2 (#10): ROS 2 Humble + Nav2 + TurtleBot3 + Gazebo Classic 11 + AWS Small House on Ubuntu 22.04 (WSL2).
# Idempotent: safe to re-run. Usage (inside the Ubuntu-22.04 terminal):  bash setup_wsl.sh [--tex]
#   --tex  also install LaTeX with IEEEtran, to compile the report kit (out/report/main.tex)
set -euo pipefail
WITH_TEX=0
[[ "${1:-}" == "--tex" ]] && WITH_TEX=1

if [[ "$(lsb_release -cs)" != "jammy" ]]; then
  echo "This script targets Ubuntu 22.04 (jammy) for ROS 2 Humble + Gazebo Classic. Run it in the Ubuntu-22.04 distro."; exit 1
fi

echo "== 1/5 ROS 2 apt source"
sudo apt-get update
sudo apt-get install -y software-properties-common curl gnupg lsb-release git
sudo add-apt-repository -y universe
if [[ ! -f /usr/share/keyrings/ros-archive-keyring.gpg ]]; then
  sudo curl -sSL https://raw.githubusercontent.com/ros/rosdistro/master/ros.key -o /usr/share/keyrings/ros-archive-keyring.gpg
fi
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/ros-archive-keyring.gpg] http://packages.ros.org/ros2/ubuntu jammy main" \
  | sudo tee /etc/apt/sources.list.d/ros2.list >/dev/null
sudo apt-get update

echo "== 2/5 ROS 2 Humble, Nav2, TurtleBot3, Gazebo Classic 11 (several GB, this takes a while)"
sudo apt-get install -y \
  ros-humble-desktop ros-humble-navigation2 ros-humble-nav2-bringup \
  ros-humble-turtlebot3 ros-humble-turtlebot3-gazebo ros-humble-turtlebot3-msgs \
  ros-humble-gazebo-ros-pkgs ros-humble-cv-bridge \
  python3-colcon-common-extensions python3-rosdep python3-numpy python3-matplotlib python3-yaml python3-opencv \
  ffmpeg

if [[ $WITH_TEX == 1 ]]; then
  echo "== 2b LaTeX (IEEEtran)"
  sudo apt-get install -y texlive-latex-extra texlive-publishers texlive-fonts-recommended latexmk
fi

echo "== 3/5 AWS RoboMaker Small House world (ros2 branch)"
mkdir -p ~/gc_ws/src
if [[ ! -d ~/gc_ws/src/aws-robomaker-small-house-world ]]; then
  git clone -b ros2 --depth 1 https://github.com/aws-robotics/aws-robomaker-small-house-world.git ~/gc_ws/src/aws-robomaker-small-house-world
fi

echo "== 4/5 build workspace"
set +u; source /opt/ros/humble/setup.bash; set -u
(cd ~/gc_ws && colcon build --symlink-install)

echo "== 5/5 shell environment"
add() { grep -qxF "$1" ~/.bashrc || echo "$1" >> ~/.bashrc; }
add "source /opt/ros/humble/setup.bash"
add "source ~/gc_ws/install/setup.bash"
add "export TURTLEBOT3_MODEL=waffle_pi"
add "export GAZEBO_MODEL_PATH=\$GAZEBO_MODEL_PATH:/usr/share/gazebo-11/models:~/gc_ws/src/aws-robomaker-small-house-world/models:/opt/ros/humble/share/turtlebot3_gazebo/models"
add "source /usr/share/gazebo/setup.sh"

echo
echo "Done. Open a new Ubuntu-22.04 terminal (or: source ~/.bashrc) and check:"
echo "  ros2 pkg list | grep -E 'nav2_bringup|turtlebot3_gazebo|aws_robomaker_small_house_world'"
