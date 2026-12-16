import cv2, numpy as np
from sensor_msgs.msg import Image
from arm_games_agent.camera_client import image_msg_to_png, is_fresh

def test_rgb8_to_png_keeps_colours():
    msg = Image(height=1, width=2, encoding="rgb8", step=6, data=bytes([255, 0, 0, 0, 0, 255]))
    bgr = cv2.imdecode(np.frombuffer(image_msg_to_png(msg), np.uint8), cv2.IMREAD_COLOR)
    assert bgr.shape == (1, 2, 3)
    assert bgr[0, 0].tolist() == [0, 0, 255]     # red pixel, as BGR
    assert bgr[0, 1].tolist() == [255, 0, 0]     # blue pixel, as BGR

def test_stale_frames_are_not_fresh():
    assert is_fresh(10.01, 10.0) is True
    assert is_fresh(10.0, 10.0) is False
    assert is_fresh(9.5, 10.0) is False

def test_grab_waits_out_afterimages():
    import threading
    from types import SimpleNamespace
    from arm_games_agent.camera_client import CameraClient
    now = SimpleNamespace(nanoseconds=10_000_000_000)
    node = SimpleNamespace(get_clock=lambda: SimpleNamespace(now=lambda: now), create_subscription=lambda *a, **k: None)
    client = CameraClient(node, settle_s=1.5)
    def frame(sec, nanosec, value):
        msg = Image(height=1, width=1, encoding="bgr8", step=3, data=bytes([value] * 3))
        msg.header.stamp.sec, msg.header.stamp.nanosec = sec, nanosec
        return msg
    def play():
        client._on_image("top", frame(10, 500_000_000, 1))      # new, but too soon after the request
        threading.Timer(0.2, client._on_image, ("top", frame(11, 600_000_000, 2))).start()
    threading.Timer(0.1, play).start()
    png = client.grab("top", timeout_s=3.0)
    assert cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)[0, 0, 0] == 2
