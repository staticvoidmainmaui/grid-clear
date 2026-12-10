"""grid-clear Sprint 2 (#10): AWS Small House (Gazebo Classic 11) + TurtleBot3 waffle_pi + Nav2 on our map.

    ros2 launch ros/launch/gridclear_sim.launch.py [headless:=true] [camera:=true]

  * world:  aws_robomaker_small_house_world/worlds/small_house.world (built by ros/setup_wsl.sh)
  * robot:  turtlebot3_waffle_pi spawned at the dock node (living, map frame (-1.0, 0.5))
  * Nav2:   nav2_bringup with assets/aws_small_house/map.yaml and ros/nav2_params.yaml (use_sim_time)
  * camera: a static overhead camera publishing /overhead/image_raw for `run.py nav2 --record`
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.conditions import UnlessCondition, IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
DOCK_X, DOCK_Y = -1.0, 0.5          # gridclear/houses/aws_small_house.py: living (dock)


def generate_launch_description():
    gazebo_ros = get_package_share_directory("gazebo_ros")
    tb3 = get_package_share_directory("turtlebot3_gazebo")
    nav2 = get_package_share_directory("nav2_bringup")
    house = get_package_share_directory("aws_robomaker_small_house_world")
    world = os.path.join(house, "worlds", "small_house.world")
    headless = LaunchConfiguration("headless")
    camera = LaunchConfiguration("camera")

    return LaunchDescription([
        DeclareLaunchArgument("headless", default_value="false", description="no Gazebo GUI"),
        DeclareLaunchArgument("camera", default_value="true", description="spawn the overhead recording camera"),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(gazebo_ros, "launch", "gzserver.launch.py")),
                                 launch_arguments={"world": world}.items()),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(gazebo_ros, "launch", "gzclient.launch.py")),
                                 condition=UnlessCondition(headless)),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(tb3, "launch", "robot_state_publisher.launch.py")),
                                 launch_arguments={"use_sim_time": "true"}.items()),
        Node(package="gazebo_ros", executable="spawn_entity.py", output="screen",
             arguments=["-entity", "waffle_pi", "-file", os.path.join(tb3, "models", "turtlebot3_waffle_pi", "model.sdf"),
                        "-x", str(DOCK_X), "-y", str(DOCK_Y), "-z", "0.01", "-timeout", "120"]),
        Node(package="gazebo_ros", executable="spawn_entity.py", output="screen", condition=IfCondition(camera),
             arguments=["-entity", "overhead_cam", "-file", os.path.join(REPO, "ros", "overhead_camera.sdf"), "-timeout", "120"]),
        # Nav2 after Gazebo and the robot are up
        TimerAction(period=15.0, actions=[IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(nav2, "launch", "bringup_launch.py")),
            launch_arguments={"map": os.path.join(REPO, "assets", "aws_small_house", "map.yaml"),
                              "params_file": os.path.join(REPO, "ros", "nav2_params.yaml"),
                              "use_sim_time": "true", "autostart": "true"}.items())]),
    ])
