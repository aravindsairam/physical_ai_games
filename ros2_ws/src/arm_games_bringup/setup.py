from glob import glob

from setuptools import find_packages, setup

NAME = "arm_games_bringup"
CHECKS = ["check_joint_bridge", "check_fk_consistency", "check_motion", "check_chess_scene",
          "check_reach", "check_clearance", "check_chess_skills", "replay_game", "check_hand_camera", "check_pointing",
          "check_dual_arm", "check_cube_reach", "check_cube_scene", "check_cube_turns", "check_cube_pictures"]

setup(
    name=NAME,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + NAME]),
        ("share/" + NAME, ["package.xml"]),
        ("share/" + NAME + "/launch", glob("launch/*.launch.py")),
    ],
    install_requires=["setuptools"],
    zip_safe=False,
    maintainer="arm_games",
    maintainer_email="maintainer@example.com",
    description="Launch files and end-to-end checks.",
    license="Apache-2.0",
    entry_points={"console_scripts": [f"{c} = {NAME}.checks.{c}:main" for c in CHECKS]
                  + [f"joint_name_relay = {NAME}.joint_name_relay:main"]},
)
