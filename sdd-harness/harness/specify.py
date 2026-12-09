"""Emit DIR/specs/ from collected context (what/why, not codegen)."""

from __future__ import annotations

import re
from pathlib import Path

from harness import LOCKED_GOLDENS, LOCKED_HARNESS_SPEC, LOCKED_TEACHING_SUBAGENTS
from harness.paths import ensure_dir
from harness.samples import render_samples_md, sample_csv
from harness.session import paths_for

_HARD_LINE = re.compile(
    r"(\*\*|only invoices|must |shall |FX|EUR|GBP|MRR|paid|refund|annual|"
    r"stakeholder|CHECK-|canonical|quarantine)",
    re.I,
)


def extract_hard_rules(text: str, limit: int = 50) -> list[str]:
    """Bounded extract. Not a second copy of the briefing."""
    out: list[str] = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.strip().startswith("|") or _HARD_LINE.search(line):
            out.append(line)
        if len(out) >= limit:
            break
    return out


def _cloudnova_banner() -> str:
    return (
        "CloudNova for this run is generated into `DIR/pipeline/` after I "
        "`review --yes` (cleaner, ask, eval).\n\n"
        f"- process harness spec: `{LOCKED_HARNESS_SPEC}`\n"
        f"- sub-agent teaching: `{LOCKED_TEACHING_SUBAGENTS}`\n"
    )


def write_specs(
    out: str | Path,
    *,
    context_text: str,
    context_path: Path,
    notes: str,
    skills: list[str],
    problem_id: str,
    supporting: list[Path],
) -> list[Path]:
    ps = paths_for(out)
    spec_dir = ensure_dir(ps["specs"])
    written: list[Path] = []
    rules = extract_hard_rules(context_text)
    rule_block = "\n".join(f"- {r}" for r in rules) if rules else "- _(no hard-rule lines extracted; cite the context path.)_"

    constitution = _constitution(context_path, notes, skills, problem_id, rule_block, supporting)
    written.append(_write(spec_dir / "constitution.md", constitution))

    if "pipeline" in skills:
        written.append(_write(spec_dir / "cleaning.md", _cleaning(problem_id, context_path)))
    if "nlp" in skills:
        written.append(_write(spec_dir / "nl-to-query.md", _nl(problem_id)))
    if "eval" in skills:
        written.append(_write(spec_dir / "eval.md", _eval_spec(problem_id)))
    if "docs" in skills:
        written.append(_write(spec_dir / "docs.md", _docs(problem_id)))

    csvs = [p for p in supporting if p.suffix.lower() == ".csv"]
    if csvs:
        info = sample_csv(csvs[0])
        written.append(_write(spec_dir / "samples.md", render_samples_md(info)))
    return written


def _write(path: Path, body: str) -> Path:
    path.write_text(body.rstrip() + "\n", encoding="utf-8")
    return path


def _constitution(
    context_path: Path,
    notes: str,
    skills: list[str],
    problem_id: str,
    rule_block: str,
    supporting: list[Path],
) -> str:
    support = "\n".join(f"- `{p}`" for p in supporting) or "- _(none)_"
    banner = _cloudnova_banner() if problem_id == "cloudnova-track-b" else ""
    notes_line = notes.strip() or "_(none)_"
    return f"""# Constitution (durable rules)

This file is the single source of truth for **this run**. Soft narrative in the
briefing is context, not a requirement. IEEE 830: only verifiable rules count.

{banner}

## Pointers (paths, not dumps)

- Problem context: `{context_path}`
- Supporting files:
{support}

## Skills routed

{', '.join(f'`{s}`' for s in skills) or '_(none)_'}

`problem_id`: `{problem_id}`

## Extra notes

{notes_line}

## Hard rules extracted from the briefing (bounded)

{rule_block}

## Non-requirements

- Soft company story (“stitched from three systems”) is labeled context.
- Do not paste a supporting CSV into later prompts.
- Do not invent columns that are not in the context dictionary / locked schema.
"""


