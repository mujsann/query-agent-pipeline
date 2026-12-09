"""Closed skill registry and keyword routing (CHECK-H-05, CHECK-H-06)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from harness import SKILL_IDS
from harness.paths import REGISTRY_PATH

# Signals are matched against context text + notes + supporting filenames —
# never against CSV bodies (CHECK-H-06). Edit skills/registry.json by hand.


def _load_registry() -> list[dict[str, Any]]:
    if REGISTRY_PATH.is_file():
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        return list(data.get("skills") or [])
    return []


REGISTRY: list[dict[str, Any]] = _load_registry() or [
    {
        "id": "pipeline",
        "aliases": ["etl", "clean", "transform"],
        "signals": [
            "csv",
            "dirty",
            "invoice",
            "ledger",
            "normalize",
            "status",
            "fx",
            "dedup",
            "quarantine",
            "transform",
        ],
        "agent": "cleaner",
    },
    {
        "id": "nlp",
        "aliases": ["nl-to-query", "nl2sql", "text-to-sql"],
        "signals": [
            "natural language",
            "question",
            "sql",
            "ask",
            "stakeholder",
            "rag",
            "query",
            "nl-to-query",
        ],
        "agent": "nl-to-query",
    },
    {
        "id": "eval",
        "aliases": ["evals", "golden"],
        "signals": [
            "eval",
            "golden",
            "pass/fail",
            "grader",
            "stakeholder question",
            "expected-fail",
            "expected fail",
        ],
        "agent": "eval",
    },
    {
        "id": "docs",
        "aliases": ["teaching", "guide"],
        "signals": [
            "document",
            "teaching",
            "spec",
            "readme",
            "briefing",
            "business context",
        ],
        "agent": "spec-writer",
    },
]

_WORD = re.compile(r"[a-z0-9/+-]+")


def _haystack(text: str, filenames: list[str]) -> str:
    names = " ".join(Path(n).name for n in filenames)
    return f"{text}\n{names}".casefold()


def _hit(signal: str, hay: str) -> bool:
    s = signal.casefold()
    if " " in s or "/" in s:
        return s in hay
    return s in set(_WORD.findall(hay)) or s in hay


_DATA_SUFFIXES = {".csv", ".tsv", ".parquet", ".jsonl"}


def _is_data_file(name: str) -> bool:
    return Path(name).suffix.casefold() in _DATA_SUFFIXES


def route_skills(
    context_text: str = "",
    notes: str = "",
    filenames: list[str] | None = None,
    context_is_markdown: bool = False,
) -> list[str]:
    """Return sorted skill ids. Unknown ids are never emitted.

    This is a **data-pipeline** harness, not a general coding agent.
    Timing: called at `init` (before specify) and again at `tune`/`reeval`.
    Inputs: briefing text + notes + filenames — never CSV bodies.
    A supporting data file (.csv/.tsv/.parquet/.jsonl) always selects `pipeline`.
    """
    names = filenames or []
    hay = _haystack(f"{context_text}\n{notes}", names)
    selected: list[str] = []
    for skill in REGISTRY:
        sid = skill["id"]
        if sid not in SKILL_IDS:
            continue
        if any(_hit(sig, hay) for sig in skill["signals"]):
            selected.append(sid)
    if any(_is_data_file(n) for n in names) and "pipeline" not in selected:
        selected.append("pipeline")
    if context_is_markdown and "docs" not in selected:
        selected.append("docs")
    return sorted(set(selected), key=SKILL_IDS.index)


def detect_problem_id(
    context_text: str = "",
    notes: str = "",
    filenames: list[str] | None = None,
) -> str:
    hay = _haystack(f"{context_text}\n{notes}", filenames or [])
    if "cloudnova" in hay:
        return "cloudnova-track-b"
    ledgerish = any(k in hay for k in ("invoice", "ledger", "csv"))
    revenueish = any(k in hay for k in ("paid", "mrr", "recognized revenue", "refund"))
    questions = any(k in hay for k in ("stakeholder", "question", "eval"))
    if ledgerish and revenueish and questions:
        return "cloudnova-track-b"
    return "generic"


def route_from_files(
    context_path: Path | None,
    notes: str = "",
    supporting: list[Path] | None = None,
) -> tuple[list[str], str, str]:
    """Read context text only (not CSV bodies). Returns skills, problem_id, excerpt."""
    text = ""
    is_md = False
    names: list[str] = []
    if context_path is not None:
        names.append(str(context_path))
        is_md = context_path.suffix.lower() in {".md", ".txt", ".rst"}
        try:
            text = context_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
    for p in supporting or []:
        names.append(str(p))
    skills = route_skills(text, notes, names, context_is_markdown=is_md)
    problem_id = detect_problem_id(text, notes, names)
    excerpt = text.strip().splitlines()[0][:200] if text.strip() else ""
    return skills, problem_id, excerpt


def skills_payload(skills: list[str], problem_id: str) -> str:
    return json.dumps({"skills": skills, "problem_id": problem_id}, indent=2)
