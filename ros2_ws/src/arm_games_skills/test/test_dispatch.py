from arm_games_skills.pick_place import SkillResult
from arm_games_skills.skill_server import SKILL_FAILED, UNKNOWN_SKILL, dispatch


class Skills:
    SKILLS = ("wave", "explode")
    secret_called = False

    def wave(self, hand="left"):
        return SkillResult(True, f"waved {hand}")

    def explode(self):
        raise RuntimeError("boom")

    def secret(self):
        self.secret_called = True


def test_runs_a_listed_skill_with_arguments():
    assert dispatch(Skills(), "wave", '{"hand": "right"}') == SkillResult(True, "waved right")
    assert dispatch(Skills(), "wave", "") == SkillResult(True, "waved left")


def test_only_listed_names_are_skills():
    s = Skills()
    assert dispatch(s, "secret", "{}") == SkillResult(False, UNKNOWN_SKILL)
    assert dispatch(s, "fly", "{}") == SkillResult(False, UNKNOWN_SKILL)
    assert not s.secret_called


def test_trouble_is_a_failed_skill_not_a_crash():
    assert dispatch(Skills(), "explode", "{}") == SkillResult(False, SKILL_FAILED)
    assert dispatch(Skills(), "wave", '{"foot": 1}') == SkillResult(False, SKILL_FAILED)
    assert dispatch(Skills(), "wave", "not json") == SkillResult(False, SKILL_FAILED)
