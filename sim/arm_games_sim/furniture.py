"""The chess table and its lights, and grippy fingers."""
from .shapes import add_box, bind, colour_material, friction_material, stage

TABLE_SIZE = (1.2, 1.2, 0.04)


def add_table(table_z: float):
    """Table top at table_z, a pedestal under the arm, and lights."""
    from isaacsim.core.experimental.objects import DistantLight, DomeLight

    wood = colour_material("/World/looks/table", (0.32, 0.30, 0.28), 0.8)
    grip = friction_material("/World/physics/grip")
    add_box("/World/table", TABLE_SIZE, (0.25, 0.0, table_z - TABLE_SIZE[2] / 2), wood, friction=grip)
    add_box("/World/pedestal", (0.16, 0.16, -table_z), (0.0, 0.0, table_z / 2),
            colour_material("/World/looks/pedestal", (0.12, 0.12, 0.13)), collides=False)
    DomeLight("/World/lights/dome").set_intensities(intensities=[700])
    DistantLight("/World/lights/key", angles=[4.0]).set_intensities(intensities=[900])
    return grip


def grip_fingers(arm_path: str, friction) -> None:
    from pxr import Usd

    for prim in Usd.PrimRange(stage().GetPrimAtPath(arm_path)):
        if prim.GetName() in ("gripper_left", "gripper_right") and prim.GetParent().GetName() == "gripper_end":
            bind(prim, friction, physics=True)
