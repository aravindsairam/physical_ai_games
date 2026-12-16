"""Runs robot skills, one at a time, behind the /run_skill action."""
import json
import threading
import traceback

from .pick_place import SkillResult

ACTION = "/run_skill"
UNKNOWN_SKILL, SKILL_FAILED = "unknown skill", "skill failed"


def dispatch(skills, name: str, args_json: str) -> SkillResult:
    """Call one of skills.SKILLS by name; trouble becomes a failed result."""
    if name not in skills.SKILLS:
        return SkillResult(False, UNKNOWN_SKILL)
    try:
        return getattr(skills, name)(**(json.loads(args_json) if args_json else {}))
    except Exception:
        traceback.print_exc()
        return SkillResult(False, SKILL_FAILED)


def build_chess_skills(node, cfg: dict):
    from arm_games_common.geometry import BoardGeometry

    from .chess_skills import ChessSkills
    from .motion import MotionClient
    from .workcell import add_chess_workcell

    add_chess_workcell(node, cfg)
    motion = cfg["motion"]
    return ChessSkills(MotionClient(node), BoardGeometry.from_config(cfg),
                       safe_height=motion["safe_height"], grasp_yaw_deg=motion["grasp_yaw_deg"])


def build_cube_skills(node, cfg: dict):
    from .cube_primitives import CubeRig
    from .cube_skills import CubeSkills
    from .cube_workcell import add_cube_workcell, make_cube_arms
    from .world_client import WorldClient

    add_cube_workcell(node, cfg)
    # All the skills get of the simulated world is the switch for the cube's mechanism.
    return CubeSkills(make_cube_arms(node), CubeRig.from_config(cfg), mechanism=WorldClient(node).send)


GAMES = {"chess": build_chess_skills, "cube": build_cube_skills}


def main():
    import rclpy
    from arm_games_common.config import load_config
    from arm_games_msgs.action import RunSkill
    from rclpy.action import ActionServer
    from rclpy.callback_groups import ReentrantCallbackGroup
    from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor

    rclpy.init()
    node = rclpy.create_node("skill_server")
    executor = MultiThreadedExecutor(num_threads=6)
    executor.add_node(node)
    spinner = threading.Thread(target=executor.spin, daemon=True)
    spinner.start()
    game = node.declare_parameter("game", "chess").value
    skills = GAMES[game](node, load_config())
    one_at_a_time = threading.Lock()

    def execute(goal_handle):
        with one_at_a_time:
            request = goal_handle.request
            goal_handle.publish_feedback(RunSkill.Feedback(stage=request.name))
            result = dispatch(skills, request.name, request.args_json)
            node.get_logger().info(f"{request.name} {request.args_json} -> {result.ok} '{result.message}'")
            goal_handle.succeed()
            return RunSkill.Result(ok=result.ok, message=result.message)

    ActionServer(node, RunSkill, ACTION, execute, callback_group=ReentrantCallbackGroup())
    node.get_logger().info(f"skill server ready for {game}")
    try:
        spinner.join()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        rclpy.try_shutdown()
