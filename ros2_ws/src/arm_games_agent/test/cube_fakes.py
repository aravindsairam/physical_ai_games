"""Stand-ins for the cube program's robot, world and cameras."""
from types import SimpleNamespace

import cv2
import numpy as np
from arm_games_agent.camera_client import CameraTimeout
from arm_games_agent.cube_backend import RealCubeBackend
from arm_games_common.cube_model import SOLVED
from arm_games_skills.pick_place import SkillResult
from arm_games_skills.world_client import StaleWorldState
from fakes import FakeEvents, FakeInterrupt


class FakeCubeSkills:
    def __init__(self):
        self.calls, self.next_result = [], None

    def run(self, name, timeout_s=120.0, **args):
        self.calls.append((name, args))
        result, self.next_result = self.next_result or SkillResult(True, "done"), None
        return result


class FakeCubeWorld:
    def __init__(self, facelets=SOLVED):
        self.facelets, self.stale, self.sent = facelets, False, []

    def send(self, name, timeout_s=30.0, **args):
        self.sent.append((name, args))

    def objects(self, max_age_s=1.0):
        if self.stale:
            raise StaleWorldState("old")
        return [{"id": "cube", "kind": "cube", "facelets": self.facelets}]


class FakeHandCameras:
    def __init__(self):
        self.dead, self.grabbed = set(), []

    def grab(self, view, timeout_s=15.0):
        self.grabbed.append(view)
        if view in self.dead:
            raise CameraTimeout(view)
        return cv2.imencode(".png", np.zeros((1024, 1024, 3), np.uint8))[1].tobytes()


def make_backend(facelets=SOLVED):
    f = SimpleNamespace(skills=FakeCubeSkills(), camera=FakeHandCameras(), world=FakeCubeWorld(facelets),
                        events=FakeEvents(), interrupt=FakeInterrupt())
    return RealCubeBackend(skills=f.skills, camera=f.camera, world=f.world, events=f.events, interrupt=f.interrupt), f
