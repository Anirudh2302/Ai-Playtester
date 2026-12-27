"""Public, read-only dashboard for AI Playtester runs.

Reads from Supabase when SUPABASE_URL / SUPABASE_ANON_KEY are set (Streamlit secrets),
otherwise from local run folders (runs/ and sample_runs/), so it works offline too.
Deploy: Streamlit Community Cloud, main file dashboard/app.py.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
st.set_page_config(page_title="AI Playtester", page_icon=":video_game:", layout="wide")


def secret(name: str) -> str | None:
    try:
        return st.secrets.get(name) or os.getenv(name)
    except Exception:
        return os.getenv(name)


@st.cache_data(ttl=60)
def load_runs() -> list[dict]:
    url, key = secret("SUPABASE_URL"), secret("SUPABASE_ANON_KEY")
    if url and key:
        from supabase import create_client

        sb = create_client(url, key)
        runs = sb.table("runs").select("*").order("run_id", desc=True).limit(200).execute().data
        bugs = sb.table("bugs").select("*").execute().data
        out = []
        for r in runs:
            m = r["metrics"]
            m["bugs"] = [b["data"] for b in bugs if b["run_id"] == r["run_id"]]
            m["report_md"] = r.get("report_md", "")
            m["clip_base"] = f"{url}/storage/v1/object/public/clips/{r['run_id']}/"
            out.append(m)
        return out
    out = []
    for base in (ROOT / "runs", ROOT / "sample_runs"):
        for d in sorted(base.glob("**/metrics.json"), reverse=True):
            m = json.loads(d.read_text())
            m["bugs"] = json.loads((d.parent / "bugs.json").read_text())
            m["report_md"] = (d.parent / "report.md").read_text()
            m["decisions"] = [json.loads(x) for x in (d.parent / "decisions.jsonl").read_text().splitlines() if x]
            m["clip_base"] = str(d.parent / "clips") + "/"
            m["setup"] = d.parent.parent.name if "benchmark" in str(d) else "single run"
            out.append(m)
    return out


runs = load_runs()
st.title("AI Playtester")
st.caption("An autonomous agent plays a Unity game build, finds bugs, records clips and files reports.")

if not runs:
    st.info("No runs yet. Run `playtest` locally, or upload runs to Supabase.")
    st.stop()

overview, detail, bench = st.tabs(["Overview", "Run detail", "Benchmark"])

with overview:
    df = pd.DataFrame([{k: r.get(k) for k in ("run_id", "setup", "llm", "steps", "coverage_tiles", "levels_completed",
                                             "bugs_found", "bugs_confirmed", "wall_seconds")} for r in runs])
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Runs", len(df))
    c2.metric("Bugs reported", int(df["bugs_found"].sum()))
    c3.metric("Confirmed by replay", int(df["bugs_confirmed"].sum()))
    c4.metric("Median tiles covered", int(df["coverage_tiles"].median()))
    st.dataframe(df, hide_index=True, use_container_width=True)
    all_bugs = pd.DataFrame([{**b, "run_id": r["run_id"]} for r in runs for b in r["bugs"]])
    if not all_bugs.empty:
        st.subheader("Bug board")
        st.dataframe(all_bugs[["run_id", "severity", "kind", "title", "zone", "step", "reproduced", "source"]],
                     hide_index=True, use_container_width=True)

with detail:
    run = st.selectbox("Run", runs, format_func=lambda r: f"{r['run_id']}  ({r['llm']}, {r['bugs_found']} bugs)")
    left, right = st.columns([3, 2])
    with left:
        for b in run["bugs"]:
            with st.expander(f"[{b['severity']}] {b['title']}  (step {b['step']})", expanded=False):
                st.write(f"Type **{b['kind']}**, area `{b['zone']}`, position {b['position']}, "
                         f"reproduced by replay: **{'yes' if b.get('reproduced') else 'no'}**")
                if b.get("clip"):
                    st.image(run["clip_base"] + b["clip"], caption="Clip before the bug")
    with right:
        st.subheader("Agent decisions")
        dec = run.get("decisions") or []
        if dec:
            st.dataframe(pd.DataFrame(dec).reindex(columns=["step", "subgoal", "tool", "probe", "chosen_by", "reasoning", "new_cells",
                                                                 "new_bugs"]).dropna(axis=1, how="all"),
                         hide_index=True, use_container_width=True, height=420)
        for r in run.get("reflections", [])[-5:]:
            st.info(r)

with bench:
    st.markdown("12 seeded bugs, 3 runs per setup (5 on the farm and the airfield), 1000 steps (2D) or 600 steps (3D). Recall = share of seeded bugs found; "
                "precision = share of reports that are real seeded bugs. Details: `docs/evaluation/README.md`.")
    TITLES = {"benchmark3d_unity_airfield": "3D held-out airfield: agent v9.3 frozen before the map was built. Map 6 = main result, map 7 = "
                                            "twice as many places; tests = the same tests with no AI model",
              "benchmark3d_unity_farm": "3D held-out farm: agent v8.4 frozen before the map was built. Map 4 = new distances (main "
                                        "result), map 5 = the distances of maps 1-3",
              "benchmark3d_unity_v93_dev": "3D: agent v9.3 on maps 1-5 (tuned on them); tests = the same tests with no AI model, -clean = no bugs",
              "benchmark3d_unity_v84": "3D: agent v8.4 on all three maps (tuned on them); llm_random = random picks, llm-clean = no bugs",
              "benchmark_unity_v2": "Level 1 (trained and tuned on), 12 seeded bugs",
              "benchmark_unity_level2": "Level 2 (held out: never trained or tuned on), 12 seeded bugs",
              "benchmark_unity_v3_level1": "Level 1 rerun with the replay check",
              "benchmark3d_unity_v6": "3D: Glitch City (Unity, URP), 12 seeded 3D bugs, final agent",
              "benchmark3d_unity_map3": "3D held-out map 3 (campus): agent v7.2 frozen before the map was built",
              "benchmark3d_unity_map2": "3D held-out map 2 (harbour district): agent v6, new layout and place names",
              "benchmark3d_unity_v5": "3D: Glitch City, all setups (v5, before the player-mask check)",
              "benchmark3d_unity_v1": "3D: Glitch City, first run of the agent (v1, before fixes)"}
    csvs = (sorted((ROOT / "docs" / "evaluation").glob("benchmark_*.csv"))
            + [ROOT / "docs" / "evaluation" / f"{k}.csv" for k in TITLES if k.startswith("benchmark3d")]
            + sorted((ROOT / "results").glob("*.csv")))
    csvs = [c for c in csvs if c.exists() and not c.stem.endswith("_raw")]
    csvs = [c for c in csvs if not c.stem.endswith("_raw")]
    order = list(TITLES)
    csvs.sort(key=lambda c: order.index(c.stem) if c.stem in order else len(order))
    if not csvs:
        st.info("Run `python scripts/benchmark.py` to produce results/benchmark.csv.")
    for c in csvs:
        b = pd.read_csv(c)
        if "agent" in b:                                 # one file with several agent versions
            b["setup"] = b["agent"] + " " + b["setup"]
        if "game" in b and b["game"].nunique() > 1:      # one file with several maps: keep them apart
            b["setup"] = b["setup"] + " · " + b["game"]
        st.subheader(TITLES.get(c.stem, c.stem))
        coverage = "coverage_tiles" if "coverage_tiles" in b else "coverage_cells"
        cols = {"recall": ("recall", "mean"), "recall_sd": ("recall", "std"), "precision": ("precision", "mean"),
                "coverage": (coverage, "mean"), "runs": ("run", "count")}
        if "levels_completed" in b:
            cols["levels"] = ("levels_completed", "mean")
        if "reproduced" in b:
            cols["reported"] = ("reported", "sum")
            cols["replay_confirmed"] = ("reproduced", "sum")
        agg = b.groupby("setup").agg(**cols).sort_values("recall")
        if "replay_confirmed" in agg:
            agg["replay_rate"] = agg["replay_confirmed"] / agg["reported"].where(agg["reported"] > 0)
        st.dataframe(agg.round(3), use_container_width=True)
        st.bar_chart(agg[["recall", "precision"]], stack=False)
