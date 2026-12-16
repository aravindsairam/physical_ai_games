"""JSON messages between the simulator and the ROS side, carried in std_msgs/String.

A world object is {"id", "kind", "xyz", "quat_xyzw", "up_z"}. up_z is the z
component of the object's own up axis, so 1.0 means upright.
"""
import json

COMMAND_TOPIC, RESULT_TOPIC, STATE_TOPIC = "/world/command", "/world/result", "/world/state"


def _load(text: str, **fields) -> dict:
    """Parse a JSON object and check that each named field has the given type."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"not JSON: {error}") from error
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    for name, kind in fields.items():
        if not isinstance(data.get(name), kind):
            raise ValueError(f"missing or bad field {name!r}")
    return data


def encode_command(cmd_id: int, name: str, **args) -> str:
    return json.dumps({"id": cmd_id, "cmd": name, "args": args})


def decode_command(text: str) -> tuple[int, str, dict]:
    data = _load(text, id=int, cmd=str, args=dict)
    return data["id"], data["cmd"], data["args"]


def encode_result(cmd_id: int, ok: bool, detail: str = "") -> str:
    return json.dumps({"id": cmd_id, "ok": ok, "detail": detail})


def decode_result(text: str) -> tuple[int, bool, str]:
    data = _load(text, id=int, ok=bool, detail=str)
    return data["id"], data["ok"], data["detail"]


def encode_state(sim_time: float, objects: list[dict]) -> str:
    return json.dumps({"t": sim_time, "objects": objects})


def decode_state(text: str) -> tuple[float, list[dict]]:
    data = _load(text, t=(int, float), objects=list)
    return data["t"], data["objects"]
