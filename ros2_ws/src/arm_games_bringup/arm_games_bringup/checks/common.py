"""Shared plumbing for the end-to-end checks: spinning, waiting and PASS/FAIL output."""
import sys
import threading
import time
import traceback

import cv2
import numpy as np
import rclpy
from arm_games_common.config import repo_root
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from rclpy.parameter import Parameter


class CheckFailed(Exception):
    pass


def require(condition, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


def wait_for(predicate, timeout_s: float, message: str, period_s: float = 0.02):
    """Wait in wall time until predicate() is truthy and return its value."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(period_s)
    raise CheckFailed(message)


def expect_error(kind, call, what: str) -> None:
    try:
        call()
    except kind:
        return
    raise CheckFailed(f"{what} did not raise {kind.__name__}")


def save_image(png: bytes, name: str) -> np.ndarray:
    folder = repo_root() / "recordings" / "checks"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(png)
    return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)


def _spin(executor) -> None:
    try:
        executor.spin()
    except ExternalShutdownException:
        pass


def run_check(title: str, body) -> None:
    """Run body(node); print 'PASS title' plus its return value, or 'FAIL reason'."""
    rclpy.init()
    node = Node("check_" + title.replace(" ", "_"),
                parameter_overrides=[Parameter("use_sim_time", Parameter.Type.BOOL, True)])
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    spinner = threading.Thread(target=_spin, args=(executor,), daemon=True)
    spinner.start()
    code = 1
    try:
        detail = body(node)
        print(f"PASS {title}" + (f": {detail}" if detail else ""), flush=True)
        code = 0
    except CheckFailed as failure:
        print(f"FAIL {failure}", flush=True)
    except Exception:
        traceback.print_exc()
        print("FAIL unexpected error (see traceback)", flush=True)
    finally:
        rclpy.try_shutdown()
        spinner.join(timeout=3.0)
    sys.exit(code)
