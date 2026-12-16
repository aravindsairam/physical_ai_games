#!/usr/bin/env bash
# Build the ROS workspace. colcon needs setuptools<80 for --symlink-install to link
# Python packages instead of copying them, so a private copy is used for the build only.
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"
if [ ! -d .buildtools/packaging ]; then
  python3 -m pip install -q --upgrade --target .buildtools "setuptools==79.0.1" "packaging==25.0"
fi
source /opt/ros/humble/setup.bash
cd ros2_ws
PYTHONPATH="$PWD/../.buildtools:$PYTHONPATH" colcon build --symlink-install "$@"
