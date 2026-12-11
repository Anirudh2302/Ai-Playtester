"""Command line entry point: `playtest --steps 300 --bugs 1,2,5`."""
from __future__ import annotations

import argparse
import json

from .config import RunConfig


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Run the AI playtester against a game build.")
    p.add_argument("--build", help="Path to the Unity build (omit to use the built-in mock game)")
    p.add_argument("--bugs", help="Seeded bug ids to enable, e.g. 1,2,5")
    p.add_argument("--steps", type=int, help="Environment step budget")
    p.add_argument("--no-llm", action="store_true", help="Explorer and rule oracles only (CI smoke test)")
    p.add_argument("--provider", help="ollama | groq | gemini | anthropic | openai")
    p.add_argument("--model", help="Model name, e.g. qwen3-vl:4b-instruct")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--level", type=int, default=1, help="Level to play (2 = held-out level)")
    p.add_argument("--policy", default="explorer", help="Without the LLM: explorer | random")
    p.add_argument("--file-issues", action="store_true", help="File confirmed bugs as GitHub issues")
    p.add_argument("--upload", action="store_true", help="Upload the run to Supabase")
    p.add_argument("--fail-on", default="", help="Exit 1 if bugs of these kinds are found, e.g. crash,softlock")
    a = p.parse_args(argv)

    cfg = RunConfig(seed=a.seed, level=a.level)
    if a.build:
        cfg.unity_build_path = a.build
    if a.bugs is not None:
        cfg.bug_seed = [int(x) for x in a.bugs.split(",") if x.strip()]
    if a.steps:
        cfg.max_steps = a.steps
    if a.provider:
        cfg.llm_provider = a.provider
    if a.model:
        cfg.llm_model = a.model
    cfg.use_llm = not a.no_llm
    cfg.policy = a.policy

    from .agent import run_playtest

    summary = run_playtest(cfg)
    print(json.dumps({k: v for k, v in summary.items() if k != "reflections"}, indent=2))

    bugs = json.loads(open(f"{summary['dir']}/bugs.json").read())
    if a.file_issues:
        from .reporting.github_issues import file_issues

        for url in file_issues(bugs):
            print("Filed", url)
    if a.upload:
        from .reporting.store import upload_run

        print("Uploaded to Supabase" if upload_run(summary["dir"]) else "Supabase not configured; skipped upload")
    fail_kinds = {k for k in a.fail_on.split(",") if k}
    if any(b["kind"] in fail_kinds for b in bugs):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
