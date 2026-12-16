"""Small USD authoring helpers: boxes, meshes, materials, and tracked rigid bodies."""
import numpy as np


def stage():
    import omni.usd

    return omni.usd.get_context().get_stage()


def colour_material(path: str, rgb, roughness: float = 0.6):
    from pxr import Gf, Sdf, UsdShade

    material = UsdShade.Material.Define(stage(), path)
    shader = UsdShade.Shader.Define(stage(), path + "/shader")
    shader.CreateIdAttr("UsdPreviewSurface")
    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*rgb))
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(roughness)
    material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return material


def friction_material(path: str, static: float = 1.0, dynamic: float = 0.8, *, slippery: bool = False):
    """Friction is averaged with the other surface's, unless this one is slippery: then the lower one counts."""
    from pxr import PhysxSchema, UsdPhysics, UsdShade

    material = UsdShade.Material.Define(stage(), path)
    physics = UsdPhysics.MaterialAPI.Apply(material.GetPrim())
    physics.CreateStaticFrictionAttr().Set(static)
    physics.CreateDynamicFrictionAttr().Set(dynamic)
    physics.CreateRestitutionAttr().Set(0.0)
    if slippery:
        PhysxSchema.PhysxMaterialAPI.Apply(material.GetPrim()).CreateFrictionCombineModeAttr().Set("min")
    return material


def bind(prim, material, *, physics: bool = False) -> None:
    from pxr import UsdShade

    UsdShade.MaterialBindingAPI.Apply(prim).Bind(
        material, UsdShade.Tokens.strongerThanDescendants, "physics" if physics else UsdShade.Tokens.allPurpose)


def add_box(path: str, size, centre, colour=None, *, collides: bool = True, friction=None):
    """A static box. Its parent transform holds the position, as PhysX wants for scaled cubes."""
    from pxr import Gf, UsdGeom, UsdPhysics

    xform = UsdGeom.Xform.Define(stage(), path)
    UsdGeom.XformCommonAPI(xform).SetTranslate(Gf.Vec3d(*map(float, centre)))
    cube = UsdGeom.Cube.Define(stage(), path + "/shape")
    cube.CreateSizeAttr().Set(1.0)
    UsdGeom.XformCommonAPI(cube).SetScale(Gf.Vec3f(*map(float, size)))
    if colour is not None:
        bind(cube.GetPrim(), colour)
    if collides:
        UsdPhysics.CollisionAPI.Apply(cube.GetPrim())
        if friction is not None:
            bind(cube.GetPrim(), friction, physics=True)
    return xform.GetPrim()


def make_dynamic(prim, mass_kg: float, centre_of_mass=None) -> None:
    from pxr import Gf, PhysxSchema, UsdPhysics

    UsdPhysics.RigidBodyAPI.Apply(prim)
    mass = UsdPhysics.MassAPI.Apply(prim)
    mass.CreateMassAttr().Set(float(mass_kg))
    if centre_of_mass is not None:
        mass.CreateCenterOfMassAttr().Set(Gf.Vec3f(*map(float, centre_of_mass)))
    physx = PhysxSchema.PhysxRigidBodyAPI.Apply(prim)
    physx.CreateSolverPositionIterationCountAttr().Set(64)
    physx.CreateSolverVelocityIterationCountAttr().Set(16)
    # Without a limit, a light piece is flicked away when the fingers let go.
    physx.CreateMaxDepenetrationVelocityAttr().Set(0.05)


class Bodies:
    """Rigid bodies reported in the world state, with poses read from and written to physics."""

    def __init__(self, ids: list[str], kinds: list[str], paths: list[str]):
        from isaacsim.core.experimental.prims import RigidPrim

        self.ids, self.kinds = list(ids), list(kinds)
        self._view = RigidPrim(paths, reset_xform_op_properties=True)

    def index(self, body_id: str) -> int:
        return self.ids.index(body_id)

    def poses(self) -> tuple[np.ndarray, np.ndarray]:
        """Positions (N,3) and quaternions (N,4) as x, y, z, w."""
        positions, wxyz = self._view.get_world_poses()
        return positions.numpy().astype(float), np.roll(wxyz.numpy().astype(float), -1, axis=1)

    def teleport(self, indices: list[int], positions, quats_xyzw=None) -> None:
        """Place bodies at rest, upright by default."""
        count = len(indices)
        if count == 0:
            return
        if quats_xyzw is None:
            quats_xyzw = np.tile([0.0, 0.0, 0.0, 1.0], (count, 1))
        wxyz = np.roll(np.asarray(quats_xyzw, dtype=np.float32).reshape(count, 4), 1, axis=1)
        self._view.set_world_poses(positions=np.asarray(positions, dtype=np.float32).reshape(count, 3),
                                   orientations=wxyz, indices=list(indices))
        zero = np.zeros((count, 3), dtype=np.float32)
        self._view.set_velocities(linear_velocities=zero, angular_velocities=zero, indices=list(indices))

    def objects(self) -> list[dict]:
        positions, quats = self.poses()
        return [{
            "id": body_id, "kind": kind,
            "xyz": [round(float(v), 6) for v in p],
            "quat_xyzw": [round(float(v), 6) for v in q],
            "up_z": round(float(1 - 2 * (q[0] ** 2 + q[1] ** 2)), 6),
        } for body_id, kind, p, q in zip(self.ids, self.kinds, positions, quats)]
