"""Control and motion planning for the two cube arms, made from the one-arm files. Start the sim first."""
import importlib.util
import math
import tempfile

import yaml
from ament_index_python.packages import get_package_share_path
from arm_games_common.config import load_config
from arm_games_common.two_arms import two_arm_srdf, two_arm_tree, two_arm_urdf
from launch import LaunchDescription
from launch_ros.actions import Node

URDF, SRDF = "robot_description", "robot_description_semantic"


def one_arm_moveit() -> dict:
    path = get_package_share_path("arm_games_moveit") / "launch" / "move_group.launch.py"
    spec = importlib.util.spec_from_file_location("one_arm_move_group", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.moveit_config().to_dict()


def two_arm_moveit(cube: dict) -> dict:
    one = one_arm_moveit()
    x, z = cube["arm_base_x"], -cube["cradle_height"]
    urdf = two_arm_urdf(one.pop(URDF), {"left_": ((-x, 0.0, z), 0.0), "right_": ((x, 0.0, z), math.pi)})
    return {URDF: urdf, SRDF: two_arm_srdf(one.pop(SRDF)), **two_arm_tree(one)}


def generate_launch_description():
    settings = two_arm_moveit(load_config()["cube"])
    description, sim_time = {URDF: settings[URDF]}, {"use_sim_time": True}
    source = get_package_share_path("arm_games_moveit") / "config" / "ros2_controllers.yaml"
    controllers = tempfile.NamedTemporaryFile("w", prefix="arm_games_controllers_", suffix=".yaml", delete=False)
    with controllers:
        yaml.safe_dump(two_arm_tree(yaml.safe_load(source.read_text())), controllers)

    def spawner(name):
        return Node(package="controller_manager", executable="spawner",
                    arguments=[name, "--controller-manager-timeout", "60"], parameters=[sim_time])

    return LaunchDescription([
        Node(package="arm_games_bringup", executable="joint_name_relay", output="screen"),
        Node(package="robot_state_publisher", executable="robot_state_publisher", parameters=[description, sim_time]),
        Node(package="controller_manager", executable="ros2_control_node", output="screen",
             parameters=[description, controllers.name, sim_time]),
        spawner("joint_state_broadcaster"),
        *[spawner(f"{side}_{part}_controller") for side in ("left", "right") for part in ("arm", "gripper")],
        Node(package="moveit_ros_move_group", executable="move_group", output="screen",
             parameters=[settings, sim_time, {"publish_robot_description_semantic": True}]),
        Node(package="arm_games_skills", executable="skill_server", output="screen",
             parameters=[sim_time, {"game": "cube"}]),
    ])
