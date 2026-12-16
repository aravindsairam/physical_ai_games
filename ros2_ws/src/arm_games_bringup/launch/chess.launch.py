"""Everything on the ROS side of a chess game except the game itself, which also serves the page."""
from ament_index_python.packages import get_package_share_path
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource


def generate_launch_description():
    arm = get_package_share_path("arm_games_bringup") / "launch" / "arm.launch.py"
    return LaunchDescription([
        IncludeLaunchDescription(PythonLaunchDescriptionSource(str(arm))),
    ])
