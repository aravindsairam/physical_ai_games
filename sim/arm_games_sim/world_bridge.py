"""Handles world commands and publishes the world state over ROS 2."""
import math
import traceback

from arm_games_common.world_protocol import (COMMAND_TOPIC, RESULT_TOPIC, STATE_TOPIC, decode_command,
                                             encode_result, encode_state)

STATE_PERIOD_S = 0.1


class WorldBridge:
    def __init__(self) -> None:
        import rclpy
        from std_msgs.msg import String

        if not rclpy.ok():
            rclpy.init()
        self._rclpy, self._String = rclpy, String
        self._node = rclpy.create_node("arm_games_world")
        self._handlers = {}
        self._inbox = []
        self._last_state = -math.inf
        self._results = self._node.create_publisher(String, RESULT_TOPIC, 10)
        self._states = self._node.create_publisher(String, STATE_TOPIC, 10)
        self._node.create_subscription(String, COMMAND_TOPIC, lambda m: self._inbox.append(m.data), 10)

    def register(self, name: str, handler) -> None:
        """handler(args, done): call done(ok, detail) once, now or many frames later."""
        self._handlers[name] = handler

    def spin_once(self, sim_time: float, objects) -> None:
        """Run once per frame. objects is a list, or a function that returns one when it is needed."""
        for _ in range(10):
            self._rclpy.spin_once(self._node, timeout_sec=0.0)
        commands, self._inbox = self._inbox, []
        for text in commands:
            self._run(text)
        if sim_time - self._last_state >= STATE_PERIOD_S or sim_time < self._last_state:
            self._last_state = sim_time
            current = objects() if callable(objects) else objects
            self._states.publish(self._String(data=encode_state(sim_time, current)))

    def _run(self, text: str) -> None:
        try:
            cmd_id, name, args = decode_command(text)
        except ValueError as error:
            print(f"world: ignored a bad command ({error})", flush=True)
            return

        def done(ok: bool, detail: str = "") -> None:
            self._results.publish(self._String(data=encode_result(cmd_id, ok, detail)))

        handler = self._handlers.get(name)
        if handler is None:
            done(False, f"unknown command {name}")
            return
        try:
            handler(args, done)
        except Exception as error:                  # one bad command must not stop the simulator
            traceback.print_exc()
            done(False, f"{type(error).__name__}: {error}")
