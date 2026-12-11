"""File confirmed bugs as GitHub issues (skips ones already filed, by signature)."""
from __future__ import annotations

import os

import requests

API = "https://api.github.com"


def file_issues(bugs: list[dict], run_url: str = "", only_confirmed: bool = True) -> list[str]:
    token, repo = os.getenv("GITHUB_TOKEN"), os.getenv("GITHUB_REPO")
    if not token or not repo:
        return []
    h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    existing = requests.get(f"{API}/repos/{repo}/issues", headers=h,
                            params={"labels": "playtester", "state": "all", "per_page": 100}, timeout=30).json()
    filed_sigs = {line.split("`")[1] for i in existing for line in (i.get("body") or "").splitlines()
                  if line.startswith("Signature: `")}
    urls = []
    for b in bugs:
        if (only_confirmed and not b.get("reproduced")) or b["signature"] in filed_sigs:
            continue
        body = "\n".join([
            f"**Found by the AI playtester** ({b['source']} oracle) at step {b['step']}.", "",
            f"- Type: {b['kind']}, severity: {b['severity']}",
            f"- Position: {b['position']}, area: `{b['zone']}`",
            f"- Reproduced by input replay: {'yes' if b.get('reproduced') else 'no'}",
            f"- Repro: reset, then replay the {b['replay_length']} recorded inputs from the run",
            f"- Run: {run_url}" if run_url else "", "",
            f"Signature: `{b['signature']}`",
        ])
        r = requests.post(f"{API}/repos/{repo}/issues", headers=h, timeout=30, json={
            "title": f"[{b['severity']}] {b['title']}", "body": body,
            "labels": ["playtester", f"bug:{b['kind']}"]})
        if r.ok:
            urls.append(r.json()["html_url"])
    return urls
