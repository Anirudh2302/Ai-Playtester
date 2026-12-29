"""Public, read-only dashboard for AI Playtester runs.

The front page is a playable copy of the 2D test level (dashboard/frontend); ?view=data shows the plain tables.
Reads from Supabase when SUPABASE_URL / SUPABASE_ANON_KEY are set (Streamlit secrets),
otherwise from local run folders (runs/ and sample_runs/), so it works offline too.
Deploy: Streamlit Community Cloud, main file dashboard/app.py.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "dashboard")):
    if p not in sys.path:
        sys.path.insert(0, p)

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
            m = json.loads(d.read_text(encoding="utf-8"))
            m["bugs"] = json.loads((d.parent / "bugs.json").read_text(encoding="utf-8"))
            m["report_md"] = (d.parent / "report.md").read_text(encoding="utf-8")
            m["decisions"] = [json.loads(x) for x in (d.parent / "decisions.jsonl").read_text(encoding="utf-8").splitlines() if x]
            m["clip_base"] = str(d.parent / "clips") + "/"
            m["setup"] = d.parent.parent.name if "benchmark" in str(d) else "single run"
            out.append(m)
    return out


@st.cache_data(ttl=60, show_spinner=False)
def game_page() -> str:
    from game_page import build

    return build(load_runs())


if st.query_params.get("view") == "data":
    from data_view import show

    show(load_runs())
else:
    # The page is one iframe that fills the window; Streamlit's own frame around it is hidden.
    st.markdown("""<style>
      [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"], footer { display: none !important; }
      .stApp, [data-testid="stMain"] { overflow: hidden !important; background: #6fbdf0; }
      [data-testid="stMainBlockContainer"], .block-container { padding: 0 !important; max-width: none !important; }
      [data-testid="stVerticalBlock"] { gap: 0 !important; }
      iframe { position: fixed; inset: 0; width: 100vw !important; height: 100vh !important; height: 100dvh !important; border: 0; display: block; }
    </style>""", unsafe_allow_html=True)
    if hasattr(st, "iframe"):
        st.iframe(game_page(), height=800)
    else:  # Streamlit before st.iframe
        import streamlit.components.v1 as components

        components.html(game_page(), height=800, scrolling=True)
