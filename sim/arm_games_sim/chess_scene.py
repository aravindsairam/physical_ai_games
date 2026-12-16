"""Board, pieces and the world commands that stand in for the human's hands."""
import math
import random

from arm_games_common.chess_layout import START_FEN, fen_to_squares, initial_inventory, plan_placement
from arm_games_common.geometry import BoardGeometry

from .app import ROOT
from .furniture import add_table, grip_fingers
from .board_texture import draw_board
from .chess_pieces import build_piece_mesh, collider_parts
from .shapes import Bodies, add_box, bind, colour_material, make_dynamic, stage

WHITE_RGB, BLACK_RGB = (0.80, 0.72, 0.56), (0.075, 0.045, 0.035)
MASS_KG = {"p": 0.020, "r": 0.028, "n": 0.028, "b": 0.028, "q": 0.036, "k": 0.040}
LIFT = 0.08                                     # clears the tallest standing piece
GLIDE_S = 1.2
DROP = 0.002                                    # see _set_position
OFF_BOARD_PITCH = 0.042


def _smooth(u: float) -> float:
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


class ChessScene:
    def __init__(self, cfg: dict, geom: BoardGeometry):
        self._cfg, self._geom = cfg, geom
        self._inventory = initial_inventory()
        self._glide = None                      # (piece index, start xy, end xy, start time, done)
        self._now = 0.0
        self._taken = 0                         # black pieces standing in white's row
        self._hand = random.Random(1)

    # --- building ----------------------------------------------------------

    def build(self, arm_path: str = "/World/arm") -> None:
        friction = add_table(-self._cfg["sim"]["riser_height"])
        grip_fingers(arm_path, friction)
        self._build_board(friction)
        looks = {True: colour_material("/World/looks/white_piece", WHITE_RGB, 0.80),
                 False: colour_material("/World/looks/black_piece", BLACK_RGB, 0.95)}
        paths = [self._build_piece(i, kind, looks[kind.isupper()], friction) for i, kind in self._inventory]
        self._bodies = Bodies([i for i, _ in self._inventory], [k for _, k in self._inventory], paths)
        self._set_position(START_FEN)

    def _build_board(self, friction) -> None:
        from pxr import Gf, Sdf, UsdGeom, UsdShade, Vt

        board, g = self._cfg["board"], self._geom
        half = 4 * g.square + board["border"]
        centre_x = g.near_edge_x + 4 * g.square
        body = colour_material("/World/looks/board_edge", (0.10, 0.08, 0.07))
        add_box("/World/board", (2 * half, 2 * half, board["thickness"]),
                (centre_x, 0.0, g.board_z - board["thickness"] / 2), body, friction=friction)
        # Side shelves level with the board: the robot's tray, and the spare queen with white's captures.
        tray_x, tray_y, _ = g.tray_origin
        pitch, rows = g.tray_pitch, math.ceil(16 / g.tray_cols)
        self._add_shelf("tray", tray_x - pitch / 2, tray_x + (g.tray_cols - 0.5) * pitch,
                        tray_y - (rows - 0.5) * pitch, tray_y + pitch / 2, body, friction)
        self._add_shelf("taken", g.spare_queen[0] - 0.02, 0.48, 0.22, 0.33, body, friction)

        texture = ROOT / "sim" / "assets" / "generated" / "board.png"
        draw_board(texture, g.square, board["border"])
        top = UsdGeom.Mesh.Define(stage(), "/World/board_top")
        z = g.board_z + 0.0001
        x0, x1 = centre_x - half, centre_x + half
        top.CreatePointsAttr([(x0, half, z), (x0, -half, z), (x1, -half, z), (x1, half, z)])
        top.CreateFaceVertexCountsAttr([4])
        top.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
        top.CreateNormalsAttr([(0, 0, 1)] * 4)
        top.CreateSubdivisionSchemeAttr("none")
        st = UsdGeom.PrimvarsAPI(top).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "vertex")
        st.Set(Vt.Vec2fArray([Gf.Vec2f(0, 0), Gf.Vec2f(1, 0), Gf.Vec2f(1, 1), Gf.Vec2f(0, 1)]))

        material = UsdShade.Material.Define(stage(), "/World/looks/board_top")
        surface = UsdShade.Shader.Define(stage(), "/World/looks/board_top/shader")
        surface.CreateIdAttr("UsdPreviewSurface")
        surface.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.85)
        reader = UsdShade.Shader.Define(stage(), "/World/looks/board_top/st")
        reader.CreateIdAttr("UsdPrimvarReader_float2")
        reader.CreateInput("varname", Sdf.ValueTypeNames.Token).Set("st")
        image = UsdShade.Shader.Define(stage(), "/World/looks/board_top/image")
        image.CreateIdAttr("UsdUVTexture")
        image.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(str(texture))
        image.CreateInput("sourceColorSpace", Sdf.ValueTypeNames.Token).Set("sRGB")
        image.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(
            reader.CreateOutput("result", Sdf.ValueTypeNames.Float2))
        surface.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).ConnectToSource(
            image.CreateOutput("rgb", Sdf.ValueTypeNames.Float3))
        material.CreateSurfaceOutput().ConnectToSource(surface.ConnectableAPI(), "surface")
        bind(top.GetPrim(), material)

    def _add_shelf(self, name, x0, x1, y0, y1, look, friction) -> None:
        thickness = self._cfg["board"]["thickness"]
        add_box(f"/World/shelf_{name}", (x1 - x0, y1 - y0, thickness),
                ((x0 + x1) / 2, (y0 + y1) / 2, self._geom.board_z - thickness / 2), look, friction=friction)

    def _build_piece(self, piece_id: str, kind: str, look, friction) -> str:
        from pxr import Gf, PhysxSchema, UsdGeom, UsdPhysics

        letter, scale = kind.lower(), self._geom.scale
        path = f"/World/pieces/{piece_id}"
        body = UsdGeom.Xform.Define(stage(), path)
        mesh = UsdGeom.Mesh.Define(stage(), path + "/visual")
        facing = (-1, -1, 1) if kind.isupper() else (1, 1, 1)       # each side's knights look at the other
        points, counts, indices = build_piece_mesh(letter, scale, segments=48)
        points = points * facing
        mesh.CreatePointsAttr([Gf.Vec3f(*map(float, p)) for p in points])
        mesh.CreateFaceVertexCountsAttr(counts)
        mesh.CreateFaceVertexIndicesAttr(indices)
        mesh.CreateSubdivisionSchemeAttr("none")
        bind(mesh.GetPrim(), look)
        for n, part in enumerate(collider_parts(letter, scale)):
            hull = UsdGeom.Mesh.Define(stage(), f"{path}/collider_{n}")
            hull.CreatePointsAttr([Gf.Vec3f(*map(float, p)) for p in part * facing])
            # PhysX rebuilds the hull from the points; the faces only need to be valid.
            hull.CreateFaceVertexCountsAttr([3] * (len(part) - 2))
            hull.CreateFaceVertexIndicesAttr([i for k in range(1, len(part) - 1) for i in (0, k, k + 1)])
            hull.CreatePurposeAttr(UsdGeom.Tokens.guide)
            UsdPhysics.CollisionAPI.Apply(hull.GetPrim())
            UsdPhysics.MeshCollisionAPI.Apply(hull.GetPrim()).CreateApproximationAttr("convexHull")
            physx = PhysxSchema.PhysxCollisionAPI.Apply(hull.GetPrim())
            physx.CreateContactOffsetAttr().Set(0.002)
            physx.CreateRestOffsetAttr().Set(0.0)
            bind(hull.GetPrim(), friction, physics=True)
        make_dynamic(body.GetPrim(), MASS_KG[letter] * scale ** 3,
                     centre_of_mass=(0, 0, 0.25 * self._geom.piece_height(letter)))
        return path

    # --- world commands ----------------------------------------------------

    def register(self, bridge) -> None:
        bridge.register("set_position", self._cmd_set_position)
        bridge.register("glide", self._cmd_glide)
        bridge.register("capture_glide", self._cmd_capture_glide)
        bridge.register("replace", self._cmd_replace)

    def update(self, sim_time: float) -> None:
        """Advance the running glide by one frame."""
        self._now = sim_time
        if self._glide is None:
            return
        index, start, end, began, done = self._glide
        t = (sim_time - began) / GLIDE_S
        across = _smooth((t - 0.25) / 0.5)
        height = LIFT * _smooth(min(t, 1 - t) / 0.25)
        x, y = (a + (b - a) * across for a, b in zip(start, end))
        self._bodies.teleport([index], [[x, y, self._geom.board_z + height]])
        if t >= 1.0:
            self._glide = None
            done(True, "")

    def objects(self) -> list[dict]:
        return self._bodies.objects()

    def _cmd_set_position(self, args, done) -> None:
        if self._glide is not None:
            self._glide[4](False, "interrupted by set_position")
            self._glide = None
        self._set_position(args["fen"], spread=args.get("spread", False))
        done(True, "")

    def _cmd_glide(self, args, done) -> None:
        self._start_glide(args["from"], self._by_hand(self._geom.square_center(args["to"])), done)

    def _cmd_capture_glide(self, args, done) -> None:
        self._start_glide(args["square"], self._taken_spot(self._taken), done)
        self._taken += 1

    def _cmd_replace(self, args, done) -> None:
        if args["piece"] != "Q":
            done(False, "only queen promotion is supported")
            return
        pawn = self._piece_on(args["square"])
        positions, _ = self._bodies.poses()
        queens = [self._bodies.index(i) for i, kind in self._inventory if kind == "Q"]
        free = [q for q in queens if self._geom.square_at(*positions[q][:2]) is None]
        if not free:
            done(False, "both white queens are on the board")
            return
        x, y, z = self._geom.square_center(args["square"])
        self._bodies.teleport([pawn, free[-1]], [self._box_spot(15), (x, y, z + DROP)])
        done(True, "")

    # --- helpers -----------------------------------------------------------

    def _start_glide(self, square: str, end_xy, done) -> None:
        if self._glide is not None:
            done(False, "another piece is still moving")
            return
        index = self._piece_on(square)
        positions, _ = self._bodies.poses()
        self._glide = (index, tuple(positions[index][:2]), end_xy, self._now, done)

    def _piece_on(self, square: str) -> int:
        x, y, z = self._geom.square_center(square)
        positions, _ = self._bodies.poses()
        distance = [math.dist(p[:2], (x, y)) if abs(p[2] - z) < 0.05 else math.inf for p in positions]
        index = min(range(len(distance)), key=distance.__getitem__)
        if distance[index] > self._geom.square / 2:
            raise ValueError(f"no piece on {square}")
        return index

    def _taken_spot(self, n: int) -> tuple[float, float]:
        """White's row of captured black pieces, on the robot's left beside the board."""
        row, column = divmod(n, 8)
        return (0.16 + column * OFF_BOARD_PITCH, 0.26 + row * OFF_BOARD_PITCH)

    def _box_spot(self, n: int) -> tuple[float, float, float]:
        """White pieces that are out of play, clear of the robot's own tray."""
        row, column = divmod(n, 8)
        return (0.16 + column * OFF_BOARD_PITCH, -0.46 - row * OFF_BOARD_PITCH, -self._cfg["sim"]["riser_height"])

    def _by_hand(self, spot) -> tuple[float, float]:
        """Where a person puts a piece: near the middle of the square, not exactly on it."""
        off = self._cfg["sim"]["human_offset_m"] * math.sqrt(self._hand.random())
        way = self._hand.uniform(0, 2 * math.pi)
        return spot[0] + off * math.cos(way), spot[1] + off * math.sin(way)

    def _set_position(self, fen: str, spread: bool = False) -> None:
        """Teleport every piece, then let it drop the last 2 mm.

        The renderer only follows bodies that really move. A piece teleported
        straight to rest keeps being drawn at its old square. With spread, pieces stand
        as a person leaves them instead of exactly in the middle.
        """
        fen_to_squares(fen)                     # reject a bad FEN before moving anything
        placed, unplaced = plan_placement(fen, self._inventory)
        board_z = self._geom.board_z
        self._taken = boxed = 0
        spots = []
        for piece_id, kind in self._inventory:
            if piece_id in placed:
                centre = self._geom.square_center(placed[piece_id])
                spots.append((*self._by_hand(centre), centre[2]) if spread else centre)
            elif piece_id == "q_spare":
                spots.append(self._geom.spare_queen)
            elif piece_id == "Q_spare":
                spots.append(self._box_spot(16))
            elif kind.islower():
                spots.append((*self._taken_spot(self._taken), board_z))
                self._taken += 1
            else:
                spots.append(self._box_spot(boxed))
                boxed += 1
        self._bodies.teleport(list(range(len(spots))), [(x, y, z + DROP) for x, y, z in spots])
