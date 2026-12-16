from launch import LaunchDescription
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def moveit_config():
    return (
        MoveItConfigsBuilder("ReBot_Arm_RS", package_name="arm_games_moveit")
        .robot_description(file_path=_description("rebot_rs.urdf.xacro"))
        .robot_description_semantic(file_path="config/rebot_rs.srdf")
        .robot_description_kinematics(file_path="config/kinematics.yaml")
        .joint_limits(file_path="config/joint_limits.yaml")
        .trajectory_execution(file_path="config/moveit_controllers.yaml")
        .pilz_cartesian_limits(file_path="config/pilz_cartesian_limits.yaml")
        .planning_pipelines(
            pipelines=["pilz_industrial_motion_planner", "ompl"],
            default_planning_pipeline="pilz_industrial_motion_planner",
        )
        .to_moveit_configs()
    )


def _description(name):
    from ament_index_python.packages import get_package_share_path

    return str(get_package_share_path("arm_games_description") / "urdf" / name)


def generate_launch_description():
    config = moveit_config()
    return LaunchDescription([
        Node(
            package="moveit_ros_move_group",
            executable="move_group",
            output="screen",
            parameters=[config.to_dict(), {"use_sim_time": True, "publish_robot_description_semantic": True}],
        )
    ])
