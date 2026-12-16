"""Fresh camera images as PNG bytes."""
import threading

import cv2
import numpy as np
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image

TO_BGR = {"rgb8": cv2.COLOR_RGB2BGR, "bgr8": None, "rgba8": cv2.COLOR_RGBA2BGR, "bgra8": cv2.COLOR_BGRA2BGR}
CHANNELS = {"rgb8": 3, "bgr8": 3, "rgba8": 4, "bgra8": 4}


class CameraTimeout(Exception):
    """No fresh frame arrived in time."""


def image_msg_to_png(msg) -> bytes:
    if msg.encoding not in TO_BGR:
        raise ValueError(f"unsupported image encoding {msg.encoding!r}")
    channels = CHANNELS[msg.encoding]
    rows = np.frombuffer(bytes(msg.data), np.uint8).reshape(msg.height, msg.step)
    pixels = rows[:, : msg.width * channels].reshape(msg.height, msg.width, channels)
    if TO_BGR[msg.encoding] is not None:
        pixels = cv2.cvtColor(pixels, TO_BGR[msg.encoding])
    ok, png = cv2.imencode(".png", pixels)
    if not ok:
        raise ValueError("could not encode the image")
    return png.tobytes()


def is_fresh(stamp_s: float, requested_at_s: float) -> bool:
    return stamp_s > requested_at_s


class CameraClient:
    def __init__(self, node, settle_s: float = 0.0):
        """settle_s: sim time to wait before a picture. The renderer blends frames, so a piece that
        has just left a square fades out over about a second."""
        self._node, self._settle_s = node, settle_s
        self._callbacks = ReentrantCallbackGroup()
        self._news = threading.Condition()
        self._latest = {}
        self._subscribed = set()

    def grab(self, view: str, timeout_s: float = 15.0) -> bytes:
        """The first frame stamped (in sim time) after this call and the settling time."""
        requested_at = self._node.get_clock().now().nanoseconds * 1e-9 + self._settle_s
        if view not in self._subscribed:
            self._subscribed.add(view)
            qos = QoSProfile(depth=1, history=HistoryPolicy.KEEP_LAST, reliability=ReliabilityPolicy.BEST_EFFORT)
            self._node.create_subscription(Image, f"/cam/{view}/rgb", lambda m, v=view: self._on_image(v, m), qos,
                                           callback_group=self._callbacks)

        def fresh():
            msg = self._latest.get(view)
            return msg is not None and is_fresh(msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9, requested_at)

        with self._news:
            if not self._news.wait_for(fresh, timeout=timeout_s):
                raise CameraTimeout(f"no fresh image from {view} within {timeout_s} s")
            msg = self._latest[view]
        return image_msg_to_png(msg)

    def _on_image(self, view: str, msg: Image) -> None:
        with self._news:
            self._latest[view] = msg
            self._news.notify_all()
