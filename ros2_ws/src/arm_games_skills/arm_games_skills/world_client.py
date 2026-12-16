"""Commands to, and ground truth from, the simulated world.

Claude-facing modules and the skills must not import this: Claude and the robot have to
manage with what the cameras and the gripper tell them.
"""
import itertools
import threading
import time

from arm_games_common.world_protocol import (COMMAND_TOPIC, RESULT_TOPIC, STATE_TOPIC, decode_result,
                                             decode_state, encode_command)
from rclpy.callback_groups import ReentrantCallbackGroup
from std_msgs.msg import String


class WorldError(Exception):
    """The world refused a command or did not answer."""


class StaleWorldState(Exception):
    """No recent world state has arrived."""


class WorldClient:
    def __init__(self, node):
        callbacks = ReentrantCallbackGroup()
        self._ids = itertools.count(int(time.time() * 1000) % 1_000_000_000)
        self._news = threading.Condition()
        self._results = {}
        self._waiting = set()
        self._state = None                      # (arrival time, objects)
        self._commands = node.create_publisher(String, COMMAND_TOPIC, 10)
        node.create_subscription(String, RESULT_TOPIC, self._on_result, 10, callback_group=callbacks)
        node.create_subscription(String, STATE_TOPIC, self._on_state, 10, callback_group=callbacks)

    def send(self, name: str, timeout_s: float = 30.0, **args) -> None:
        deadline = time.monotonic() + timeout_s
        while self._commands.get_subscription_count() == 0:
            if time.monotonic() > deadline:
                raise WorldError("the simulator is not listening")
            time.sleep(0.05)
        cmd_id = next(self._ids)
        with self._news:
            self._waiting.add(cmd_id)
        self._commands.publish(String(data=encode_command(cmd_id, name, **args)))
        with self._news:
            self._news.wait_for(lambda: cmd_id in self._results, timeout=deadline - time.monotonic())
            self._waiting.discard(cmd_id)
            ok, detail = self._results.pop(cmd_id, (False, f"no answer to {name} within {timeout_s} s"))
            self._state = None                  # anything cached predates the command
        if not ok:
            raise WorldError(detail)

    def objects(self, max_age_s: float = 1.0) -> list[dict]:
        def fresh():
            return self._state is not None and time.monotonic() - self._state[0] <= max_age_s

        with self._news:
            if not self._news.wait_for(fresh, timeout=max_age_s):
                raise StaleWorldState(f"no world state in the last {max_age_s} s")
            return self._state[1]

    def _on_result(self, msg: String) -> None:
        cmd_id, ok, detail = decode_result(msg.data)
        with self._news:
            if cmd_id in self._waiting:
                self._results[cmd_id] = (ok, detail)
                self._news.notify_all()

    def _on_state(self, msg: String) -> None:
        _, objects = decode_state(msg.data)
        with self._news:
            self._state = (time.monotonic(), objects)
            self._news.notify_all()
