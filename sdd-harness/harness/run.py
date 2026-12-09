"""Solve from agreed specs after --yes (CHECK-H-10, CHECK-H-12)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from harness.paths import ensure_dir
from harness.plan import write_plan
from harness.session import now_iso, require_session, save
from tools.emit_pipeline import emit_pipeline


def run(out: str, *, delegate_cloudnova: bool = False) -> int:
    try:
        session, ps = require_session(out)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    status = session.get("status")
    specs = ps["specs"]
    if status not in ("approved", "ran"):
        print("error: not approved. Run `python -m harness review --yes` first.", file=sys.stderr)
        return 2
    if not specs.is_dir() or not any(specs.glob("*.md")):
        print("error: no agreed specs", file=sys.stderr)
        return 2

    plan_path = write_plan(out, gate="approved")
    spec_hashes = {}
    for p in sorted(specs.glob("*.md")):
        spec_hashes[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()

    ensure_dir(ps["artifacts"])
    ensure_dir(ps["workspace"])
    pipeline_root = emit_pipeline(out, session)
    implemented = {
        "proceeded": True,
        "at": now_iso(),
        "specs_sha256": spec_hashes,
        "skills": session.get("skills") or [],
        "problem_id": session.get("problem_id"),
        "plan": str(plan_path),
        "pipeline": str(pipeline_root),
        "delegate_cloudnova": bool(delegate_cloudnova),
        "spawned_cloud_agents": False,
        "limitation": (
            "Cursor cloud agents are not spawned. "
            "pipeline/ is generated locally from context + skills + tools."
        ),
    }
    ps["implemented"].write_text(json.dumps(implemented, indent=2) + "\n", encoding="utf-8")
    ps["runbook"].write_text(_runbook(session, ps), encoding="utf-8")
    (ps["workspace"] / "AGENTS.md").write_text(_agents_md(session, ps), encoding="utf-8")

    session["status"] = "ran"
    session["ran_at"] = implemented["at"]
    session["pipeline"] = str(pipeline_root)
    save(out, session)

    print(f"run: proceeded from agreed specs in {specs}")
    print(f"wrote {ps['implemented']}")
    print(f"wrote {plan_path}")
    print(f"generated pipeline {pipeline_root}")
    print("next:")
    print(f"  python3 -m harness pipeline run --out {out}")
    print(f"  python3 -m harness pipeline validate --out {out}")
    print(f"  python3 -m harness pipeline eval --out {out}")
    skills = session.get("skills") or []
    if "nlp" in skills:
        print(f'  python3 -m harness pipeline ask --out {out} "…"')
        if session.get("problem_id") == "cloudnova-track-b":
            print(f'  cd {pipeline_root} && python3 -m cloudnova ask "…"')

    if delegate_cloudnova:
        _try_delegate(pipeline_root)
    return 0


def _try_delegate(pipeline_root: Path) -> None:
    module = "cloudnova" if (pipeline_root / "cloudnova" / "__main__.py").is_file() else "generated"
    if not (pipeline_root / "generated" / "eval_cases.py").is_file():
        print("delegate: no generated pipeline eval; skipped", file=sys.stderr)
        return
    print(f"delegate: `{sys.executable} -m {module} eval` in {pipeline_root}")
    try:
        proc = subprocess.run(
            [sys.executable, "-m", module, "eval"],
            cwd=str(pipeline_root),
            capture_output=True,
            text=True,
            timeout=120,
        )
        print(proc.stdout[-2000:] if proc.stdout else "")
        if proc.returncode != 0:
            print(
                f"delegate: {module} eval exit {proc.returncode} (optional; harness run still succeeded)",
                file=sys.stderr,
            )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"delegate: skipped ({exc})", file=sys.stderr)


def _runbook(session: dict, ps: dict) -> str:
    pid = session.get("problem_id")
    skills = session.get("skills") or []
    ask_bits = ""
    if "nlp" in skills:
        ask_bits = f"""
```bash
python3 -m harness pipeline ask --out {ps['root']} "…"
```
"""
        if pid == "cloudnova-track-b":
            ask_bits += f"""
CloudNova CLI:

```bash
cd {ps['pipeline']}
python3 -m cloudnova ask "…"
```
"""
    return f"""# Runbook (agreed specs)

problem_id: `{pid}`
skills: {', '.join(skills)}
agreed specs: `{ps['specs']}`
plan: `{ps['plan'] / 'subagents.json'}`

After `--yes`, `run` generates `pipeline/` from the briefing, the session specs, `skills/`, and `agent/roles/`.

```bash
python3 -m harness pipeline run --out DIR
python3 -m harness pipeline eval --out DIR
```

{ask_bits}

## Order

1. spec-writer — only if specs must change; then re-review.
2. cleaner — pipeline skill, file on disk.
3. nl-to-query — structured query + ask, only if `nlp` was routed.
4. eval — binary suite including expected-fail.
"""


def _agents_md(session: dict, ps: dict) -> str:
    return f"""# AGENTS.md

Short rules for later agents. Closest file wins. If I contradict this in chat, follow chat, then write the decision into `{ps['specs'] / 'constitution.md'}`.

- problem_id: `{session.get('problem_id')}`
- Agreed specs: `{ps['specs']}`
- Context path: `{session.get('context_file')}`
- Supporting files (paths only): {', '.join(session.get('supporting_files') or []) or '(none)'}
- Don't paste the CSV. Schema + a few dirty rows live in `specs/samples.md` if present.
- Don't rewrite locked CloudNova goldens.
- Don't start implementation unless review.json decision is yes (this workspace already is).
- Longer notes: `sdd-harness/agent/instructions.md`.
- Spec before code. Path, not dump. SQL for totals, not RAG.
- Bad input: typed error, `answer=null`, `query=null`. Never a fake number.
- Binary evals; grade number and SQL; don't edit expected answers to hide a bug.
"""
