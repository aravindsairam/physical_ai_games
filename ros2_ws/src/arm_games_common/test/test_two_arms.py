import math

import defusedxml.ElementTree as ET
import pytest
from arm_games_common.two_arms import prefix_names, strip_names, two_arm_srdf, two_arm_tree, two_arm_urdf

URDF = """<robot name="r"><link name="world"/><link name="base_link"/>
<joint name="world_to_base" type="fixed"><origin xyz="0 0 0" rpy="0 0 0"/><parent link="world"/><child link="base_link"/></joint>
<link name="link1"><visual><geometry><mesh filename="package://p/meshes/link1.stl"/></geometry></visual></link>
<joint name="joint1" type="revolute"><parent link="base_link"/><child link="link1"/></joint>
<joint name="joint2" type="revolute"><parent link="base_link"/><child link="link1"/><mimic joint="joint1"/></joint>
<ros2_control name="x" type="system"><hardware><param name="joint_commands_topic">/isaac_joint_commands</param>
<param name="joint_states_topic">/isaac_joint_states</param></hardware><joint name="joint1"/></ros2_control></robot>"""
BASES = {"left_": ((-0.48, 0.0, -0.16), 0.0), "right_": ((0.48, 0.0, -0.16), math.pi)}


def test_two_arm_urdf():
    out = two_arm_urdf(URDF, BASES)
    root = ET.fromstring(out)
    assert [x.get("name") for x in root.findall("link")] == [
        "world", "left_base_link", "left_link1", "right_base_link", "right_link1"]
    joints = {j.get("name"): j for j in root.findall("joint")}
    assert set(joints) == {p + n for p in ("left_", "right_") for n in ("world_to_base", "joint1", "joint2")}
    j = joints["left_joint1"]
    assert (j.find("parent").get("link"), j.find("child").get("link")) == ("left_base_link", "left_link1")
    assert joints["right_joint2"].find("mimic").get("joint") == "right_joint1"
    base = joints["right_world_to_base"]
    assert base.find("parent").get("link") == "world"
    assert [float(v) for v in base.find("origin").get("xyz").split()] == [0.48, 0.0, -0.16]
    assert float(base.find("origin").get("rpy").split()[2]) == pytest.approx(math.pi)
    assert out.count("package://p/meshes/link1.stl") == 2


def test_each_arm_gets_its_own_topics():
    blocks = ET.fromstring(two_arm_urdf(URDF, BASES)).findall("ros2_control")
    assert [b.get("name") for b in blocks] == ["left_x", "right_x"]
    assert [p.text for p in blocks[0].iter("param")] == ["/left/prefixed_joint_commands", "/left/prefixed_joint_states"]
    assert [j.get("name") for j in blocks[1].iter("joint")] == ["right_joint1"]


def test_two_arm_srdf():
    srdf = """<robot name="r"><group name="arm"><chain base_link="base_link" tip_link="gripper_tcp"/></group>
    <group name="gripper"><joint name="gripper_joint1"/></group>
    <end_effector name="eef" parent_link="gripper_end" group="gripper"/>
    <group_state name="ready" group="arm"><joint name="joint1" value="0.5"/></group_state>
    <disable_collisions link1="base_link" link2="link1" reason="Adjacent"/></robot>"""
    root = ET.fromstring(two_arm_srdf(srdf))
    assert [g.get("name") for g in root.findall("group")] == ["left_arm", "left_gripper", "right_arm", "right_gripper"]
    chain = root.find("group[@name='right_arm']/chain")
    assert (chain.get("base_link"), chain.get("tip_link")) == ("right_base_link", "right_gripper_tcp")
    states = root.findall("group_state")
    assert [(s.get("name"), s.get("group"), s.find("joint").get("name"), s.find("joint").get("value")) for s in states] \
        == [("ready", "left_arm", "left_joint1", "0.5"), ("ready", "right_arm", "right_joint1", "0.5")]
    pairs = [(d.get("link1"), d.get("link2")) for d in root.findall("disable_collisions")]
    assert pairs == [("left_base_link", "left_link1"), ("right_base_link", "right_link1")]
    eef = root.findall("end_effector")[1]
    assert (eef.get("parent_link"), eef.get("group")) == ("right_gripper_end", "right_gripper")


def test_two_arm_tree():
    tree = {"rate": 100, "interfaces": ["position"], "names": ["arm_controller", "gripper_controller"],
            "arm_controller": {"joints": ["joint1", "joint6"], "ns": "follow"}, "broadcaster": {"type": "t"},
            "limits": {"joint1": {"max": 2.0}}, "kinematics": {"arm": {"solver": "kdl"}}}
    assert two_arm_tree(tree) == {
        "rate": 100, "interfaces": ["position"], "broadcaster": {"type": "t"},
        "names": ["left_arm_controller", "left_gripper_controller", "right_arm_controller", "right_gripper_controller"],
        "left_arm_controller": {"joints": ["left_joint1", "left_joint6"], "ns": "follow"},
        "right_arm_controller": {"joints": ["right_joint1", "right_joint6"], "ns": "follow"},
        "limits": {"left_joint1": {"max": 2.0}, "right_joint1": {"max": 2.0}},
        "kinematics": {"left_arm": {"solver": "kdl"}, "right_arm": {"solver": "kdl"}}}


def test_names_round_trip():
    names = ["joint1", "gripper_joint1"]
    assert prefix_names(names, "left_") == ["left_joint1", "left_gripper_joint1"]
    assert strip_names(prefix_names(names, "left_"), "left_") == names
    with pytest.raises(ValueError, match="right_joint1"):
        strip_names(["right_joint1"], "left_")
