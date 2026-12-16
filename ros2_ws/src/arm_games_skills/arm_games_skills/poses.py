"""Quaternion helpers for tool poses. Quaternions are (x, y, z, w)."""
import math

# Tool z points to world -z and tool x along world +x.
TCP_DOWN_QUAT = (1.0, 0.0, 0.0, 0.0)


def quat_multiply(a, b) -> tuple[float, float, float, float]:
    """The rotation b followed by the rotation a."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def top_down_quat(yaw_rad: float) -> tuple[float, float, float, float]:
    """TCP_DOWN_QUAT turned by yaw_rad about the world's z axis."""
    return quat_multiply((0.0, 0.0, math.sin(yaw_rad / 2), math.cos(yaw_rad / 2)), TCP_DOWN_QUAT)


def rotate_vector(quat_xyzw, v) -> tuple[float, float, float]:
    x, y, z, w = quat_xyzw
    return quat_multiply(quat_multiply(quat_xyzw, (*v, 0.0)), (-x, -y, -z, w))[:3]
