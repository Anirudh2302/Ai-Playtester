"""Seeded-bug ground truth for the 3D test town (Python mock and Unity city share bug ids)."""
from __future__ import annotations

SEEDED_3D = {
    1: ("Hole in the floor collider", lambda b: b["kind"] == "out_of_bounds" and "fell" in b["title"].lower()
                                         and b["zone"] == "alley"),
    2: ("Invisible wall", lambda b: b["kind"] == "collision" and "invisible" in b["title"].lower()),
    3: ("Building without colliders", lambda b: b["kind"] == "clipping" and b["zone"] == "market"),
    4: ("Corner trap", lambda b: b["kind"] in ("stuck", "softlock") and b["zone"] == "corner"),
    5: ("Physics launch from a crate", lambda b: b["kind"] == "physics"
        or (b["kind"] == "out_of_bounds" and "left the playable area" in b["title"].lower())),
    6: ("Pause while sprinting locks input", lambda b: b["kind"] == "softlock" and "paus" in b["title"].lower()),
    7: ("Vending machine crash on second use", lambda b: b["kind"] == "crash" and "vending" in str(b["evidence"]).lower()),
    8: ("Frame rate drop in the market", lambda b: b["kind"] == "performance" and b["zone"] == "market"),
    9: ("Missing texture on the billboard", lambda b: b["kind"] == "visual" and any(
        w in b["title"].lower() for w in ("magenta", "pink", "missing texture", "checker"))),
    10: ("Garage door opens without the key", lambda b: b["kind"] == "logic" and "door" in b["title"].lower()),
    11: ("Respawn point under the map: death loop", lambda b: (b["kind"] == "softlock" and "death" in b["title"].lower())
         or (b["kind"] == "out_of_bounds" and "fell" in b["title"].lower() and b["zone"] == "plaza")),
    12: ("Coin not counted", lambda b: b["kind"] == "logic" and "coin" in b["title"].lower()),
}
