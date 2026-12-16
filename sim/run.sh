#!/usr/bin/env bash
# Run a sim script with Isaac Sim's Python and its bundled Humble libraries.
# Works from any shell: whatever ROS environment the caller had is cleared first.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
unset ROS_DISTRO ROS_VERSION ROS_PYTHON_VERSION AMENT_PREFIX_PATH COLCON_PREFIX_PATH CMAKE_PREFIX_PATH PYTHONPATH
if [ -n "${LD_LIBRARY_PATH:-}" ]; then
  LD_LIBRARY_PATH="$(printf '%s' "$LD_LIBRARY_PATH" | tr ':' '\n' | grep -v -e '/opt/ros' -e 'ros2_ws/install' | paste -sd: -)"
  export LD_LIBRARY_PATH
fi
export ARM_GAMES_ROOT="$ROOT"
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-0}"
exec "${ISAACSIM_DIR:-$HOME/isaacsim}/python.sh" "$@"
