"""A scrambled and a solved cube as Claude would report them."""
from arm_games_agent.cube_solver import COLOURS

READING = [
    {"centre": "white", "top": "red", "rows": [["yellow", "white", "red"], ["red", "white", "red"], ["red", "blue", "orange"]]},
    {"centre": "red", "top": "white", "rows": [["blue", "blue", "green"], ["yellow", "red", "white"], ["orange", "orange", "white"]]},
    {"centre": "green", "top": "red", "rows": [["yellow", "green", "blue"], ["yellow", "green", "blue"], ["white", "white", "white"]]},
    {"centre": "yellow", "top": "blue", "rows": [["blue", "red", "green"], ["yellow", "yellow", "red"], ["yellow", "yellow", "red"]]},
    {"centre": "orange", "top": "green", "rows": [["green", "green", "green"], ["orange", "orange", "green"], ["white", "orange", "yellow"]]},
    {"centre": "blue", "top": "yellow", "rows": [["red", "white", "orange"], ["green", "blue", "orange"], ["blue", "blue", "orange"]]},
]
STATE = "RRDBUULRRBBFDRULLUUDDUFFUBBRDDRDDFRBULFLLFDFFLBBLBFLUR"

def solved_reading():
    tops = {"white": "blue", "red": "white", "green": "white", "yellow": "green", "orange": "white", "blue": "white"}
    return [{"centre": c, "top": tops[c], "rows": [[c] * 3 for _ in range(3)]} for c in COLOURS]
