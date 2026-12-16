#!/usr/bin/env bash
# Start a game: simulator, robot control and the web page. Ctrl-C stops all of it.
#   ./play.sh            play chess against Claude
#   ./play.sh cube       watch Claude solve a cube with two arms
#   add --window to also open the simulator's own window (slower)
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
source env.sh
LOGS=recordings/logs; mkdir -p "$LOGS"
URL=http://localhost:8765
GAME=chess HEADLESS=--headless LAUNCH=chess.launch.py
for word in "$@"; do
  case "$word" in
    chess) ;;
    cube) GAME=cube LAUNCH=cube_arms.launch.py ;;
    --window) HEADLESS= ;;
    *) echo "Usage: ./play.sh [chess|cube] [--window]"; exit 2 ;;
  esac
done

if [ ! -f ros2_ws/install/setup.bash ]; then echo "Run ./build.sh first."; exit 1; fi
# Checks the key and the model before the slow part. It does not call Claude.
python3 -c "from arm_games_agent.table import check_ready; check_ready()" || exit 1
# Held until everything, the simulator included, has closed. Two games at once would share one robot.
exec 9> "$LOGS/lock"
if ! flock -n 9; then echo "A game is already running or still closing. Close it first."; exit 1; fi
if curl -s -o /dev/null -m 2 "$URL"; then echo "Something is already running at $URL. Close it first."; exit 1; fi

SIM= ROS=
stop_all() {
  trap '' INT TERM
  echo "Closing the robot and the simulator..."
  [ -n "$ROS" ] && kill -INT -- "-$ROS" 2>/dev/null
  [ -n "$SIM" ] && kill -TERM -- "-$SIM" 2>/dev/null
  for _ in $(seq 1 30); do kill -0 -- "-$ROS" 2>/dev/null || kill -0 -- "-$SIM" 2>/dev/null || return; sleep 0.5; done
  [ -n "$ROS" ] && kill -KILL -- "-$ROS" 2>/dev/null
  [ -n "$SIM" ] && kill -KILL -- "-$SIM" 2>/dev/null
}
trap stop_all EXIT
trap 'exit 130' INT TERM

wait_for() {  # text, log file, seconds, process
  for _ in $(seq 1 "$3"); do
    grep -q "$1" "$2" && return 0
    kill -0 "$4" 2>/dev/null || break
    sleep 1
  done
  echo "It did not start. The last lines of $2:"; tail -n 15 "$2"; exit 1
}

# A program that crashed leaves shared-memory files behind that can hang the next start. This removes only dead ones.
fastdds shm clean > /dev/null 2>&1

echo "Starting the simulator (about 20 seconds)..."
setsid sim/run.sh sim/run_$GAME.py $HEADLESS > "$LOGS/sim.log" 2>&1 < /dev/null & SIM=$!
wait_for "SIM READY" "$LOGS/sim.log" 180 "$SIM"
echo "Starting the robot..."
setsid ros2 launch arm_games_bringup $LAUNCH > "$LOGS/robot.log" 2>&1 < /dev/null & ROS=$!
wait_for "skill server ready" "$LOGS/robot.log" 90 "$ROS"
python3 -m arm_games_agent.${GAME}_main --open
