"""Run a robot skill and wait for its answer."""
import json

from arm_games_msgs.action import RunSkill
from rclpy.action import ActionClient
from rclpy.callback_groups import ReentrantCallbackGroup

from .motion import CALL_TIMEOUT_S, _wait
from .pick_place import SkillResult

NO_ANSWER = "the robot did not answer"


class SkillClient:
    def __init__(self, node):
        self._client = ActionClient(node, RunSkill, "/run_skill", callback_group=ReentrantCallbackGroup())

    def run(self, name: str, timeout_s: float = 120.0, **args) -> SkillResult:
        if not self._client.wait_for_server(timeout_sec=CALL_TIMEOUT_S):
            return SkillResult(False, NO_ANSWER)
        goal = RunSkill.Goal(name=name, args_json=json.dumps(args))
        handle = _wait(self._client.send_goal_async(goal), CALL_TIMEOUT_S)
        if handle is None or not handle.accepted:
            return SkillResult(False, NO_ANSWER)
        answer = _wait(handle.get_result_async(), timeout_s)
        if answer is None:
            return SkillResult(False, NO_ANSWER)
        return SkillResult(answer.result.ok, answer.result.message)
