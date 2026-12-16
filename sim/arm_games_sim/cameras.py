"""Cameras that publish RGB images over ROS 2."""
import math

from .shapes import stage

APERTURE_MM = 20.955
RATE_HZ = 5                     # of sim time; rendering less often keeps the sim fast
LIVE_HZ = 15
LIVE_RESOLUTION = (960, 540)


def focal_length(field_of_view_deg: float) -> float:
    """The lens, in millimetres, for this horizontal field of view."""
    return APERTURE_MM / 2 / math.tan(math.radians(field_of_view_deg / 2))


def place_camera(path: str, eye, target, up, focal_length_mm: float, aspect: float = 1.0):
    from pxr import Gf, UsdGeom

    camera = UsdGeom.Camera.Define(stage(), path)
    camera.CreateFocalLengthAttr().Set(float(focal_length_mm))
    camera.CreateHorizontalApertureAttr().Set(APERTURE_MM)
    camera.CreateVerticalApertureAttr().Set(APERTURE_MM / aspect)
    camera.CreateClippingRangeAttr().Set(Gf.Vec2f(0.01, 100.0))
    view = Gf.Matrix4d().SetLookAt(Gf.Vec3d(*map(float, eye)), Gf.Vec3d(*map(float, target)),
                                   Gf.Vec3d(*map(float, up)))
    camera.MakeMatrixXform().Set(view.GetInverse())
    return camera


def add_camera(name: str, eye, target, up, focal_length_mm: float, resolution=(1024, 1024), *,
               rate_hz: float = RATE_HZ, parent: str = "/World/cameras") -> None:
    """Publishes sensor_msgs/Image on /cam/{name}/rgb. With a robot link as parent the camera rides on it,
    and eye, target and up are in that link's frame."""
    import omni.graph.core as og
    import usdrt.Sdf
    from pxr import Sdf

    path = f"{parent}/camera_{name}"
    camera = place_camera(path, eye, target, up, focal_length_mm, resolution[0] / resolution[1])
    camera.GetPrim().CreateAttribute("omni:sensor:tickRate", Sdf.ValueTypeNames.Float).Set(float(rate_hz))
    keys = og.Controller.Keys
    og.Controller.edit(
        {"graph_path": f"/World/camera_graphs/{name}", "evaluator_name": "execution"},
        {
            keys.CREATE_NODES: [
                ("Tick", "omni.graph.action.OnPlaybackTick"),
                ("Product", "isaacsim.core.nodes.IsaacCreateRenderProduct"),
                ("Context", "isaacsim.ros2.bridge.ROS2Context"),
                ("Rgb", "isaacsim.ros2.bridge.ROS2CameraHelper"),
                # Best effort: with reliable delivery, a viewer that dies without saying goodbye
                # blocks the queue and the camera stops for everyone, Claude included.
                ("Delivery", "isaacsim.ros2.bridge.ROS2QoSProfile"),
            ],
            keys.CONNECT: [
                ("Tick.outputs:tick", "Product.inputs:execIn"),
                ("Product.outputs:execOut", "Rgb.inputs:execIn"),
                ("Product.outputs:renderProductPath", "Rgb.inputs:renderProductPath"),
                ("Context.outputs:context", "Rgb.inputs:context"),
                ("Delivery.outputs:qosProfile", "Rgb.inputs:qosProfile"),
            ],
            keys.SET_VALUES: [
                ("Delivery.inputs:createProfile", "Custom"),
                ("Delivery.inputs:reliability", "bestEffort"),
                ("Delivery.inputs:history", "keepLast"),
                ("Delivery.inputs:depth", 1),
                ("Product.inputs:cameraPrim", [usdrt.Sdf.Path(path)]),
                ("Product.inputs:width", int(resolution[0])),
                ("Product.inputs:height", int(resolution[1])),
                ("Rgb.inputs:type", "rgb"),
                ("Rgb.inputs:topicName", f"cam/{name}/rgb"),
                ("Rgb.inputs:frameId", f"cam_{name}"),
                ("Rgb.inputs:resetSimulationTimeOnStop", True),
            ],
        },
    )
