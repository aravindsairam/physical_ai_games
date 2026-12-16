"""Control and motion planning for the single chess arm. Start the sim first."""
from ament_index_python.packages import get_package_share_path
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    urdf = get_package_share_path("arm_games_description") / "urdf" / "rebot_rs.urdf.xacro"
    moveit = get_package_share_path("arm_games_moveit")
    description = {"robot_description": ParameterValue(Command(["xacro ", str(urdf)]), value_type=str)}
    sim_time = {"use_sim_time": True}

    def spawner(name):
        return Node(package="controller_manager", executable="spawner",
                    arguments=[name, "--controller-manager-timeout", "60"], parameters=[sim_time])

    return LaunchDescription([
        Node(package="robot_state_publisher", executable="robot_state_publisher",
             parameters=[description, sim_time]),
        Node(package="controller_manager", executable="ros2_control_node", output="screen",
             parameters=[description, str(moveit / "config" / "ros2_controllers.yaml"), sim_time]),
        spawner("joint_state_broadcaster"),
        spawner("arm_controller"),
        spawner("gripper_controller"),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(str(moveit / "launch" / "move_group.launch.py"))),
        Node(package="arm_games_skills", executable="skill_server", output="screen", parameters=[sim_time]),
    ])
