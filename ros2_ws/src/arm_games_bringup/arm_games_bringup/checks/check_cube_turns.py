"""Fetch the cube from the table, then forty face turns through the skill server, all colours and directions. Pass: at least nine in ten."""
import argparse
import math
import random
import time

from arm_games_common.cube_model import COLOUR_OF_FACE, FACE_OF_COLOUR, SOLVED, turn
from arm_games_skills.cube_skills import QUARTERS
from arm_games_skills.skill_client import SkillClient
from arm_games_skills.world_client import WorldClient

from .common import require, run_check

START = ("white", "red")                        # on the left and right whenever the cube has just been set down


def turn_list(n: int) -> list[tuple[str, str]]:
    rng, turns = random.Random(11), []
    while len(turns) < n:
        colour = rng.choice(sorted(FACE_OF_COLOUR))
        if not turns or turns[-1][0] != colour:
            turns.append((colour, rng.choice(sorted(QUARTERS))))
    return turns


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--turns", type=int, default=40)
    wanted = parser.parse_args().turns

    def body(node):
        world, skills = WorldClient(node), SkillClient(node)

        def put_back(state):
            world.send("set_cube", facelets=state)
            skills.run("reset", timeout_s=120.0)
            require(skills.run("know_cube", left=START[0], right=START[1]).ok, "know_cube failed")

        turns, good, expected, began = turn_list(wanted), 0, SOLVED, time.monotonic()
        if wanted >= 40:
            require({c for c, _ in turns} == set(COLOUR_OF_FACE.values()) and {d for _, d in turns} == set(QUARTERS),
                    "the list does not cover everything")
        # From the table into the cradle, as at the start of a real run.
        world.send("set_cube", facelets=expected, on_table=True)
        skills.run("reset", timeout_s=120.0)
        fetched = skills.run("fetch_cube", timeout_s=120.0)
        time.sleep(0.5)
        cube = world.objects()[0]
        off = 1000 * math.dist(cube["xyz"], (0, 0, 0))
        print(f"  fetched from the table: {fetched.message}, {off:.1f} mm off the middle of the cradle", flush=True)
        require(fetched.ok and off < 3, "the cube is not in the cradle")
        require(skills.run("know_cube", left=START[0], right=START[1]).ok, "know_cube failed")
        for n, (colour, direction) in enumerate(turns, 1):
            started = time.monotonic()
            expected = turn(expected, FACE_OF_COLOUR[colour], QUARTERS[direction])
            result = skills.run("turn_face", timeout_s=300.0, colour=colour, direction=direction)
            time.sleep(0.3)
            ok = result.ok and world.objects()[0]["facelets"] == expected
            good += ok
            print(f"  {n:2} {'ok  ' if ok else 'FAIL'} {colour} {direction}: {result.message} "
                  f"({time.monotonic() - started:.0f} s)", flush=True)
            if not ok:
                put_back(expected)
        mean = (time.monotonic() - began) / wanted
        require(good >= 0.9 * wanted, f"{good}/{wanted} turns right, {mean:.0f} s each")
        return f"{good}/{wanted}, {mean:.0f} s per turn"

    run_check("cube turns", body)
