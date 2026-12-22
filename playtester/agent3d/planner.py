"""What to test next: the scheduler builds a short menu of concrete tests, the vision model picks from it.

Up to v7.2 the model answered with a free-form tool call and code quietly replaced most answers. On the first
third-party game it answered "explore" in 173 of 173 decisions, so code had chosen every test. Now the code only
decides what is worth offering (nothing already done, no probe or area hogging the run), and the choice is the
model's. Every decision records who chose, so a run shows how much the model really decided.
"""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass

from .probes import PROBES3D, spots_for

MENU_SIZE = 6
PROBE_SHARE = 0.25      # no probe may use more than this share of the run's steps
EXPLORE_STEPS = 40      # exploring while some probes have not run yet
LONG_WALK = 0.12        # share of the run for one walk after that: far enough to reach the edge of a map


@dataclass(frozen=True)
class Option:
    kind: str                  # probe | explore
    test: str | None = None
    at: str | None = None      # None = the game's normal start
    steps: int = EXPLORE_STEPS # explore only

    @property
    def tool(self) -> dict:
        if self.kind == "explore":
            return {"name": "explore", "at": self.at, "steps": self.steps}
        return {"name": "probe", "test": self.test, "at": self.at}


def cost(probe: str) -> int:
    return len(PROBES3D[probe]["actions"]) + 1      # one step for the reset


def build_menu(teleports: list[str], survey: dict[str, list[str]], areas: dict[str, str], done: list[Option],
               max_steps: int, rng: random.Random, explore_ok: bool = True) -> list[Option]:
    """The tests worth offering now, best first. `areas` maps a place to its zone (the place itself if unknown)."""
    probes = Counter(o.test for o in done if o.kind == "probe")
    area = lambda t: areas.get(t, t)
    used_areas = Counter(area(o.at) for o in done if o.at)
    used_places = Counter(o.at for o in done if o.at)
    ran = {(o.test, o.at) for o in done if o.kind == "probe"}
    surveyed = any(survey.values())

    untried = []
    for p, v in PROBES3D.items():
        if probes[p]:
            continue
        spots = [] if v.get("everywhere") else spots_for(p, teleports, survey)
        if not spots and v["near"] and surveyed:
            continue        # the survey saw nowhere this fits: a door test on an open beach tests nothing
        untried.append(Option("probe", p, spots[0] if spots else None))
    if untried:
        # breadth first: every probe that fits somewhere runs once before any runs again
        tests = untried
    else:
        pairs = [(i, Option("probe", p, t)) for p, v in PROBES3D.items() if not v.get("everywhere")
                 for i, t in enumerate(spots_for(p, teleports, survey))
                 if (p, t) not in ran and (probes[p] + 1) * cost(p) <= PROBE_SHARE * max_steps]
        pairs.sort(key=lambda io: (used_places[io[1].at], used_areas[area(io[1].at)], probes[io[1].test], io[0]))
        tests, per_probe, places = [], Counter(), set()
        for _, o in pairs:      # variety: at most two of one probe and one test per place on a menu
            if per_probe[o.test] < 2 and o.at not in places:
                tests.append(o)
                per_probe[o.test] += 1
                places.add(o.at)
    menu = tests[:MENU_SIZE]
    if explore_ok or not menu:
        starts = [None] + list(teleports)
        explored = Counter(o.at for o in done if o.kind == "explore")
        rng.shuffle(starts)
        starts.sort(key=lambda t: (explored[t], used_areas[area(t)] if t else 0))
        menu = menu[:MENU_SIZE - 1] + [
            Option("explore", at=starts[0], steps=EXPLORE_STEPS if untried else max(EXPLORE_STEPS, int(LONG_WALK * max_steps)))]
    return menu


def describe(o: Option, areas: dict[str, str], sees: dict[str, str]) -> str:
    where = f'"{o.at}"' if o.at else "the normal start"
    if o.at and areas.get(o.at) and areas[o.at] != o.at:
        where += f" (area {areas[o.at]})"
    if sees.get(o.at or ""):
        where += f", where you saw: {sees[o.at]}"
    if o.kind == "explore":
        return f"explore: walk to ground nobody has visited yet, starting at {where}"
    return f"{o.test}: {PROBES3D[o.test]['why']}. At {where}"


def read_choice(answer: dict, n: int) -> int | None:
    """The menu number in the model's answer, or None if it did not name one."""
    choice = answer.get("choice") if isinstance(answer, dict) else None
    if isinstance(choice, str) and choice.strip().isdigit():
        choice = int(choice)
    if isinstance(choice, bool) or not isinstance(choice, int) or not 1 <= choice <= n:
        return None
    return choice - 1
