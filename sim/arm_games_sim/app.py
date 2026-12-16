"""Starting Isaac Sim, physics settings, the ROS clock and the main loop.

Call start_app() before importing anything from omni, pxr or isaacsim.core.
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("ARM_GAMES_ROOT", Path(__file__).resolve().parents[2]))
COMMON = ROOT / "ros2_ws" / "src" / "arm_games_common"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

RENDER_HZ = 60
PHYSICS_SCENE = "/World/PhysicsScene"


def _require_physx() -> None:
    from isaacsim.core.simulation_manager import SimulationManager

    engine = str(SimulationManager.get_active_physics_engine()).lower()
    if engine != "physx":
        raise RuntimeError(f"the active physics engine is {engine}, not physx")


def start_app(headless: bool):
    from isaacsim import SimulationApp

    app = SimulationApp({
        "headless": headless,
        # Nobody sees the window's own view when headless, so it is kept small to save time.
        "width": 320 if headless else 1920,
        "height": 180 if headless else 1080,
        "extra_args": [
            "--/exts/isaacsim.core.simulation_manager/default_engine=physx",
            "--/exts/isaacsim.physics.newton/auto_switch_on_startup=false",
        ],
    })
    import isaacsim.core.experimental.utils.app as app_utils
    import isaacsim.core.experimental.utils.stage as stage_utils
    from isaacsim.core.simulation_manager import SimulationManager

    app_utils.enable_extension("isaacsim.ros2.bridge")
    app.update()
    stage_utils.set_stage_units(meters_per_unit=1.0)
    SimulationManager.switch_physics_engine("physx")
    _require_physx()
    return app


def setup_physics(physics_hz: int) -> None:
    import omni.usd
    from isaacsim.core.simulation_manager import SimulationManager
    from pxr import Gf, PhysxSchema, UsdPhysics

    stage = omni.usd.get_context().get_stage()
    scene = UsdPhysics.Scene.Define(stage, PHYSICS_SCENE)
    scene.CreateGravityDirectionAttr().Set(Gf.Vec3f(0, 0, -1))
    scene.CreateGravityMagnitudeAttr().Set(9.81)
    physx = PhysxSchema.PhysxSceneAPI.Apply(scene.GetPrim())
    physx.CreateSolverTypeAttr().Set("TGS")
    physx.CreateEnableCCDAttr().Set(True)
    physx.CreateEnableStabilizationAttr().Set(True)
    # Raise the floor so every body and the arm get at least these counts.
    physx.CreateMinPositionIterationCountAttr().Set(64)
    physx.CreateMinVelocityIterationCountAttr().Set(16)
    SimulationManager.setup_simulation(dt=1.0 / physics_hz, device="cpu")


def add_clock() -> None:
    import omni.graph.core as og

    keys = og.Controller.Keys
    og.Controller.edit(
        {"graph_path": "/World/ClockGraph", "evaluator_name": "execution"},
        {
            keys.CREATE_NODES: [
                ("Tick", "omni.graph.action.OnPlaybackTick"),
                ("SimTime", "isaacsim.core.nodes.IsaacReadSimulationTime"),
                ("Context", "isaacsim.ros2.bridge.ROS2Context"),
                ("Clock", "isaacsim.ros2.bridge.ROS2PublishClock"),
            ],
            keys.CONNECT: [
                ("Tick.outputs:tick", "Clock.inputs:execIn"),
                ("Context.outputs:context", "Clock.inputs:context"),
                ("SimTime.outputs:simulationTime", "Clock.inputs:timeStamp"),
            ],
        },
    )


def set_view(eye, target) -> None:
    """Point the window's own camera at the scene."""
    from isaacsim.core.rendering_manager import ViewportManager

    ViewportManager.set_camera_view("/OmniverseKit_Persp", eye=list(eye), target=list(target))


def run_loop(app, on_frame=None) -> None:
    """Play until the app closes. Sim time never runs ahead of wall time."""
    import isaacsim.core.experimental.utils.app as app_utils
    from isaacsim.core.simulation_manager import SimulationManager

    app_utils.play()
    app.update()
    _require_physx()
    print("SIM READY", flush=True)
    frame_s = 1.0 / RENDER_HZ
    next_frame = time.monotonic()
    while app.is_running():
        app.update()
        if on_frame is not None and app_utils.is_playing():
            on_frame(SimulationManager.get_simulation_time())
        next_frame = max(next_frame + frame_s, time.monotonic() - frame_s)
        time.sleep(max(0.0, next_frame - time.monotonic()))
    app.close()
