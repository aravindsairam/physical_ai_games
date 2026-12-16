"""The reBot arm in the stage and its ROS 2 joint bridge."""
from .app import ROOT

GRIPPER_JOINTS = ("gripper_joint1", "gripper_joint2")
FINGER_LINKS = ("gripper_left", "gripper_right")
BLADE_LENGTH = 0.0588


def _stage():
    import omni.usd

    return omni.usd.get_context().get_stage()


def articulation_root(prim_path: str) -> str:
    from pxr import Usd, UsdPhysics

    for prim in Usd.PrimRange(_stage().GetPrimAtPath(prim_path)):
        if prim.HasAPI(UsdPhysics.ArticulationRootAPI):
            return str(prim.GetPath())
    raise RuntimeError(f"no articulation root under {prim_path}")


def link_path(prim_path: str, link: str) -> str:
    from pxr import Usd, UsdPhysics

    for prim in Usd.PrimRange(_stage().GetPrimAtPath(prim_path)):
        if prim.GetName() == link and prim.HasAPI(UsdPhysics.RigidBodyAPI):
            return str(prim.GetPath())
    raise RuntimeError(f"no link {link} under {prim_path}")


def add_hand_camera_mount(prim_path: str) -> str:
    """A small camera body on the gripper, for the eye only. Returns the link the cameras ride on."""
    import math

    from arm_games_common.hand_camera import CAMERA_BODY, CAMERA_BODY_CENTRE, CAMERA_PITCH
    from pxr import Gf, UsdGeom

    from .shapes import add_box, bind, colour_material

    link = link_path(prim_path, "gripper_end")
    body = UsdGeom.XformCommonAPI(UsdGeom.Xform.Define(_stage(), link + "/camera_body"))
    body.SetTranslate(Gf.Vec3d(*CAMERA_BODY_CENTRE))
    body.SetRotate(Gf.Vec3f(0, math.degrees(CAMERA_PITCH), 0))
    shape = UsdGeom.Cube.Define(_stage(), link + "/camera_body/shape")
    shape.CreateSizeAttr().Set(1.0)
    UsdGeom.XformCommonAPI(shape).SetScale(Gf.Vec3f(*CAMERA_BODY))
    black = colour_material("/World/looks/camera_body", (0.03, 0.03, 0.035), 0.4)
    bind(shape.GetPrim(), black)

    foot = 0.030                                            # inside the gripper housing
    add_box(link + "/camera_bracket", (0.006, 0.014, CAMERA_BODY_CENTRE[2] - foot),
            (CAMERA_BODY_CENTRE[0] - 0.004, 0, (CAMERA_BODY_CENTRE[2] + foot) / 2), black, collides=False)
    return link


def _flatten_fingers(prim_path: str) -> None:
    """Replace each finger's collision mesh with two clean hulls: the blade and its carriage.

    The finger's inner face has a 2 mm pocket for a pad. Convex decomposition turns
    that into lumps that squeeze round objects sideways; the hull spans it, as a
    fitted pad would. The blade runs 58 mm back from the fingertip.
    """
    import numpy as np
    from pxr import Gf, Usd, UsdGeom, UsdPhysics

    stage = _stage()
    cache = UsdGeom.XformCache()
    root = stage.GetPrimAtPath(prim_path)
    links = [p for p in Usd.PrimRange(root) if p.GetName() in FINGER_LINKS and p.HasAPI(UsdPhysics.RigidBodyAPI)]
    for link in links:
        colliders = [p for p in Usd.PrimRange(link, Usd.TraverseInstanceProxies()) if p.HasAPI(UsdPhysics.CollisionAPI)]
        points = []
        for prim in colliders:
            to_link = cache.GetLocalToWorldTransform(prim) * cache.GetLocalToWorldTransform(link).GetInverse()
            points += [to_link.Transform(Gf.Vec3d(*map(float, p))) for p in UsdGeom.Mesh(prim).GetPointsAttr().Get()]
            UsdPhysics.CollisionAPI(prim).CreateCollisionEnabledAttr().Set(False)
        cloud = np.array(points)
        # Distance behind the fingertip, measured along the gripper's approach axis (gripper_end +x).
        to_hand = cache.GetLocalToWorldTransform(link) * cache.GetLocalToWorldTransform(link.GetParent()).GetInverse()
        depth = np.array([to_hand.Transform(Gf.Vec3d(*map(float, p)))[0] for p in cloud])
        for name, part in (("blade", cloud[depth > -BLADE_LENGTH]), ("carriage", cloud[depth <= -BLADE_LENGTH])):
            hull = UsdGeom.Mesh.Define(stage, link.GetPath().AppendChild("collider_" + name))
            part = np.unique(part.round(5), axis=0)
            hull.CreatePointsAttr([Gf.Vec3f(*map(float, p)) for p in part])
            hull.CreateFaceVertexCountsAttr([3] * (len(part) - 2))
            hull.CreateFaceVertexIndicesAttr([i for k in range(1, len(part) - 1) for i in (0, k, k + 1)])
            hull.CreatePurposeAttr(UsdGeom.Tokens.guide)
            UsdPhysics.CollisionAPI.Apply(hull.GetPrim())
            UsdPhysics.MeshCollisionAPI.Apply(hull.GetPrim()).CreateApproximationAttr("convexHull")