def _cleaning(problem_id: str, context_path: Path) -> str:
    extra = ""
    if problem_id == "cloudnova-track-b":
        extra = """
Problem-specific maps (status, FX, MRR, dates) come from the **uploaded**
briefing in this session. Universal process rules stay in docs/specs/process-harness.md.

Invalid path: unmapped tokens → quarantine, never silently paid.
"""
    return f"""# Cleaning / pipeline spec (what/why)

Skill: `pipeline`. Agent: `cleaner`. No LLM in the transform.

Context path: `{context_path}`

The cleaner is a **pure function** of the file on disk: same bytes in → same
tables out. Specify valid **and** invalid inputs (IEEE 830 completeness).

{extra}

## Checkable obligations

- Closed column world from the briefing dictionary (or locked schema).
- Canonical maps for dirty categoricals; unmapped → explicit reject/quarantine.
- Amounts parsed to numeric in invoice currency, then USD via documented FX.
- Dates: list accepted formats; document the ambiguous-date rule.
- Near-dupes: which row wins; full duplicates drop.
- Pipeline order is fixed and documented.

A requirement like “clean the CSV well” is not verifiable. “Given status
`Complete`, canonical is `paid`” is.
"""


def _nl(problem_id: str) -> str:
    extra = ""
    if problem_id == "cloudnova-track-b":
        extra = f"""
Do not rewrite locked CloudNova goldens.

NL→SQL compiler is plug-and-play: `skills/nlp/models/<id>.py`. Default `nl2sql` (TF-IDF centroids → SQL).
Swap with `HARNESS_NLP_MODEL` or `tune --lever nlp-model --model <id>`.
Aggregations are SQL against cleaned tables, not vector RAG.
"""
    return f"""# NL-to-query spec (what/why)

Skill: `nlp`. Agent: `nl-to-query`.

Required architecture: NL → **structured query** → **execute** against the
cleaned store → typed answer. Vector search over invoice text is **not**
allowed for totals, rates, rankings, or filters.

{extra}

## Checkable obligations

- Ground generation on the dictionary + ≤3 dirt samples, then execute.
- Unknown columns do not execute. Refusal is typed: `answer` is null, `query` is null, `error.code` is `unsupported_question` (never a fake `0`).
- Ambiguous questions: refuse (`ambiguous_unresolved`) or split, with a recorded behavior (eval case).
- Missing store / empty question / bad SQL: `empty_schema` / `empty_question` / `invalid_sql`.
- Shown SQL re-executes to the reported answer.
"""


def _eval_spec(problem_id: str) -> str:
    extra = ""
    if problem_id == "cloudnova-track-b":
        extra = f"""
Do not rewrite locked CloudNova goldens.

Implement against `{LOCKED_GOLDENS[2]}` (CHECK-E-*, G1–G6, G-FAIL-*). Do not
copy locked money amounts into this file; the product eval owns them.
"""
    return f"""# Eval spec (what/why)

Skill: `eval`. Agent: `eval`.

Binary pass/fail. No 1–5 “helpfulness.” Include **at least one expected-fail**
(refusal, ambiguous date, missing column). Pass = number ∧ query logic when
both apply.

{extra}

## Checkable obligations

- Suite has `id`, `input`/`question`, `ideal`/`expect`, graders.
- Isolate trials (no leaked prior answers).
- Print `id status graders_failed`.
- Exit 0 iff required cases pass.
"""


def _docs(problem_id: str) -> str:
    extra = ""
    if problem_id == "cloudnova-track-b":
        extra = f"""
Do not rewrite locked CloudNova goldens.

Teaching method: `{LOCKED_GOLDENS[4]}`. Sub-agent split: `{LOCKED_TEACHING_SUBAGENTS}`.
"""
    return f"""# Docs / teaching spec

Skill: `docs`. Agent: `spec-writer`.

Write short durable rules (AGENTS.md / constitution). Point at files; do not
inline the ledger. README: how to set it up, one command to run, and what I didn't finish.

{extra}
"""
