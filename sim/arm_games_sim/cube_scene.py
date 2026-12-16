"""The cradle, the cube, and the world commands that work its simplified mechanism.

Two cubes exist: a solid one, and one whose top layer turns on a hinge. One is in play and the
other is parked out of sight. They trade places when a layer is freed or locked, which the
skills only ask for while no gripper touches the cube.
"""
import math

import numpy as np
from arm_games_common.cradle import AXIS, cradle_boxes
from arm_games_common.cube_model import FACES, SOLVED, turn

from .furniture import grip_fingers
from .cube_geometry import (RESTING, STICKER_RGB, cubie_grid, face_towards, hinge_angle, layer_stickers, nearest_quarter,
                            quarters_clockwise, rest_stickers, to_layer_frame, whole_stickers)
from .shapes import Bodies, add_box, bind, colour_material, friction_material, make_dynamic, stage

TABLE_SIZE = (1.6, 1.0, 0.04)
PARKING = {"whole": (-0.5, 0.0, -20.0), "rest": (0.5, 0.0, -20.0), "layer": (0.5, 0.0, -20.0)}
WHOLE, REST, LAYER = 0, 1, 2
DROP = 0.001                    # a cube set down at rest would keep being drawn where it was before
CLICK_S = 0.25                  # a layer that was let go takes this long to click home


def rotation_from_quat(q) -> np.ndarray:
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def quat_from_rotation(m) -> tuple[float, float, float, float]:
    from arm_games_common.hand_camera import _quaternion

    return _quaternion(np.asarray(m, float))