def _couple_fingers(prim_path: str) -> None:
    """Make the second finger mirror the first, as the real gripper's rack does.

    Without this, two equal finger forces cancel and nothing centres the object.
    PhysX keeps q2 + gearing * q1 + offset = 0.
    """
    from pxr import PhysxSchema, UsdPhysics

    leader, follower = (_stage().GetPrimAtPath(f"{prim_path}/Physics/{name}") for name in GRIPPER_JOINTS)
    mimic = PhysxSchema.PhysxMimicJointAPI.Apply(follower, UsdPhysics.Tokens.rotX)
    mimic.CreateReferenceJointRel().SetTargets([leader.GetPath()])
    mimic.CreateGearingAttr().Set(-1.0)
    mimic.CreateOffsetAttr().Set(0.0)


def add_arm(prim_path: str, cfg: dict, base_xyz=(0.0, 0.0, 0.0), base_yaw_deg: float = 0.0) -> None:
    from pxr import Gf, PhysxSchema, UsdGeom, UsdPhysics

    stage = _stage()
    prim = stage.DefinePrim(prim_path, "Xform")
    prim.GetReferences().AddReference(str(ROOT / cfg["sim"]["arm_usd"]))
    xform = UsdGeom.XformCommonAPI(prim)
    xform.SetTranslate(Gf.Vec3d(*base_xyz))
    xform.SetRotate(Gf.Vec3f(0, 0, base_yaw_deg))

    articulation = PhysxSchema.PhysxArticulationAPI.Apply(stage.GetPrimAtPath(articulation_root(prim_path)))
    articulation.CreateSolverPositionIterationCountAttr().Set(64)
    articulation.CreateSolverVelocityIterationCountAttr().Set(16)
    # MoveIt checks self-collision on the exact meshes; PhysX would use coarse hulls that touch.
    articulation.CreateEnabledSelfCollisionsAttr().Set(False)
    for name in GRIPPER_JOINTS:
        joint = stage.GetPrimAtPath(f"{prim_path}/Physics/{name}")
        drive = UsdPhysics.DriveAPI.Get(joint, "linear")
        drive.GetMaxForceAttr().Set(float(cfg["sim"]["gripper_max_force_n"]))
    _flatten_fingers(prim_path)
    _couple_fingers(prim_path)


def add_joint_bridge(prim_path: str, namespace: str = "") -> None:
    import omni.graph.core as og
    import usdrt.Sdf

    root = articulation_root(prim_path)
    topic = lambda name: f"{namespace}/{name}" if namespace else name
    keys = og.Controller.Keys
    og.Controller.edit(
        {"graph_path": f"/World/{prim_path.strip('/').replace('/', '_')}_bridge", "evaluator_name": "execution"},
        {
            keys.CREATE_NODES: [
                ("Tick", "omni.graph.action.OnPlaybackTick"),
                ("SimTime", "isaacsim.core.nodes.IsaacReadSimulationTime"),
                ("Context", "isaacsim.ros2.bridge.ROS2Context"),
                ("ReadJoints", "isaacsim.sensors.physics.IsaacReadJointState"),
                ("PubJoints", "isaacsim.ros2.bridge.ROS2PublishJointState"),
                ("SubJoints", "isaacsim.ros2.bridge.ROS2SubscribeJointState"),
                ("Control", "isaacsim.core.nodes.IsaacArticulationController"),
                ("PubTf", "isaacsim.ros2.bridge.ROS2PublishTransformTree"),
            ],
            keys.CONNECT: [
                ("Tick.outputs:tick", "ReadJoints.inputs:execIn"),
                ("ReadJoints.outputs:execOut", "PubJoints.inputs:execIn"),
                ("ReadJoints.outputs:jointNames", "PubJoints.inputs:jointNames"),
                ("ReadJoints.outputs:jointPositions", "PubJoints.inputs:jointPositions"),
                ("ReadJoints.outputs:jointVelocities", "PubJoints.inputs:jointVelocities"),
                ("ReadJoints.outputs:jointEfforts", "PubJoints.inputs:jointEfforts"),
                ("ReadJoints.outputs:jointDofTypes", "PubJoints.inputs:jointDofTypes"),
                ("ReadJoints.outputs:stageMetersPerUnit", "PubJoints.inputs:stageMetersPerUnit"),
                ("ReadJoints.outputs:sensorTime", "PubJoints.inputs:sensorTime"),
                ("Context.outputs:context", "PubJoints.inputs:context"),
                ("Tick.outputs:tick", "SubJoints.inputs:execIn"),
                ("Context.outputs:context", "SubJoints.inputs:context"),
                ("Tick.outputs:tick", "Control.inputs:execIn"),
                ("SubJoints.outputs:jointNames", "Control.inputs:jointNames"),
                ("SubJoints.outputs:positionCommand", "Control.inputs:positionCommand"),
                ("Tick.outputs:tick", "PubTf.inputs:execIn"),
                ("Context.outputs:context", "PubTf.inputs:context"),
                ("SimTime.outputs:simulationTime", "PubTf.inputs:timeStamp"),
            ],
            keys.SET_VALUES: [
                ("ReadJoints.inputs:prim", [usdrt.Sdf.Path(root)]),
                ("Control.inputs:robotPath", root),
                ("PubTf.inputs:targetPrims", [usdrt.Sdf.Path(root)]),
                ("PubJoints.inputs:topicName", topic("isaac_joint_states")),
                ("SubJoints.inputs:topicName", topic("isaac_joint_commands")),
                ("PubTf.inputs:topicName", topic("sim_tf")),
            ],
        },
    )
