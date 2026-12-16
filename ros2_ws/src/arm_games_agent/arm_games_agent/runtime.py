"""Starting the ROS node and the Claude client for a game program."""
import sys
import threading
import time

import anthropic
import rclpy
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.parameter import Parameter
from rclpy.signals import SignalHandlerOptions

NO_KEY = "Set ANTHROPIC_API_KEY (or run: ant auth login) before starting a game."


def claude_client() -> anthropic.Anthropic:
    """The API client, or a clear exit when there is no credential."""
    client = anthropic.Anthropic()
    if not (client.api_key or client.auth_token or client.credentials):
        sys.exit(NO_KEY)
    return client


def start_node(name: str):
    """A node on sim time that spins in the background."""
    # ROS's own signal handlers would stop ROS but leave the program waiting for a move.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node(name, parameter_overrides=[Parameter("use_sim_time", Parameter.Type.BOOL, True)])
    executor = MultiThreadedExecutor(num_threads=6)
    executor.add_node(node)

    def spin():
        try:
            executor.spin()
        except ExternalShutdownException:
            pass
    threading.Thread(target=spin, daemon=True).start()
    return node


def run_folder(root, game: str):
    return root / "recordings" / f"{game}-{time.strftime('%Y%m%d-%H%M%S')}"
