import threading
from types import SimpleNamespace

import cv2
import numpy as np
from sensor_msgs.msg import Image

from arm_games_agent.live_camera import LiveCamera


def frame(value, width=4):
    return Image(height=2, width=width, encoding="rgb8", step=width * 3, data=bytes([value, 0, 0] * width * 2))


def make():
    topics = {}
    node = SimpleNamespace(create_subscription=lambda kind, topic, callback, *a, **k: topics.update({topic: callback}))
    return LiveCamera(node, ["scene", "wrist"]), topics


def test_next_frame_is_a_jpeg_of_the_newest_image():
    live, topics = make()
    topics["/cam/scene/rgb"](frame(10))
    topics["/cam/scene/rgb"](frame(250))
    count, jpeg = live.next_frame("scene", after=0)
    picture = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert count == 2 and picture.shape == (2, 4, 3)
    assert picture[0, 0, 2] > 200 and picture[0, 0, 0] < 60     # red stays red


def test_next_frame_waits_for_a_new_one_but_not_for_ever():
    live, topics = make()
    topics["/cam/wrist/rgb"](frame(10))
    threading.Timer(0.1, topics["/cam/wrist/rgb"], (frame(200),)).start()
    assert live.next_frame("wrist", after=1)[0] == 2
    assert live.next_frame("wrist", after=2, timeout_s=0.1) is None


def test_a_count_from_an_earlier_program_does_not_freeze_the_picture():
    live, topics = make()
    topics["/cam/scene/rgb"](frame(10))
    assert live.next_frame("scene", after=5000)[0] == 1


def test_unknown_camera():
    live, _ = make()
    assert "top" not in live and "scene" in live
