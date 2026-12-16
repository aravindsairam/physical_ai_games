from setuptools import find_packages, setup

NAME = "arm_games_agent"

setup(
    name=NAME,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    package_data={NAME: ["overlay.html"]},
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + NAME]),
        ("share/" + NAME, ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=False,
    maintainer="arm_games",
    maintainer_email="maintainer@example.com",
    description="Claude loop, tools, referees, event log and overlay.",
    license="Apache-2.0",
    entry_points={"console_scripts": ["chess = arm_games_agent.chess_main:main",
                                      "cube = arm_games_agent.cube_main:main",
                                      "overlay = arm_games_agent.overlay_server:main",
                                      "eval_perception = arm_games_agent.eval_perception:main",
                                      "eval_pointing = arm_games_agent.eval_pointing:main",
                                      "eval_cube_perception = arm_games_agent.eval_cube_perception:main"]},
)
