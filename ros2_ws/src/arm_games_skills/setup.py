from setuptools import find_packages, setup

NAME = "arm_games_skills"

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
    description="Motion primitives and robot skills.",
    license="Apache-2.0",
    entry_points={"console_scripts": ["skill_server = arm_games_skills.skill_server:main"]},
)
