"""What to test next: the scheduler builds a short menu of concrete tests, the vision model picks from it.

Up to v7.2 the model answered with a free-form tool call and code quietly replaced most answers. On the first
third-party game it answered "explore" in 173 of 173 decisions, so code had chosen every test. Now the code only
decides what is worth offering (nothing already done, no probe or area hogging the run), and the choice is the
model's. Every decision records who chose, so a run shows how much the model really decided.
"""
from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass

from .probes import PROBES3D, Walk, spots_for

MENU_SIZE = 6
PROBE_SHARE = 0.3       # no probe may use more than this share of the run's steps
EXPLORE_SHARE = 0.2     # nor may exploring, while there are still tests to run
LONG_WALK = 0.12        # one walk, as a share of the run: far enough to reach the edge of a map
MIN_WALK = 40
QUICK = 30              # steps: a test this short is worth trying at places it may not fit


@dataclass(frozen=True)
class Option:
    kind: str                  # probe | explore
    test: str | None = None
    at: str | None = None      # None = the game's normal start
    steps: int = MIN_WALK      # explore only

    @property
    def tool(self) -> dict:
        if self.kind == "explore":
            return {"name": "explore", "at": self.at, "steps": self.steps}
        return {"name": "probe", "test": self.test, "at": self.at}


def cost(probe: str) -> int:
    """What a test usually costs. A walk ends when something stops it, typically at a third of its limit."""
    return 1 + sum(a.most // 3 if isinstance(a, Walk) else 1 for a in PROBES3D[probe]["actions"])   # 1 for the reset


def build_menu(teleports: list[str], survey: dict[str, list[str]], areas: dict[str, str], done: list[Option],
               max_steps: int, rng: random.Random, explore_ok: bool = True,
               best: dict[str, str] | None = None, spent: dict[str, int] | None = None,
               empty: set[str] | None = None) -> list[Option]:
    """The tests worth offering now, best first. `areas` maps a place to its zone (the place itself if unknown);
    `spent` is how many steps each probe has really used so far, `empty` the places where a walk met nothing."""
    probes = Counter(o.test for o in done if o.kind == "probe")
    area = lambda t: areas.get(t, t)
    used_areas = Counter(area(o.at) for o in done if o.at)
    used_places = Counter(o.at for o in done if o.at)
    ran = {(o.test, o.at) for o in done if o.kind == "probe"}
    walk = max(MIN_WALK, int(LONG_WALK * max_steps))
    walked = sum(o.steps for o in done if o.kind == "explore")
    affordable = lambda p: ((spent or {}).get(p, probes[p] * cost(p)) + cost(p)) <= PROBE_SHARE * max_steps

    # Every test walks up to something and checks it, so a place nobody has been to is worth more than a second test at
    # one that has been checked: up to v9.2 a run of 600 steps left several places of a 15-place map unvisited.
    new = [t for t in teleports if not used_places[t]]
    untried = []
    for p, v in PROBES3D.items():
        if probes[p]:
            continue
        if not v["near"]:                       # needs no particular place
            untried.append(Option("probe", p))
            continue
        spots = spots_for(p, teleports, survey, best)
        fresh = [t for t in spots if t in new] or (rng.sample(new, 1) if new else spots)
        untried.append(Option("probe", p, fresh[0] if fresh else None))
    if untried:
        # Breadth first: every probe runs once before any runs again and before exploring. v8.0 left out probes the
        # survey had placed nowhere, and then missed the planted bugs only those probes can find.
        tests = untried
    else:
        pairs = [(i, Option("probe", p, t)) for p, v in PROBES3D.items() if not v.get("everywhere")
                 for i, t in enumerate(spots_for(p, teleports, survey, best))
                 if (p, t) not in ran and affordable(p)]
        pairs.sort(key=lambda io: (used_places[io[1].at], used_areas[area(io[1].at)], probes[io[1].test], io[0]))
        # The survey's view of a place misses things, so quick tests are also offered where nothing pointed to them:
        # v8.3 offered the corner test only at the one place the model had guessed, and it guessed wrong.
        quick = [Option("probe", p, t) for p, v in PROBES3D.items() if v["near"] and cost(p) <= QUICK
                 for t in teleports if t not in spots_for(p, teleports, survey, best) and (p, t) not in ran
                 and t not in (empty or ())
                 and affordable(p)]
        rng.shuffle(quick)
        quick.sort(key=lambda o: (used_places[o.at], used_areas[area(o.at)], probes[o.test]))
        offers = [o for _, o in pairs] + quick
        offers = [o for o in offers if o.at in new] or offers
        per_place = max(1, math.ceil(MENU_SIZE / len({o.at for o in offers} or {None})))
        tests, per_probe, places = [], Counter(), Counter()
        for o in offers:      # variety: at most two of one probe, and as many different places as there are
            if per_probe[o.test] < 2 and places[o.at] < per_place:
                tests.append(o)
                per_probe[o.test] += 1
                places[o.at] += 1
    menu = tests[:MENU_SIZE]
    if not menu or (explore_ok and not untried and walked + walk <= EXPLORE_SHARE * max_steps):
        starts = [None] + list(teleports)
        explored = Counter(o.at for o in done if o.kind == "explore")
        rng.shuffle(starts)
        starts.sort(key=lambda t: (explored[t], used_areas[area(t)] if t else 0))
        menu = menu[:MENU_SIZE - 1] + [Option("explore", at=starts[0], steps=walk)]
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
