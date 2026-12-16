"""Live camera pictures for the web page. Claude never sees these."""
import threading

import cv2
import numpy as np
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image

JPEG_QUALITY = 82


class LiveCamera:
    def __init__(self, node, names: list[str]):
        self._news = threading.Condition()
        self._frames = {name: (0, b"") for name in names}       # (count, newest jpeg)
        qos = QoSProfile(depth=1, history=HistoryPolicy.KEEP_LAST, reliability=ReliabilityPolicy.BEST_EFFORT)
        for name in names:
            node.create_subscription(Image, f"/cam/{name}/rgb", lambda msg, n=name: self._on_image(n, msg), qos,
                                     callback_group=ReentrantCallbackGroup())

    def __contains__(self, name: str) -> bool:
        return name in self._frames

    def next_frame(self, name: str, after: int, timeout_s: float = 1.0) -> tuple[int, bytes] | None:
        """The newest frame as (count, jpeg) if it is not number `after`; waits a moment for one, else None."""
        with self._news:
            if not self._news.wait_for(lambda: self._frames[name][0] not in (0, after), timeout=timeout_s):
                return None
            return self._frames[name]

    def _on_image(self, name: str, msg) -> None:
        pixels = np.frombuffer(bytes(msg.data), np.uint8).reshape(msg.height, msg.step)
        pixels = pixels[:, : msg.width * 3].reshape(msg.height, msg.width, 3)
        ok, jpeg = cv2.imencode(".jpg", cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        if ok:
            with self._news:
                self._frames[name] = (self._frames[name][0] + 1, jpeg.tobytes())
                self._news.notify_all()
