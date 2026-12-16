# Claude plays chess and solves a cube with robot arms

Claude looks through a camera on the robot's hand, decides what to do, and tells the arm to do it. Nothing was trained for this. It all runs in simulation.

![Two robot arms turning a puzzle cube](images/cube.png)

**Cube.** Two arms solve a scrambled puzzle cube. Claude looks at every side, reads all 54 stickers, and calls each turn. One arm holds the cube while the other twists. A full scramble took 23 minutes and about $0.34 of Claude API use.

**Chess.** You play white in your browser and Claude plays black with one arm. It looks at the board to see what you moved, picks its own reply, and moves the pieces. There is no chess engine.

![A robot arm picking up a chess piece](images/chess.png)

Uses Claude Opus 5.5, Isaac Sim, ROS 2, MoveIt 2 and simulated Seeed reBot Arm B601-RS arms.

## Set up

You need Ubuntu 22.04, an NVIDIA graphics card, Isaac Sim 6.2 in `~/isaacsim`, ROS 2 Humble, and a [Claude API key](https://platform.claude.com).

```bash
sudo apt install ros-humble-desktop ros-humble-moveit ros-humble-ros2-control ros-humble-ros2-controllers \
  ros-humble-topic-based-ros2-control python3-colcon-common-extensions python3-pip
git submodule update --init
python3 -m pip install --target .pydeps -r requirements.txt
./build.sh
```

Put your API key in a private file:

```bash
mkdir -p ~/.config/arm_games
nano ~/.config/arm_games/api_key
chmod 600 ~/.config/arm_games/api_key
```

## Run

```bash
./play.sh          # chess
./play.sh cube     # cube
```

Your browser opens at http://localhost:8765 after about a minute. You can watch the robot live, see the pictures Claude takes, and read what it is thinking. Press Ctrl-C in the terminal to stop. Add `--window` to also open the simulator's own window.

Playing uses your Claude API key, so it costs money: about 8 cents for each chess move and 20 to 40 cents for each cube.

**Chess:** click a piece and then a square, or drag it. Press **Yes, Claude's turn** to play the move, or **Take back** to change it. **Reset pieces** puts everything back in place if something falls over.

**Cube:** choose a scramble of 3, 8 or 20 turns and watch. One turn takes about a minute. **Put cube back** returns a dropped cube to its stand.

If Claude stops, for example when the network drops, press **Try again**. Every game is saved in `recordings/` with all the pictures Claude took.

## Settings

In `config/arm_games.yaml` you can change which Claude model plays (`claude.model`, which also needs its prices in the list below it) and how much a game may cost before it pauses (`claude.spend_cap_usd`, 15 dollars by default).

## If something goes wrong

- **The robot hangs while starting:** stop everything, run `source env.sh` and then `fastdds shm clean`, and start again.
- **"Something is already running":** an earlier game is still open. Press Ctrl-C in its terminal.
- **It does not start:** the reason is at the end of the logs in `recordings/logs/`.

To start the parts yourself, use three terminals in this order (for chess use `run_chess.py`, `chess.launch.py` and `chess`):

```bash
sim/run.sh sim/run_cube.py --headless                                # wait for SIM READY
source env.sh && ros2 launch arm_games_bringup cube_arms.launch.py   # wait for "skill server ready"
source env.sh && ros2 run arm_games_agent cube
```

## Tests

With the first two of those terminals running, these move the robot without using Claude, so they are free:

```bash
source env.sh
ros2 run arm_games_bringup check_cube_turns --turns 6    # cube
ros2 run arm_games_bringup check_chess_skills            # chess
```

The unit tests need no simulator:

```bash
./test.sh
```
