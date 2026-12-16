import ast, pathlib, arm_games_agent
FORBIDDEN = {"arm_games_agent.ground_truth", "arm_games_skills.world_client", "ground_truth", "world_client"}
CLAUDE_FACING = ["claude_loop.py", "chess_tools.py", "chess_prompt.py", "cube_tools.py", "cube_prompt.py", "cube_solver.py"]

def imported_names(path):
    names = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
            names |= {a.name for a in node.names}
    return names

def test_claude_facing_modules_cannot_reach_ground_truth():
    root = pathlib.Path(arm_games_agent.__file__).parent
    for name in CLAUDE_FACING:
        path = root / name
        if path.exists():
            assert not (imported_names(path) & FORBIDDEN), name

def test_chess_skills_use_fixed_calibration_only():
    import arm_games_skills
    root = pathlib.Path(arm_games_skills.__file__).parent
    for name in ["chess_skills.py", "pick_place.py", "cube_skills.py", "cube_primitives.py", "cube_orientation.py"]:
        assert not (imported_names(root / name) & FORBIDDEN), name
