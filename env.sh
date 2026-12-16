# Source this in every ROS-side terminal:  source env.sh
# Never source it in the terminal that starts the simulator; sim/run.sh sets up its own environment.
ARM_GAMES_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export ARM_GAMES_ROOT
source /opt/ros/humble/setup.bash
if [ -f "$ARM_GAMES_ROOT/ros2_ws/install/setup.bash" ]; then
  source "$ARM_GAMES_ROOT/ros2_ws/install/setup.bash"
fi
# Project-only Python packages (see requirements.txt). Kept out of the user site on purpose.
export PYTHONPATH="$ARM_GAMES_ROOT/.pydeps${PYTHONPATH:+:$PYTHONPATH}"
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-0}"
# The Claude API key lives outside the repository. Create it with:
#   mkdir -p ~/.config/arm_games && nano ~/.config/arm_games/api_key && chmod 600 ~/.config/arm_games/api_key
if [ -z "${ANTHROPIC_API_KEY:-}" ] && [ -r "$HOME/.config/arm_games/api_key" ]; then
  ANTHROPIC_API_KEY="$(tr -d '[:space:]' < "$HOME/.config/arm_games/api_key")"
  export ANTHROPIC_API_KEY
fi
