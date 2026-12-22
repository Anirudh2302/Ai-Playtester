"""Edit the demo video from a recording made by scripts/record_demo.py.

    python scripts/make_demo_video.py --rec demo/recording --out demo/ai_playtester_demo.mp4

1920x1080, 30 fps, H.264 (+ a generated soundtrack). Every number on screen comes from the recording or from
docs/evaluation; every line in the agent panel is something the model actually answered during the recorded run.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import subprocess
import sys
import textwrap
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from playtester.eval.ground_truth3d import seeded_3d  # noqa: E402

W, H, FPS = 1920, 1080, 30


def _ffmpeg() -> str:
    import shutil
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    import imageio_ffmpeg   # pip install imageio-ffmpeg: a bundled ffmpeg binary (Windows, no admin rights needed)
    return imageio_ffmpeg.get_ffmpeg_exe()


FFMPEG = _ffmpeg()
BG = (10, 12, 18)
PANEL = (20, 24, 34)
LINE = (44, 50, 66)
TEXT = (232, 236, 244)
DIM = (130, 138, 156)
PINK = (255, 46, 150)
CYAN = (45, 226, 230)
LIME = (160, 240, 90)
AMBER = (255, 190, 60)
GAME = (40, 110, 1280, 720)   # x, y, w, h of the footage in the live-run layout

SHORT = {1: "Floor hole", 2: "Invisible wall", 3: "No colliders", 4: "Corner trap", 5: "Physics launch",
         6: "Pause lock", 7: "Machine crash", 8: "FPS drop", 9: "Missing texture", 10: "Door w/o key",
         11: "Bad respawn", 12: "Coin not counted"}

def _find_inter() -> Path | None:
    """Inter (OFL) from PLAYTESTER_FONTS, demo/fonts or the system; None means fall back to Segoe UI on Windows."""
    import os
    for d in (os.environ.get("PLAYTESTER_FONTS"), ROOT / "demo" / "fonts", "/usr/share/fonts/opentype/inter"):
        if d and Path(d).exists():
            hit = next(Path(d).rglob("Inter-Regular.otf"), None) or next(Path(d).rglob("Inter-Regular.ttf"), None)
            if hit:
                return hit.parent
    return None


INTER = _find_inter()
WIN_FONTS = Path("C:/Windows/Fonts")
SEGOE = {"Regular": "segoeui.ttf", "Medium": "seguisb.ttf", "SemiBold": "seguisb.ttf", "Bold": "segoeuib.ttf",
         "Black": "seguibl.ttf"}


@lru_cache(maxsize=None)
def font(size: int, weight: str = "Regular", mono: bool = False) -> ImageFont.FreeTypeFont:
    if mono:
        for p in ("/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", str(WIN_FONTS / "consola.ttf")):
            if Path(p).exists():
                return ImageFont.truetype(p, size)
    if INTER is not None:
        ext = ".otf" if (INTER / "Inter-Regular.otf").exists() else ".ttf"
        display = INTER / f"InterDisplay-{weight}{ext}"
        return ImageFont.truetype(str(display if size >= 40 and display.exists() else INTER / f"Inter-{weight}{ext}"), size)
    return ImageFont.truetype(str(WIN_FONTS / SEGOE.get(weight, "segoeui.ttf")), size)


def display_title(t: str, limit: int = 70) -> str:
    """A finding title fit for the screen: no source location, cut at a word boundary."""
    t = str(t).split(" (at ")[0].rstrip(" (")
    if t.startswith("Game error: "):
        t = "Game crashed: " + t[len("Game error: "):].split(":")[0]
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + "..."
    return t


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def text(d: ImageDraw.ImageDraw, xy, s, size=28, weight="Regular", fill=TEXT, anchor="la", mono=False):
    d.text(xy, s, font=font(size, weight, mono), fill=fill, anchor=anchor)


def wrap(s: str, size: int, width_px: int, weight="Regular", mono=False) -> list[str]:
    f = font(size, weight, mono)
    words, lines, cur = str(s).split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if f.getlength(trial) <= width_px:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fade(img: Image.Image, a: float) -> Image.Image:
    if a >= 1:
        return img
    return Image.blend(Image.new("RGB", img.size, BG), img, max(0.0, a))


def glitch(img: Image.Image, amount: float, seed: int) -> Image.Image:
    """RGB split plus displaced horizontal slices (the look of the project's name)."""
    if amount <= 0:
        return img
    rng = random.Random(seed)
    a = np.asarray(img).copy()
    shift = int(18 * amount)
    out = a.copy()
    out[..., 0] = np.roll(a[..., 0], shift, axis=1)
    out[..., 2] = np.roll(a[..., 2], -shift, axis=1)
    for _ in range(int(10 * amount)):
        y = rng.randrange(0, a.shape[0] - 40)
        h = rng.randrange(6, 40)
        out[y:y + h] = np.roll(out[y:y + h], rng.randrange(-120, 120), axis=1)
    return Image.fromarray(out)


# ----------------------------------------------------------------------------------------------- recording data
class Recording:
    def __init__(self, rec: Path, name: str = "llm"):
        self.dir = rec / name
        self.frames = self.dir / "frames"
        self.timeline = [json.loads(l) for l in (self.dir / "timeline.jsonl").read_text().splitlines() if l.strip()]
        self.count = len(list(self.frames.glob("*.jpg")))
        start = next((e for e in self.timeline if e.get("call") == "start"), {})
        self.level = start.get("level", 3)
        self.steps = start.get("steps", 600)
        self.seeded = seeded_3d(self.level)
        bugs_json = self.dir / "run" / "bugs.json"
        self.bugs = json.loads(bugs_json.read_text()) if bugs_json.exists() else []
        self.findings = [e for e in self.timeline if e.get("call") == "finding"]
        for f in self.findings:
            filed = next((b for b in self.bugs if b.get("title") == f["title"]), None)
            b = {"kind": f["kind"], "title": f["title"], "zone": f["zone"], "evidence": (filed or {}).get("evidence", {})}
            f["bug_ids"] = [i for i, (_, check) in self.seeded.items() if check(b)]
            f["show"] = display_title(f["title"])
        cut = next((e["rec_frame"] for e in self.timeline if e.get("call") == "verify_start"), None)
        self.last = min(self.count - 1, cut) if cut is not None else self.count - 1
        self.confirmed = [e for e in self.timeline if e.get("call") == "verified" and e.get("ok")]

    @lru_cache(maxsize=64)
    def frame(self, i: int, size=(1280, 720)) -> Image.Image:
        p = self.frames / f"{max(0, i):06d}.jpg"
        if p.exists():
            img = Image.open(p).convert("RGB")
            return img if img.size == size else img.resize(size, Image.LANCZOS)
        img = Image.new("RGB", size, (40, 46, 60))   # placeholder while developing without footage
        d = ImageDraw.Draw(img)
        text(d, (size[0] // 2, size[1] // 2), f"frame {i}", 40, fill=DIM, anchor="mm")
        return img


def decisions_until(rec: Recording, frame: int) -> list[dict]:
    """The agent's feed (survey answers, decisions, inspections, findings) up to a recorded frame."""
    return [e for e in rec.timeline if e.get("rec_frame", -1) <= frame and e.get("call") in ("llm", "finding")]


def feed_item(e: dict) -> tuple[str, tuple, str] | None:
    if e.get("call") == "finding":
        return "BUG", PINK, display_title(e["title"], 120)
    a = e.get("answer") if isinstance(e.get("answer"), dict) else {}
    k = e.get("kind")
    if k == "survey":
        fits = ", ".join(a.get("fits") or []) or "nothing to test"
        sees = str(a.get("sees") or "").strip().rstrip(".")
        return f"SURVEY · {e.get('place')}", CYAN, (f"sees {sees}. " if sees else "") + f"-> {fits}"
    if k == "decide":
        tool = a.get("tool") if isinstance(a.get("tool"), dict) else {}
        what = tool.get("name") or a.get("picked") or "plan"
        if what == "probe":
            what = f"probe {tool.get('test')}" + (f" @ {tool['at']}" if tool.get("at") else "")
        why = a.get("why") or a.get("reasoning") or a.get("subgoal") or ""
        return "DECIDE", AMBER, f"{what}. {why}".strip()
    if k == "inspect":
        bugs = [b for b in (a.get("bugs") or []) if isinstance(b, dict) and (b.get("confidence") or 0) >= 0.6]
        if not bugs:
            return None
        tag = "RECHECK (player masked)" if e.get("masked") else "VISION"
        return tag, LIME, "; ".join(str(b.get("what")) for b in bugs)[:160]
    if k == "reflect":
        return "REFLECT", DIM, str(a.get("reflection") or "")[:160]
    return None


# ----------------------------------------------------------------------------------------------- drawing pieces
def draw_chips(d: ImageDraw.ImageDraw, found: set[int], flash: dict[int, float], x0=40, y0=868):
    text(d, (x0, y0), "SEEDED BUGS FOUND", 20, "SemiBold", DIM)
    n = len(found)
    text(d, (x0, y0 + 30), f"{n}", 92, "Bold", PINK if n else TEXT)
    text(d, (x0 + 30 + font(92, "Bold").getlength(str(n)), y0 + 92), "/ 12", 34, "Medium", DIM)
    cw, ch, gap = 190, 64, 12
    for i in range(12):
        bid = i + 1
        cx = x0 + 250 + (i % 6) * (cw + gap)
        cy = y0 + 22 + (i // 6) * (ch + gap)
        on = bid in found
        glow = flash.get(bid, 0)
        fill = (60 + int(150 * glow), 18, 50 + int(60 * glow)) if on else (26, 30, 42)
        d.rounded_rectangle([cx, cy, cx + cw, cy + ch], 12, fill=fill, outline=PINK if on else LINE, width=2)
        text(d, (cx + 14, cy + 12), f"#{bid}", 16, "SemiBold", PINK if on else DIM)
        text(d, (cx + 14, cy + 34), SHORT[bid], 19, "Medium", TEXT if on else DIM)


def draw_feed(img: Image.Image, items: list, x0=1352, y0=110, w=528, h=720, newest_age=99.0):
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], 18, fill=PANEL, outline=LINE, width=2)
    text(d, (x0 + 24, y0 + 22), "AGENT", 20, "Bold", CYAN)
    text(d, (x0 + 104, y0 + 23), "Qwen3-VL 4B, running locally", 19, "Regular", DIM)
    d.line([x0 + 20, y0 + 62, x0 + w - 20, y0 + 62], fill=LINE, width=2)
    # newest at the bottom; lay out upward until the panel is full
    y = y0 + h - 22
    for k, (tag, col, body) in enumerate(reversed(items)):
        lines = wrap(body, 21, w - 60)[:4]
        block = 30 + 28 * len(lines) + 16
        if y - block < y0 + 76:
            break
        y -= block
        alpha = 1.0 if k else ease(newest_age / 0.25)
        tc = tuple(int(BG[i] + (col[i] - BG[i]) * alpha) for i in range(3))
        bc = tuple(int(BG[i] + (TEXT[i] - BG[i]) * alpha) for i in range(3))
        d.rounded_rectangle([x0 + 20, y + 4, x0 + 26, y + block - 18], 3, fill=tc)
        text(d, (x0 + 40, y), tag, 17, "Bold", tc)
        for j, ln in enumerate(lines):
            text(d, (x0 + 40, y + 28 + 28 * j), ln, 21, "Regular", bc)


def bug_popup(img: Image.Image, title: str, bug_ids: list[int], age: float):
    """A stamp on the footage for a new finding."""
    if age > 2.2:
        return
    a = ease(age / 0.18) * (1 if age < 1.9 else max(0, 1 - (age - 1.9) / 0.3))
    w = 820
    lines = wrap(title, 30, w - 52, "SemiBold")[:2]
    h = 70 + 38 * len(lines)
    x, y = GAME[0] + 30, GAME[1] + GAME[3] - h - 30   # bottom left: clear of the game's HUD bar at the top
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.rounded_rectangle([x, y, x + w, y + h], 16, fill=(12, 10, 18, int(232 * a)), outline=(*PINK, int(255 * a)), width=3)
    tag = "BUG FOUND" + (f"  ·  seeded bug #{bug_ids[0]}" if bug_ids else "")
    d.text((x + 26, y + 16), tag, font=font(26, "Bold"), fill=(*PINK, int(255 * a)))
    for j, ln in enumerate(lines):
        d.text((x + 26, y + 56 + 38 * j), ln, font=font(30, "SemiBold"), fill=(*TEXT, int(255 * a)))
    img.paste(ov, (0, 0), ov)


# ----------------------------------------------------------------------------------------------- segments
class Video:
    def __init__(self, out: Path):
        self.n = 0
        self.markers: list[tuple[float, str]] = []   # (seconds, sound) for the soundtrack
        self.proc = subprocess.Popen(
            [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
             str(out)], stdin=subprocess.PIPE)

    @property
    def t(self) -> float:
        return self.n / FPS

    def mark(self, sound: str):
        self.markers.append((self.t, sound))

    def put(self, img: Image.Image):
        self.proc.stdin.write(img.convert("RGB").tobytes())
        self.n += 1

    def close(self):
        self.proc.stdin.close()
        self.proc.wait()


def card(lines: list[tuple[str, int, str, tuple]], t: float, dur: float, stagger=0.35) -> Image.Image:
    """Centred lines that rise in one after another: (text, size, weight, colour)."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    total = sum(s * 1.35 for _, s, _, _ in lines)
    y = H / 2 - total / 2
    for k, (s, size, weight, col) in enumerate(lines):
        a = ease((t - k * stagger) / 0.5) * min(1, max(0, (dur - t) / 0.35))
        c = tuple(int(BG[i] + (col[i] - BG[i]) * a) for i in range(3))
        text(d, (W / 2, y + size * 0.6 + 24 * (1 - a)), s, size, weight, c, anchor="mm")
        y += size * 1.35
    return img


def seg_card(v: Video, lines, dur: float, stagger=0.35, sound="whoosh"):
    v.mark(sound)
    for i in range(int(dur * FPS)):
        v.put(card(lines, i / FPS, dur, stagger))


def seg_cold_open(v: Video, rec: Recording, picks: list[dict]):
    """Fast cuts of real findings, each stamped, before the title."""
    for k, f in enumerate(picks):
        end = f["rec_frame"]
        frames = list(range(max(0, end - 34), min(rec.last, end + 14) + 1))
        v.mark("hit")
        for j, fi in enumerate(frames):
            img = rec.frame(fi, (W, H)).copy()
            g = 1.0 - j / 5 if j < 5 else (1.0 if j >= len(frames) - 3 else 0)
            img = glitch(img, max(0, g), fi)
            age = (fi - end) / FPS
            if fi >= end:
                if fi == end:
                    v.mark("bug")
                ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
                d = ImageDraw.Draw(ov)
                a = ease(age / 0.12)
                d.rectangle([0, H - 210, W, H - 70], fill=(10, 8, 16, int(210 * a)))
                d.text((80, H - 196), "BUG FOUND", font=font(34, "Bold"), fill=(*PINK, int(255 * a)))
                d.text((80, H - 150), f["show"], font=font(52, "Bold"), fill=(*TEXT, int(255 * a)))
                img.paste(ov, (0, 0), ov)
            v.put(img)
    for i in range(8):   # glitch out to black
        v.put(glitch(Image.new("RGB", (W, H), BG), 1 - i / 8, i))


def seg_title(v: Video, dur=5.0):
    v.mark("boom")
    for i in range(int(dur * FPS)):
        t = i / FPS
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        a = ease(t / 0.6) * min(1, (dur - t) / 0.4)
        c = lambda col: tuple(int(BG[k] + (col[k] - BG[k]) * a) for k in range(3))
        text(d, (W / 2, H / 2 - 70), "AI PLAYTESTER", 150, "Black", c(TEXT), anchor="mm")
        text(d, (W / 2, H / 2 + 50), "An AI QA agent that plays your 3D game and files the bugs.", 42, "Medium",
             c(CYAN), anchor="mm")
        text(d, (W / 2, H / 2 + 120), "Runs on your own GPU.  No cloud.  No API key.", 32, "Regular", c(DIM),
             anchor="mm")
        if t < 0.5:
            img = glitch(img, 1 - t / 0.5, i)
        v.put(img)


def seg_how(v: Video, dur=13.0):
    """The system as five boxes that build up left to right."""
    boxes = [
        ("YOUR GAME", "Unity build + SDK\none interface to add", (90, 380)),
        ("PROTOCOL", "JSON over TCP\nlockstep time", (440, 380)),
        ("AGENT", "LangGraph loop\nsurvey, decide, act", (790, 380)),
        ("ORACLES", "physics, clipping,\nsoftlocks, crashes, FPS", (1140, 380)),
        ("BUG REPORTS", "replayed to confirm\nwith a video clip", (1490, 380)),
        ("VISION MODEL", "Qwen3-VL 4B, Ollama\non the same laptop", (790, 680)),
    ]
    arrows = [(0, 1), (1, 2), (2, 3), (3, 4), (2, 5)]
    v.mark("whoosh")
    for i in range(int(dur * FPS)):
        t = i / FPS
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        text(d, (90, 130), "How it works", 64, "Bold", TEXT)
        text(d, (90, 215), "The agent plays through the same window a human would, and every claim is checked.", 30,
             "Regular", DIM)
        out = min(1, (dur - t) / 0.4)
        for k, (title, body, (x, y)) in enumerate(boxes):
            a = ease((t - 0.5 - k * 0.9) / 0.5) * out
            if a <= 0:
                continue
            col = PINK if k in (2, 5) else CYAN
            oc = tuple(int(BG[j] + (col[j] - BG[j]) * a) for j in range(3))
            tc = tuple(int(BG[j] + (TEXT[j] - BG[j]) * a) for j in range(3))
            dc = tuple(int(BG[j] + (DIM[j] - BG[j]) * a) for j in range(3))
            w, h = 300, 190
            d.rounded_rectangle([x, y + 20 * (1 - a), x + w, y + h + 20 * (1 - a)], 18, fill=PANEL, outline=oc, width=3)
            text(d, (x + 24, y + 26 + 20 * (1 - a)), title, 26, "Bold", oc)
            for j, ln in enumerate(body.split("\n")):
                text(d, (x + 24, y + 80 + 36 * j + 20 * (1 - a)), ln, 23, "Regular", tc if j == 0 else dc)
        for k, (p, q) in enumerate(arrows):
            a = ease((t - 0.9 - q * 0.9) / 0.4) * out
            if a <= 0:
                continue
            (x1, y1), (x2, y2) = boxes[p][2], boxes[q][2]
            if y1 == y2:
                s, e = (x1 + 300, y1 + 95), (x1 + 300 + (x2 - x1 - 300) * a, y2 + 95)
            else:
                s, e = (x1 + 150, y1 + 190), (x1 + 150, y1 + 190 + (y2 - y1 - 190) * a)
            d.line([s, e], fill=LINE if a < 1 else DIM, width=4)
        v.put(img)


def plan_live(rec: Recording, fast: int) -> list[tuple[int, str]]:
    """Which recorded frame each video frame shows: survey arrivals held briefly, then play at `fast`x, slowing to
    1x around every finding."""
    plan: list[tuple[int, str]] = []
    surveys = [e for e in rec.timeline if e.get("call") == "llm" and e.get("kind") == "survey"]
    for e in surveys:
        plan += [(e["rec_frame"], "survey")] * 22
    start = max([e["rec_frame"] for e in surveys], default=0) + 1
    slow = set()
    for f in rec.findings:
        slow.update(range(f["rec_frame"] - 40, f["rec_frame"] + 26))
    fi, acc = start, 0.0
    while fi <= rec.last:
        plan.append((fi, "play"))
        fi += 1 if fi in slow else fast
    return plan


def seg_live(v: Video, rec: Recording, fast: int):
    plan = plan_live(rec, fast)
    found: set[int] = set()
    popups: list[tuple[int, dict]] = []
    flash: dict[int, float] = {}
    feed_cache: dict[int, list] = {}
    last_feed_len = 0
    newest_at = 0
    v.mark("whoosh")
    shown = set()
    for vi, (fi, mode) in enumerate(plan):
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        # header
        text(d, (40, 34), "LIVE RUN", 22, "Bold", PINK)
        text(d, (160, 34), "Map 3, Campus: built after the agent was frozen. It has never seen it.", 22, "Medium", TEXT)
        step_now = sum(1 for e in rec.timeline if e.get("call") == "step" and e.get("rec_frame", -1) <= fi)
        speed = "survey" if mode == "survey" else ("1x" if any(abs(fi - f["rec_frame"]) < 40 for f in rec.findings)
                                                   else f"{fast}x")
        text(d, (1880, 34), f"step {min(step_now, rec.steps)} / {rec.steps}   ·   {speed}", 22, "Medium", DIM, anchor="ra")
        # footage
        img.paste(rec.frame(fi), (GAME[0], GAME[1]))
        d.rounded_rectangle([GAME[0] - 2, GAME[1] - 2, GAME[0] + GAME[2] + 2, GAME[1] + GAME[3] + 2], 6,
                            outline=LINE, width=2)
        if mode == "survey":
            cap = "SURVEY: the agent visits every point of interest once and asks the model what to test there"
            cw = font(24, "SemiBold").getlength(cap)
            cy = GAME[1] + GAME[3] - 74
            d.rounded_rectangle([GAME[0] + 20, cy, GAME[0] + 52 + cw, cy + 50], 10, fill=(10, 12, 18))
            text(d, (GAME[0] + 36, cy + 12), cap, 24, "SemiBold", CYAN)
        # findings that happen at or before this frame
        for f in rec.findings:
            key = id(f)
            if f["rec_frame"] <= fi and key not in shown:
                shown.add(key)
                popups.append((vi, f))
                v.mark("bug")
                f["new_ids"] = [b for b in f["bug_ids"] if b not in found]
                for b in f["bug_ids"]:
                    if b not in found:
                        found.add(b)
                        flash[b] = 1.0
        for b in list(flash):
            flash[b] = max(0.0, flash[b] - 1 / (FPS * 1.2))
        for start_vi, f in popups[-1:]:
            bug_popup(img, f["show"], f.get("new_ids", []), (vi - start_vi) / FPS)
        # agent feed
        items = feed_cache.get(fi)
        if items is None:
            items = [x for x in (feed_item(e) for e in decisions_until(rec, fi)) if x]
            feed_cache.clear()
            feed_cache[fi] = items
        if len(items) != last_feed_len:
            last_feed_len, newest_at = len(items), vi
        draw_feed(img, items[-8:], newest_age=(vi - newest_at) / FPS)
        draw_chips(ImageDraw.Draw(img), found, flash)
        if vi < 6:
            img = glitch(img, 1 - vi / 6, vi)
        v.put(img)
        last_img = img
    if plan:   # hold the last frame with this run's score in context
        avg = mean_recall(ROOT / "docs/evaluation/benchmark3d_unity_map3.csv", "llm")
        replayed = ", every report replay-confirmed" if rec.bugs and len(rec.confirmed) >= len(rec.bugs) else ""
        msg_lines = [f"This run: {len(found)} of 12 seeded bugs{replayed}", f"Average over 3 runs: {round(100 * avg)}%"]
        for k in range(int(3.0 * FPS)):
            img = last_img.copy()
            ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            a = ease(k / 8)
            d.rectangle([GAME[0], GAME[1] + GAME[3] // 2 - 60, GAME[0] + GAME[2], GAME[1] + GAME[3] // 2 + 60],
                        fill=(10, 12, 18, int(225 * a)))
            for j, ln in enumerate(msg_lines):
                d.text((GAME[0] + GAME[2] // 2, GAME[1] + GAME[3] // 2 - 22 + 46 * j), ln,
                       font=font(34 if j == 0 else 30, "SemiBold" if j == 0 else "Regular"),
                       fill=(*(TEXT if j == 0 else CYAN), int(255 * a)), anchor="mm")
            img.paste(ov, (0, 0), ov)
            v.put(img)
    return found


MASK_WORDS = ("grey", "gray", "placeholder", "mask")


def seg_trust(v: Video, rec: Recording, dur=11.0):
    """The counterfactual check. Shows a real claim from the run only when it is a clean example (kept with a recheck
    that names the same thing, or dropped because it was about the player); otherwise explains the rule on a frame."""
    inspects = [e for e in rec.timeline if e.get("call") == "llm" and e.get("kind") == "inspect"]

    def claims(e):
        return [b for b in ((e.get("answer") or {}).get("bugs") or []) if isinstance(b, dict)
                and isinstance(b.get("confidence"), (int, float)) and b["confidence"] >= 0.6]

    example = None
    for k, e in enumerate(inspects[:-1]):
        nxt = inspects[k + 1]
        if e.get("masked") or not nxt.get("masked") or not claims(e):
            continue
        said = str(claims(e)[0].get("what", ""))
        again = [b for b in claims(nxt) if not any(w in str(b.get("what", "")).lower() for w in MASK_WORDS)]
        if again:
            example = (e, said, f"\u201c{again[0].get('what')}\u201d", True)
            break
        if not claims(nxt) and any(w in said.lower() for w in ("blue", "capsule", "floating", "figure", "player")):
            example = example or (e, said, "nothing: the claim was about the player", False)
    if example:
        e, said, msg2, kept = example
        frame_idx, msg1 = e["rec_frame"], f"\u201c{said}\u201d"
        verdict = ("Claim survives: filed as a bug.", LIME) if kept else ("Claim gone: dropped.", AMBER)
    else:
        frame_idx = next((x["rec_frame"] for x in rec.timeline if x.get("call") == "reset" and x.get("checkpoint")), 0)
        msg1 = "It reports what looks wrong in the view."
        msg2 = "Asked again with the player hidden, a claim about the player disappears."
        verdict = ("Filed only if the claim survives.", LIME)
    frame = rec.frame(frame_idx, (820, 461))
    masked = frame.copy()
    md = ImageDraw.Draw(masked)
    md.rectangle([int(820 * .38), int(461 * .30), int(820 * .62), int(461 * .95)], fill=(128, 128, 128))
    v.mark("whoosh")
    for i in range(int(dur * FPS)):
        t = i / FPS
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        out = min(1, (dur - t) / 0.4)
        a1, a2, a3 = (ease((t - s_) / 0.5) * out for s_ in (0.3, 3.0, 6.0))
        text(d, (90, 110), "Small models hallucinate. So it checks its own eyes.", 56, "Bold", TEXT)
        text(d, (90, 190), "Before a visual bug is filed, the player is greyed out and the model looks again.", 30,
             "Regular", DIM)
        sc = lambda col, a: tuple(int(BG[k] + (col[k] - BG[k]) * a) for k in range(3))
        if a1 > 0:
            img.paste(fade(frame, a1), (90, 300))
            text(d, (90, 790), "1. The model looks:", 26, "SemiBold", sc(CYAN, a1))
            for j, ln in enumerate(wrap(msg1, 30, 800)[:2]):
                text(d, (90, 830 + 40 * j), ln, 30, "Medium", sc(TEXT, a1))
        if a2 > 0:
            img.paste(fade(masked, a2), (1010, 300))
            text(d, (1010, 790), "2. Same view, player masked:", 26, "SemiBold", sc(CYAN, a2))
            for j, ln in enumerate(wrap(msg2, 30, 800)[:2]):
                text(d, (1010, 830 + 40 * j), ln, 30, "Medium", sc(TEXT, a2))
        if a3 > 0:
            text(d, (W / 2, 975), verdict[0], 40, "Bold", sc(verdict[1], a3), anchor="mm")
        v.put(img)
        if i == int(6.0 * FPS):
            v.mark("bug")


def mean_recall(path: Path, setup: str) -> float:
    rows = [r for r in csv.DictReader(path.open()) if r["setup"] == setup and r["recall"]]
    return sum(float(r["recall"]) for r in rows) / len(rows)


def seg_results(v: Video, dur=12.0):
    ev = ROOT / "docs" / "evaluation"
    m3 = ev / "benchmark3d_unity_map3.csv"
    bars = [("Random inputs", mean_recall(m3, "random"), DIM), ("Frontier explorer", mean_recall(m3, "explorer"), DIM),
            ("AI Playtester", mean_recall(m3, "llm"), PINK)]
    v.mark("whoosh")
    for i in range(int(dur * FPS)):
        t = i / FPS
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        out = min(1, (dur - t) / 0.4)
        text(d, (90, 110), "On a map it had never seen", 64, "Bold", tuple(int(c * out) for c in TEXT))
        text(d, (90, 195), "12 seeded bugs, 3 runs x 600 steps each, share of seeded bugs found", 30, "Regular",
             tuple(int(c * out) for c in DIM))
        for k, (name, val, col) in enumerate(bars):
            a = ease((t - 0.6 - k * 0.5) / 1.2) * out
            y = 330 + k * 150
            text(d, (90, y + 30), name, 34, "SemiBold", tuple(int(c * out) for c in TEXT))
            x0, maxw = 520, 1150
            d.rounded_rectangle([x0, y, x0 + maxw, y + 90], 12, fill=(22, 26, 36))
            if a > 0:
                d.rounded_rectangle([x0, y, x0 + max(24, maxw * val * a), y + 90], 12, fill=col)
                text(d, (x0 + max(24, maxw * val * a) + 24, y + 45), f"{round(100 * val * a)}%", 48, "Bold",
                     tuple(int(c * out) for c in TEXT), anchor="lm")
        a = ease((t - 4.0) / 0.6) * out
        if a > 0:
            text(d, (90, 820), "0 false bug reports", 54, "Bold", tuple(int(BG[k] + (LIME[k] - BG[k]) * a) for k in range(3)))
            text(d, (90, 890), "in 9 runs on bug-free builds of all three maps. Every rule finding is replayed to confirm it.",
                 30, "Regular", tuple(int(BG[k] + (DIM[k] - BG[k]) * a) for k in range(3)))
        v.put(img)
        if i in (int(0.6 * FPS), int(1.1 * FPS), int(1.6 * FPS), int(4.0 * FPS)):
            v.mark("tick")


def seg_honest(v: Video, dur=11.0):
    pts = [("Map 1", "tuned on", 1.0, DIM), ("Map 2", "first unseen map", 0.278, AMBER),
           ("Map 3", "new unseen map, after the fix", mean_recall(ROOT / "docs/evaluation/benchmark3d_unity_map3.csv", "llm"), PINK)]
    v.mark("whoosh")
    for i in range(int(dur * FPS)):
        t = i / FPS
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        out = min(1, (dur - t) / 0.4)
        text(d, (90, 110), "Evaluated honestly", 64, "Bold", tuple(int(c * out) for c in TEXT))
        text(d, (90, 195), "Tuning on one map proves little, so the agent was frozen and tested on maps built afterwards.",
             30, "Regular", tuple(int(c * out) for c in DIM))
        for k, (name, sub, val, col) in enumerate(pts):
            a = ease((t - 0.8 - k * 1.6) / 0.6) * out
            if a <= 0:
                continue
            x = 240 + k * 560
            c = tuple(int(BG[j] + (col[j] - BG[j]) * a) for j in range(3))
            tc = tuple(int(BG[j] + (TEXT[j] - BG[j]) * a) for j in range(3))
            dc = tuple(int(BG[j] + (DIM[j] - BG[j]) * a) for j in range(3))
            text(d, (x, 420), f"{round(100 * val)}%", 140, "Black", c, anchor="mm")
            text(d, (x, 540), name, 40, "Bold", tc, anchor="mm")
            text(d, (x, 590), sub, 28, "Regular", dc, anchor="mm")
        notes = [(4.6, "Map 2 exposed a real weakness: it chose where to test by matching place names."),
                 (6.4, "The fix: survey every place with the vision model first. No map-specific words.")]
        for k, (s, msg) in enumerate(notes):
            a = ease((t - s) / 0.5) * out
            if a > 0:
                text(d, (W / 2, 760 + 60 * k), msg, 32, "Medium", tuple(int(BG[j] + (TEXT[j] - BG[j]) * a) for j in range(3)),
                     anchor="mm")
        v.put(img)
        if i in (int(0.8 * FPS), int(2.4 * FPS), int(4.0 * FPS)):
            v.mark("tick")


def seg_report(v: Video, rec: Recording, dur=9.0):
    """One real bug report as it is filed."""
    bug = next((b for b in rec.bugs if b.get("kind") == "logic" and "door" in b.get("title", "").lower()),
               rec.bugs[0] if rec.bugs else None)
    if bug is None:
        return
    f = next((x for x in rec.findings if x["title"] == bug["title"]), None)
    thumbs = [rec.frame(max(0, f["rec_frame"] - 36 + 12 * k), (400, 225)) for k in range(4)] if f else []
    replay = bug.get("replay") or {}
    acts = replay.get("actions") or []
    runs, prev = [], None
    for a_ in acts:
        if runs and runs[-1][0] == a_:
            runs[-1][1] += 1
        else:
            runs.append([a_, 1])
    steps = [f"teleport to {replay.get('checkpoint') or 'spawn'}"] + [f"{a_} x{n}" if n > 1 else a_ for a_, n in runs[-5:]]
    v.mark("whoosh")
    for i in range(int(dur * FPS)):
        t = i / FPS
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        out = min(1, (dur - t) / 0.4)
        a = ease((t - 0.2) / 0.6) * out
        text(d, (90, 110), "Every bug arrives ready to fix", 64, "Bold", tuple(int(c * out) for c in TEXT))
        x, y = 90, 230
        d.rounded_rectangle([x, y + 30 * (1 - a), x + 1740, y + 740 + 30 * (1 - a)], 20, fill=PANEL, outline=LINE, width=2)
        oy = 30 * (1 - a)
        c = lambda col: tuple(int(BG[k] + (col[k] - BG[k]) * a) for k in range(3))
        text(d, (x + 40, y + 36 + oy), f"{bug.get('kind', '').upper()}  ·  zone: {bug.get('zone')}", 24, "Bold", c(PINK))
        text(d, (x + 40, y + 80 + oy), display_title(bug.get("title", "")), 46, "Bold", c(TEXT))
        text(d, (x + 40, y + 170 + oy), "Steps to reproduce", 24, "SemiBold", c(CYAN))
        for j, s in enumerate(steps):
            text(d, (x + 40, y + 210 + 36 * j + oy), f"{j + 1}. {s}", 26, "Regular", c(TEXT), mono=True)
        ok = bool(bug.get("confirmed") or bug.get("reproduced") or any(e.get("title") == bug["title"] for e in rec.confirmed))
        text(d, (x + 900, y + 170 + oy), "Replay", 24, "SemiBold", c(CYAN))
        text(d, (x + 900, y + 210 + oy), "confirmed: the same inputs trigger it again" if ok else "not replayed", 28,
             "Medium", c(LIME if ok else DIM))
        text(d, (x + 40, y + 450 + oy), "Evidence clip (the last seconds before the bug)", 24, "SemiBold", c(CYAN))
        for k, th in enumerate(thumbs):
            img.paste(fade(th, a), (int(x + 40 + k * 420), int(y + 490 + oy)))
        v.put(img)


def seg_end(v: Video, dur=7.0):
    v.mark("boom")
    for i in range(int(dur * FPS)):
        t = i / FPS
        lines = [("AI PLAYTESTER", 110, "Black", TEXT),
                 ("github.com/Anirudh2302/Ai-Playtester", 40, "SemiBold", CYAN),
                 ("Live dashboard and playable 2D demo linked in the README", 30, "Regular", DIM),
                 ("Unity SDK  ·  LangGraph  ·  Qwen3-VL 4B on Ollama  ·  runs on one laptop GPU", 26, "Regular", DIM)]
        img = card(lines, t, dur + 1, 0.25)
        if t > dur - 0.6:
            img = fade(img, (dur - t) / 0.6)
        v.put(img)


# ----------------------------------------------------------------------------------------------- soundtrack
def soundtrack(markers: list[tuple[float, str]], seconds: float, path: Path, sr=44100):
    """A generated pad with a slow pulse, plus a sound per on-screen event. Nothing sampled: no licences needed."""
    n = int(seconds * sr)
    t = np.arange(n) / sr
    chords = [(55.0, 82.41, 130.81), (49.0, 73.42, 116.54), (43.65, 65.41, 103.83), (49.0, 73.42, 123.47)]
    pad = np.zeros(n)
    bar = 4.0
    for k, ch in enumerate(chords * int(seconds / (bar * 4) + 2)):
        s0, s1 = int(k * bar * sr), int((k + 1) * bar * sr)
        if s0 >= n:
            break
        s1 = min(n, s1)
        tt = t[s0:s1]
        env = np.minimum(1, (tt - tt[0]) / 0.8) * np.minimum(1, (tt[-1] - tt + 1e-3) / 0.8)
        for f in ch:
            pad[s0:s1] += env * (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * 2 * f * tt + 0.5))
    pad *= 0.06
    pulse = 0.5 + 0.5 * np.sin(2 * np.pi * t * (100 / 60) / 2) ** 8   # gentle 100 bpm throb
    kick_t = (t * (100 / 60)) % 1.0
    kick = np.sin(2 * np.pi * 50 * kick_t * np.exp(-kick_t * 8)) * np.exp(-kick_t * 14) * 0.22
    mix = pad * (0.7 + 0.3 * pulse) + kick
    for at, kind in markers:
        s = int(at * sr)
        if s >= n:
            continue
        if kind == "bug":
            d = 0.35
            tt = np.arange(int(d * sr)) / sr
            snd = 0.35 * np.sin(2 * np.pi * (880 + 440 * (tt < 0.08)) * tt) * np.exp(-tt * 10)
        elif kind == "hit":
            d = 0.25
            tt = np.arange(int(d * sr)) / sr
            snd = 0.5 * np.random.default_rng(s).normal(0, 1, len(tt)) * np.exp(-tt * 25)
        elif kind == "boom":
            d = 1.6
            tt = np.arange(int(d * sr)) / sr
            snd = 0.6 * np.sin(2 * np.pi * 45 * tt * np.exp(-tt * 1.5)) * np.exp(-tt * 2.2)
        elif kind == "tick":
            d = 0.08
            tt = np.arange(int(d * sr)) / sr
            snd = 0.25 * np.sin(2 * np.pi * 1600 * tt) * np.exp(-tt * 60)
        else:   # whoosh
            d = 0.6
            tt = np.arange(int(d * sr)) / sr
            noise = np.random.default_rng(s).normal(0, 1, len(tt))
            snd = 0.12 * noise * np.sin(np.pi * tt / d) ** 2
        e = min(n, s + len(snd))
        mix[s:e] += snd[:e - s]
    fade_n = int(1.5 * sr)
    mix[:fade_n] *= np.linspace(0, 1, fade_n)
    mix[-fade_n:] *= np.linspace(1, 0, fade_n)
    mix = np.tanh(mix * 1.2) * 0.8
    pcm = (np.stack([mix, mix], 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


# ----------------------------------------------------------------------------------------------- main
def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--rec", default="demo/recording")
    p.add_argument("--out", default="demo/ai_playtester_demo.mp4")
    p.add_argument("--fast", type=int, default=3, help="playback speed of the live run away from findings")
    p.add_argument("--only", default="", help="comma list of segments to render, for previews")
    a = p.parse_args()
    rec = Recording(Path(a.rec))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    silent = out.with_suffix(".silent.mp4")
    v = Video(silent)
    want = set(a.only.split(",")) if a.only else None
    on = lambda s: want is None or s in want

    order = ["physics", "out_of_bounds", "visual", "logic", "crash", "softlock"]
    picks = []
    for kind in order:
        f = next((x for x in rec.findings if x["kind"] == kind and x not in picks and x["rec_frame"] > 40), None)
        if f:
            picks.append(f)
    picks = picks[:4]
    if on("cold"):
        seg_cold_open(v, rec, picks)
    if on("title"):
        seg_title(v)
    if on("problem"):
        seg_card(v, [("Testing a 3D game by hand is slow.", 54, "Bold", TEXT),
                     ("Scripted bots only find what someone scripted.", 54, "Bold", TEXT),
                     ("Cloud AI means sending your unreleased game to someone else.", 54, "Bold", TEXT),
                     ("This one runs on a laptop.", 64, "Black", PINK)], 7.0, 0.9)
    if on("how"):
        seg_how(v)
    if on("live"):
        seg_live(v, rec, a.fast)
    if on("trust"):
        seg_trust(v, rec)
    if on("report"):
        seg_report(v, rec)
    if on("results"):
        seg_results(v)
    if on("honest"):
        seg_honest(v)
    if on("end"):
        seg_end(v)
    v.close()
    wav = out.with_suffix(".wav")
    soundtrack(v.markers, v.t + 0.5, wav)
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(silent), "-i", str(wav), "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)], check=True)
    silent.unlink()
    wav.unlink()
    print(f"Wrote {out}: {v.t:.1f} s")


if __name__ == "__main__":
    main()
