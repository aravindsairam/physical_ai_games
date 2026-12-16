"""Turns the one-arm robot files into the two-arm ones, so there is only one set to maintain.

Every name belonging to an arm gets a prefix, "left_" or "right_". Used at launch.
"""
import copy
from xml.etree.ElementTree import tostring

import defusedxml.ElementTree as ET

PREFIXES = ("left_", "right_")
JOINTS = tuple(f"joint{i}" for i in range(1, 7)) + ("gripper_joint1", "gripper_joint2")
# What carries a prefix inside settings files: joints, planning groups and controllers.
OWNED = frozenset(JOINTS + ("arm", "gripper", "arm_controller", "gripper_controller"))
WORLD, BASE_JOINT = "world", "world_to_base"


def prefix_names(names, prefix: str) -> list[str]:
    return [prefix + name for name in names]


def strip_names(names, prefix: str) -> list[str]:
    for name in names:
        if not name.startswith(prefix):
            raise ValueError(f"{name} does not start with {prefix}")
    return [name[len(prefix):] for name in names]


def _rename(element, attribute: str, prefix: str) -> None:
    if element.get(attribute) not in (None, WORLD):
        element.set(attribute, prefix + element.get(attribute))


def two_arm_urdf(xml: str, bases: dict) -> str:
    """bases: prefix -> (xyz of the arm's base in the world, yaw in radians)."""
    source = ET.fromstring(xml)
    merged = copy.deepcopy(source)
    for child in list(merged):
        merged.remove(child)
    merged.append(next(link for link in source.findall("link") if link.get("name") == WORLD))
    for prefix, (xyz, yaw) in bases.items():
        arm = copy.deepcopy(source)
        for item in arm:
            if item.tag == "link" and item.get("name") == WORLD:
                continue
            _rename(item, "name", prefix)
            for part in item.iter():
                if part is item:
                    continue
                if part.tag in ("parent", "child"):
                    _rename(part, "link", prefix)
                elif part.tag == "mimic":
                    _rename(part, "joint", prefix)
                elif part.tag == "joint":                   # inside ros2_control
                    _rename(part, "name", prefix)
                elif part.tag == "param" and part.get("name", "").endswith("_topic"):
                    part.text = f"/{prefix.rstrip('_')}/prefixed_{part.get('name').removesuffix('_topic')}"
            if item.tag == "joint" and item.get("name") == prefix + BASE_JOINT:
                item.find("origin").set("xyz", " ".join(map(str, xyz)))
                item.find("origin").set("rpy", f"0 0 {yaw}")
            merged.append(item)
    return tostring(merged, encoding="unicode")


def two_arm_srdf(xml: str) -> str:
    source = ET.fromstring(xml)
    merged = copy.deepcopy(source)
    for child in list(merged):
        merged.remove(child)
    for prefix in PREFIXES:
        for item in copy.deepcopy(source):
            for part in item.iter():
                if part.tag != "group_state":               # "ready" stays "ready", for each arm's group
                    _rename(part, "name", prefix)
                for attribute in ("base_link", "tip_link", "parent_link", "link1", "link2", "group"):
                    _rename(part, attribute, prefix)
            merged.append(item)
    return tostring(merged, encoding="unicode")


def _prefixed(tree, prefix: str):
    if isinstance(tree, dict):
        return {_prefixed(k, prefix): _prefixed(v, prefix) for k, v in tree.items()}
    if isinstance(tree, (list, tuple)):
        return [_prefixed(v, prefix) for v in tree]
    return prefix + tree if isinstance(tree, str) and tree in OWNED else tree


def _merged(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return {k: _merged(a[k], b[k]) if k in a and k in b else a.get(k, b.get(k)) for k in {**a, **b}}
    return a + b if isinstance(a, list) and a != b else a


def two_arm_tree(tree: dict) -> dict:
    """Settings for both arms from one arm's: what belongs to an arm is doubled, the rest is shared."""
    left, right = (_prefixed(tree, prefix) for prefix in PREFIXES)
    return _merged(left, right)
