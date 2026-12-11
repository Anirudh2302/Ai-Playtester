"""Upload a run folder to Supabase (tables `runs` and `bugs`, storage bucket `clips`)."""
from __future__ import annotations

import json
import os
from pathlib import Path


def upload_run(run_dir: str) -> bool:
    url, key = os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_SERVICE_KEY")
    if not url or not key:
        return False
    from supabase import create_client

    sb = create_client(url, key)
    d = Path(run_dir)
    metrics = json.loads((d / "metrics.json").read_text())
    bugs = json.loads((d / "bugs.json").read_text())
    run_id = metrics["run_id"]
    for clip in (d / "clips").glob("*.gif"):
        sb.storage.from_("clips").upload(f"{run_id}/{clip.name}", clip.read_bytes(),
                                         {"content-type": "image/gif", "upsert": "true"})
    sb.table("runs").upsert({"run_id": run_id, "metrics": metrics,
                             "report_md": (d / "report.md").read_text()}).execute()
    if bugs:
        sb.table("bugs").upsert([{"run_id": run_id, "signature": b["signature"], "data": b} for b in bugs]).execute()
    return True
