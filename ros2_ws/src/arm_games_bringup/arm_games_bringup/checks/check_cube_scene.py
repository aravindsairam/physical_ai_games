"""The simulated cube: it rests in the cradle, and freeing, turning and locking a layer does what a cube does."""
import math
import time

import cv2
import numpy as np
from arm_games_agent.camera_client import CameraClient
from arm_games_common.cube_model import SOLVED, apply_moves, scramble_moves, turn
from arm_games_skills.world_client import WorldClient, WorldError

from .common import require, run_check

# Which face is towards each arm when the cube has just been set down.
LEFT, RIGHT = "U", "R"


CRADLE = (slice(295, 365), slice(445, 515))      # where a resting cube is in the scene camera's picture


def body(node):
    world, camera = WorldClient(node), CameraClient(node, settle_s=1.5)

    def colourful():
        """How much of the cradle's place in the picture is bright stickers."""
        picture = cv2.imdecode(np.frombuffer(camera.grab("scene"), np.uint8), cv2.IMREAD_COLOR)
        return float((cv2.cvtColor(picture[CRADLE], cv2.COLOR_BGR2HSV)[..., 1] > 130).mean())

    def cube(settle=0.8):
        time.sleep(settle)
        return world.objects()[0]

    def send(name, **args):
        world.send(name, **args)

    def refused(name, **args):
        try:
            world.send(name, **args)
        except WorldError:
            return True
        return False

    def off_centre(c):
        return math.dist(c["xyz"], (0, 0, 0))

    send("set_cube", facelets=SOLVED)
    c = cube()
    print(f"  at rest {1000 * off_centre(c):.2f} mm off centre", flush=True)
    require(off_centre(c) < 0.0015 and c["armed"] is None and c["facelets"] == SOLVED, f"the cube is not at rest: {c}")

    expected = apply_moves(SOLVED, scramble_moves(8, 3))
    send("set_cube", facelets=expected)
    for side, face, degrees, quarters in (("left", LEFT, -90, 1), ("left", LEFT, -40, 0), ("right", RIGHT, -140, 2),
                                          ("right", RIGHT, 90, -1), ("left", LEFT, 180, 2), ("left", LEFT, -180, 2)):
        send("arm_layer", side=side)
        c = cube(0.5)
        require(c["armed"] == side and abs(c["hinge_deg"]) < 2, f"the freed layer does not sit still: {c}")
        send("spin_layer", deg=degrees)
        c = cube()
        require(off_centre(c) < 0.002, f"turning the layer moved the cube: {c}")
        require(abs(c["hinge_deg"] - degrees) < 3, f"asked for {degrees} degrees, got {c['hinge_deg']}")
        send("disarm_layer")
        expected = turn(expected, face, quarters)
        c = cube()
        ok = c["facelets"] == expected and c["armed"] is None and off_centre(c) < 0.002
        print(f"  {'ok  ' if ok else 'FAIL'} {side} {degrees} deg, {1000 * off_centre(c):.2f} mm off centre", flush=True)
        require(ok, f"after {side} {degrees}: {c}, expected {expected}")

    require(refused("arm_layer", side="top"), "an unknown side was accepted")
    send("arm_layer", side="left")
    require(refused("arm_layer", side="right"), "a second layer was freed")
    send("disarm_layer")
    send("disarm_layer")
    require(refused("set_cube", facelets="U" * 54) and refused("set_cube", facelets=SOLVED[:53]),
            "an impossible cube was accepted")
    require(cube()["facelets"] == expected, "the refused commands changed the cube")

    for offset in (0.006, -0.006):
        send("set_cube", facelets=expected, xyz=[offset, 0.0, 0.012])
        c = cube(1.5)
        print(f"  let go {1000 * offset:.0f} mm to the side: slid to {1000 * off_centre(c):.2f} mm", flush=True)
        require(off_centre(c) < 0.0015, "the cradle does not centre the cube")
    # Only the cube in play may be seen. The other version once stayed visible in the cradle.
    send("arm_layer", side="left")
    require(colourful() > 0.3, "the freed cube is not in the picture")
    send("disarm_layer")
    require(colourful() > 0.3, "the cube is not in the picture")
    send("set_cube", facelets=expected, xyz=[0.2, 0.25, 0.1])
    time.sleep(1.5)
    ghost = colourful()
    print(f"  cradle empty: {100 * ghost:.0f}% of it still looks like a cube", flush=True)
    require(ghost < 0.05, "a second cube is drawn in the cradle")
    require(off_centre(cube(1.5)) > 0.1, "the cube did not fall off")
    send("reset_cube")
    c = cube()
    require(off_centre(c) < 0.0015 and c["facelets"] == expected, f"reset_cube did not put it back: {c}")


def main():
    run_check("cube scene", body)