class CubeScene:
    def __init__(self, cfg: dict):
        self._cfg = cfg["cube"]
        self._size = self._cfg["size"]
        self._state, self._side, self._face = SOLVED, None, None
        self._hinge = self._goal = 0.0          # degrees
        self._carry = None                      # (from, to, began, what to do on arrival), in degrees
        self._now = 0.0

    # --- building ----------------------------------------------------------

    def build(self, arm_paths: list[str]) -> None:
        from isaacsim.core.experimental.objects import DistantLight, DomeLight
        from pxr import Gf, UsdGeom

        size, height = self._size, self._cfg["cradle_height"]
        grip = friction_material("/World/physics/grip", 0.9, 0.7)
        add_box("/World/table", TABLE_SIZE, (0, 0, -height - TABLE_SIZE[2] / 2),
                colour_material("/World/looks/table", (0.32, 0.30, 0.28), 0.8), friction=grip)
        look = colour_material("/World/looks/cradle", (0.13, 0.13, 0.14), 0.7)
        smooth = friction_material("/World/physics/cradle", 0.15, 0.12, slippery=True)     # so the cube slides into the V
        for n, (box, centre, pitch) in enumerate(cradle_boxes(size, height)):
            prim = add_box(f"/World/cradle/part_{n}", box, centre, look, friction=smooth)
            UsdGeom.XformCommonAPI(prim).SetRotate(Gf.Vec3f(0, math.degrees(pitch), 0))
        for path in arm_paths:
            grip_fingers(path, grip)
        add_box("/World/parking", (3, 1, 0.1), (0, 0, PARKING["whole"][2] - size / 2 - 0.05), look, friction=grip)
        # Soft light from all around, so no sticker shines.
        DomeLight("/World/lights/dome").set_intensities(intensities=[800])
        DistantLight("/World/lights/key", angles=[20.0]).set_intensities(intensities=[500])
        self._build_cubes(grip)

    def _build_cubes(self, grip) -> None:
        self._looks = {f: colour_material(f"/World/looks/sticker_{f}", STICKER_RGB[f], 0.75) for f in FACES}
        self._plastic = colour_material("/World/looks/cube_body", (0.015, 0.015, 0.017), 0.6)
        third, mass = self._size / 3, self._cfg["mass_kg"]
        grid = cubie_grid()
        self._stickers = {}
        parts = {"whole": (grid, whole_stickers(SOLVED), 3, 0.0),
                 "rest": ([p for p in grid if p[2] < 1], rest_stickers(SOLVED, "U"), 2, -third / 2),
                 "layer": ([p for p in grid if p[2] == 1], layer_stickers(SOLVED, "U"), 1, third)}
        for name, (cubies, stickers, layers, middle) in parts.items():
            self._build_part(name, cubies, stickers, (self._size, self._size, layers * third), middle,
                             mass * len(cubies) / len(grid), grip)
        self._add_hinge()
        self._bodies = Bodies(list(parts), ["cube"] * 3, [f"/World/cube/{name}" for name in parts])
        self._show_whole(np.zeros(3), RESTING)

    def _build_part(self, name, cubies, stickers, collider, middle, mass, grip) -> None:
        from pxr import Gf, PhysxSchema, UsdGeom

        path, third = f"/World/cube/{name}", self._size / 3
        body = UsdGeom.Xform.Define(stage(), path)
        UsdGeom.XformCommonAPI(body).SetTranslate(Gf.Vec3d(*PARKING[name]))
        for n, p in enumerate(cubies):
            add_box(f"{path}/cubie_{n}", (third - 0.0007,) * 3, [third * v for v in p], self._plastic, collides=False)
        self._stickers[name] = []
        for n, (p, normal, letter) in enumerate(stickers):
            size = [0.0007 if v else 0.0160 for v in normal]
            centre = [third * v + (third / 2 - 0.0003) * d for v, d in zip(p, normal)]
            self._stickers[name].append(add_box(f"{path}/sticker_{n}", size, centre, self._looks[letter], collides=False))
        box = add_box(f"{path}/collider", collider, (0, 0, middle), friction=grip)
        shape = stage().GetPrimAtPath(box.GetPath().AppendChild("shape"))
        UsdGeom.Imageable(shape).CreatePurposeAttr(UsdGeom.Tokens.guide)
        physx = PhysxSchema.PhysxCollisionAPI.Apply(shape)
        physx.CreateContactOffsetAttr().Set(0.002)
        physx.CreateRestOffsetAttr().Set(0.0)
        make_dynamic(body.GetPrim(), mass)

    def _add_hinge(self) -> None:
        from pxr import UsdPhysics

        hinge = UsdPhysics.RevoluteJoint.Define(stage(), "/World/cube/hinge")
        hinge.CreateBody0Rel().SetTargets(["/World/cube/rest"])
        hinge.CreateBody1Rel().SetTargets(["/World/cube/layer"])
        hinge.CreateAxisAttr("Z")
        hinge.CreateCollisionEnabledAttr(False)
        self._drive = UsdPhysics.DriveAPI.Apply(hinge.GetPrim(), "angular")
        self._drive.CreateTypeAttr("force")
        self._drive.CreateTargetPositionAttr(0.0)
        self._drive.CreateDampingAttr(math.radians(self._cfg["hinge_damping"]))
        # The click: a soft pull towards the nearest quarter turn.
        self._drive.CreateStiffnessAttr(math.radians(self._cfg["detent_stiffness"]))

    # --- the mechanism -----------------------------------------------------

    def _aim(self, degrees: float) -> None:
        if degrees != self._goal:
            self._goal = degrees
            self._drive.GetTargetPositionAttr().Set(float(degrees))

    def _poses(self):
        positions, quats = self._bodies.poses()
        return positions, [rotation_from_quat(q) for q in quats]

    def _place(self, index: int, name: str, position=None, rotation=np.eye(3)) -> None:
        where = PARKING[name] if position is None else position + np.array([0, 0, DROP])
        self._bodies.teleport([index], [where], [quat_from_rotation(rotation)])

    def _paint(self, name: str, stickers) -> None:
        for prim, (_, _, letter) in zip(self._stickers[name], stickers):
            shape = stage().GetPrimAtPath(prim.GetPath().AppendChild("shape"))
            bind(shape, self._looks[letter])

    def _show_only(self, *names: str) -> None:
        """Parking a body is not enough: the renderer may keep drawing it where it last moved."""
        from pxr import UsdGeom

        for name in self._stickers:
            part = UsdGeom.Imageable(stage().GetPrimAtPath(f"/World/cube/{name}"))
            part.CreateVisibilityAttr().Set("inherited" if name in names else "invisible")

    def _show_whole(self, position, rotation) -> None:
        self._show_only("whole")
        self._paint("whole", whole_stickers(self._state))
        self._side = self._face = None
        self._hinge = 0.0
        self._aim(0.0)
        self._place(REST, "rest")
        self._place(LAYER, "layer")
        self._place(WHOLE, "whole", position, rotation)

    def _free(self, side: str) -> None:
        positions, rotations = self._poses()
        self._side, self._face = side, face_towards(rotations[WHOLE], AXIS[side])
        self._show_only("rest", "layer")
        self._paint("rest", rest_stickers(self._state, self._face))
        self._paint("layer", layer_stickers(self._state, self._face))
        frame = rotations[WHOLE] @ to_layer_frame(self._face)
        self._hinge = 0.0
        self._aim(0.0)
        self._place(WHOLE, "whole")
        self._place(REST, "rest", positions[WHOLE], frame)
        self._place(LAYER, "layer", positions[WHOLE], frame)

    def _lock(self) -> None:
        positions, rotations = self._poses()
        rotation = rotations[REST] @ to_layer_frame(self._face).T
        self._state = turn(self._state, self._face, quarters_clockwise(self._hinge))
        self._show_whole(positions[REST], rotation)

    def update(self, sim_time: float) -> None:
        self._now = sim_time
        if self._side is None:
            return
        positions, rotations = self._poses()
        self._hinge = hinge_angle(rotations[REST], rotations[LAYER], self._hinge)
        if self._carry is None:
            if not self._held:
                self._aim(90.0 * nearest_quarter(self._hinge))
            return
        # Moved by hand, not by the hinge's motor, whose recoil would throw the loose cube out of the cradle.
        start, end, began, arrived = self._carry
        part = min(1.0, (sim_time - began) / CLICK_S)
        self._hinge = start + (end - start) * part
        self._aim(self._hinge)
        c, s = math.cos(math.radians(self._hinge)), math.sin(math.radians(self._hinge))
        spin = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        self._bodies.teleport([LAYER], [positions[REST]], [quat_from_rotation(rotations[REST] @ spin)])
        if part == 1.0:
            self._carry = None
            arrived()

    _held = False                               # a test holds the layer where it put it

    def objects(self) -> list[dict]:
        whole = self._bodies.objects()[WHOLE if self._side is None else REST]
        rotation = rotation_from_quat(whole["quat_xyzw"])
        if self._side is not None:
            rotation = rotation @ to_layer_frame(self._face).T
        return [{"id": "cube", "kind": "cube", "xyz": whole["xyz"],
                 "quat_xyzw": [round(v, 6) for v in quat_from_rotation(rotation)], "up_z": round(float(rotation[2, 2]), 6),
                 "facelets": self._state, "armed": self._side, "hinge_deg": round(self._hinge, 2)}]

    # --- world commands ----------------------------------------------------

    def register(self, bridge) -> None:
        for name in ("set_cube", "arm_layer", "disarm_layer", "reset_cube", "spin_layer"):
            bridge.register(name, getattr(self, "_cmd_" + name))

    def _interrupt(self) -> None:
        if self._carry is not None:
            raise ValueError("the layer is still clicking home")
        self._held = False

    def _cmd_set_cube(self, args, done) -> None:
        """A cube with these stickers: at rest in the cradle, shifted from there by xyz, or flat on the table."""
        facelets = args["facelets"]
        if sorted(facelets) != sorted(SOLVED):
            raise ValueError("a cube has nine stickers of each of the six colours")
        self._interrupt()
        self._state = facelets
        if args.get("on_table"):
            x, y = self._cfg["table_spot"]
            self._show_whole(np.array([x, y, self._size / 2 - self._cfg["cradle_height"]]), np.eye(3))
        else:
            self._show_whole(np.array(args.get("xyz", (0.0, 0.0, 0.0)), float), RESTING)
        done(True, "")

    def _cmd_arm_layer(self, args, done) -> None:
        if args["side"] not in AXIS:
            raise ValueError(f"no side called {args['side']}")
        if self._side is not None:
            raise ValueError("a layer is already free")
        self._free(args["side"])
        done(True, "")

    def _cmd_disarm_layer(self, args, done) -> None:
        if self._side is None:
            done(True, "")
            return
        self._interrupt()

        def home():
            self._lock()
            done(True, "")

        self._carry = (self._hinge, 90.0 * nearest_quarter(self._hinge), self._now, home)

    def _cmd_reset_cube(self, args, done) -> None:
        self._interrupt()
        if self._side is not None:
            self._lock()
        self._show_whole(np.zeros(3), RESTING)
        done(True, "")

    def _cmd_spin_layer(self, args, done) -> None:
        """For tests of the mechanism only: drive the free layer to this hinge angle."""
        if self._side is None:
            raise ValueError("no layer is free")
        self._interrupt()
        self._held = True
        self._carry = (self._hinge, float(args["deg"]), self._now, lambda: done(True, ""))
