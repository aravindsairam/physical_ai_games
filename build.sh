#!/usr/bin/env bash
# Build the ROS workspace. colcon needs setuptools<80 for --symlink-install to link
# Python packages instead of copying them, so a private copy is used for the build only.
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"
if [ ! -d .buildtools/setuptools ]; then
  python3 -m pip install -q --target .buildtools "setuptools==79.0.1" 2>/dev/null
fi
source /opt/ros/humble/setup.bash
cd ros2_ws
PYTHONPATH="$PWD/../.buildtools:$PYTHONPATH" colcon build --symlink-install "$@"
