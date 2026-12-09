"""Run-directory session.json (CHECK-H-01 status machine)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from harness.paths import ensure_dir, session_dir


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def paths_for(out: str | Path) -> dict[str, Path]:
    root = session_dir(out)
    return {
        "root": root,
        "session": root / "session.json",
        "notes": root / "notes.md",
        "context": root / "context",
        "specs": root / "specs",
        "review": root / "review.json",
        "plan": root / "plan",
        "agents": root / "plan" / "agents",
        "artifacts": root / "artifacts",
        "implemented": root / "artifacts" / "implemented.json",
        "runbook": root / "artifacts" / "runbook.md",
        "workspace": root / "workspace",
        "training": root / "training",
        "weights": root / "training" / "weights.json",
        "examples": root / "training" / "examples.jsonl",
        "pipeline": root / "pipeline",
    }


def load(out: str | Path) -> dict[str, Any] | None:
    p = paths_for(out)["session"]
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def save(out: str | Path, data: dict[str, Any]) -> Path:
    ps = paths_for(out)
    ensure_dir(ps["root"])
    ps["session"].write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return ps["session"]


def require_session(out: str | Path) -> tuple[dict[str, Any], dict[str, Path]]:
    data = load(out)
    ps = paths_for(out)
    if data is None:
        raise FileNotFoundError(f"error: no session at {ps['session']}. Run `harness init` first.")
    return data, ps
