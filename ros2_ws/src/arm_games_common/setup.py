from setuptools import find_packages, setup

NAME = "arm_games_common"

setup(
    name=NAME,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + NAME]),
        ("share/" + NAME, ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=False,
    maintainer="arm_games",
    maintainer_email="maintainer@example.com",
    description="Shared config, geometry and protocol helpers. No ROS imports.",
    license="Apache-2.0",
    entry_points={"console_scripts": []},
)
