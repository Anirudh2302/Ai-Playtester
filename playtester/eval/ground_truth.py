"""Seeded-bug ground truth: which reported bug counts as finding which seeded bug."""
from __future__ import annotations

SEEDED = {
    1: ("Wall collider gap", lambda b: b["kind"] == "clipping" and b["zone"] == "sealed_room"),
    2: ("No kill plane", lambda b: b["kind"] == "out_of_bounds"),
    3: ("Corner trap", lambda b: b["kind"] in ("stuck", "softlock") and b["zone"] == "trap"),
    4: ("Pause softlock", lambda b: b["kind"] == "softlock" and "paus" in b["title"].lower()),
    5: ("Key double-pickup crash", lambda b: b["kind"] == "crash" and "key" in str(b["evidence"]).lower()),
    6: ("Coin not counted", lambda b: b["kind"] == "logic" and "coin" in b["title"].lower()),
    7: ("Door opens without key", lambda b: b["kind"] == "logic" and "door" in b["title"].lower()),
    8: ("Particle FPS drop", lambda b: b["kind"] == "performance"),
    9: ("Missing texture", lambda b: b["kind"] == "visual" and any(w in b["title"].lower() for w in ("texture", "checker", "magenta", "pink"))),
    10: ("Platform into ceiling", lambda b: b["kind"] == "clipping" and b["zone"] == "inside_geometry"),
    11: ("Respawn death loop", lambda b: b["kind"] == "softlock" and "death" in b["title"].lower()),
    12: ("Score overlaps timer", lambda b: b["kind"] == "visual" and any(w in b["title"].lower() for w in ("overlap", "score", "timer"))),
}
MOCK_SUPPORTED = [1, 2, 3, 4, 5, 6, 8]  # bugs the Python mock game implements


def score(bugs: list[dict], seeded: list[int]) -> dict:
    """Recall over the seeded bugs and precision over everything reported."""
    found = {i for i in seeded if any(SEEDED[i][1](b) for b in bugs)}
    matched = [b for b in bugs if any(SEEDED[i][1](b) for i in seeded)]
    return {
        "seeded": len(seeded), "found": len(found), "found_ids": sorted(found),
        "recall": round(len(found) / len(seeded), 3) if seeded else None,
        "reported": len(bugs),
        "precision": round(len(matched) / len(bugs), 3) if bugs else None,
    }
