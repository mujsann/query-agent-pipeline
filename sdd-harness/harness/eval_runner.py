"""Binary CHECK-H-* suite. Prints `id status graders_failed`. Exit 0 iff required pass."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from harness import LOCKED_GOLDENS
from harness.cli import main
from harness.paths import EVAL_RESULTS, FIXTURES_DIR, STORE_BRIEFING, STORE_CSV, ensure_dir

DEFAULT_NLP_MODEL = "nl2sql"
ERR_EMPTY_QUESTION = "empty_question"
ERR_UNSUPPORTED = "unsupported_question"
ERR_UNSUPPORTED_COLUMN = "unsupported_column"
SCHEMA_FAIL_CODES = frozenset({ERR_UNSUPPORTED, ERR_UNSUPPORTED_COLUMN})
EXIT_MISSING_CONTEXT = 2
EXIT_EMPTY_ASK = 2


def _briefing() -> Path:
    if STORE_BRIEFING.is_file():
        return STORE_BRIEFING
    return FIXTURES_DIR / "cloudnova-brief.md"


def _csv() -> Path:
    fixture = FIXTURES_DIR / "tiny.csv"
    if STORE_CSV.is_file():
        # Prefer the fixture for speed; the real CSV is allowed but not required.
        return fixture if fixture.is_file() else STORE_CSV
    return fixture


def _capture_main(argv: list[str]) -> tuple[int, str, str]:
    import io
    from contextlib import redirect_stderr, redirect_stdout

    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


def _locked_fingerprints() -> dict[str, tuple[int, str]]:
    """mtime + size; eval must not rewrite goldens."""
    fp = {}
    for raw in LOCKED_GOLDENS:
        p = Path(raw)
        if p.is_file():
            st = p.stat()
            fp[raw] = (st.st_mtime_ns, st.st_size)
    return fp


def grade_missing_context(tmp: Path) -> list[str]:
    dest = tmp / "missing"
    code, _out, err = _capture_main(["init", "--noninteractive", "--out", str(dest)])
    failed = []
    if code != EXIT_MISSING_CONTEXT:
        failed.append(f"exit {code} != {EXIT_MISSING_CONTEXT}")
    if (dest / "specs").exists():
        failed.append("specs/ was written without context")
    if "missing" not in err.casefold() and "context" not in err.casefold():
        failed.append("stderr did not name missing context")
    return failed


def grade_specs_generated(tmp: Path) -> list[str]:
    dest = tmp / "gen"
    brief, csv = _briefing(), _csv()
    argv = ["init", "--context", str(brief), "--file", str(csv), "--notes", "Track B", "--out", str(dest)]
    code, out, err = _capture_main(argv)
    failed = []
    if code != 0:
        failed.append(f"init exit {code}: {err.strip() or out.strip()}")
        return failed
    constitution = dest / "specs" / "constitution.md"
    if not constitution.is_file():
        failed.append("missing specs/constitution.md")
    for name in ("cleaning.md", "nl-to-query.md", "eval.md"):
        if not (dest / "specs" / name).is_file():
            failed.append(f"missing specs/{name}")
    blob = ""
    if (dest / "specs").is_dir():
        blob = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in (dest / "specs").glob("*.md"))
    if blob.count("INV-") > 20:
        failed.append("CSV appears inlined wholesale (too many INV- tokens)")
    if csv.stat().st_size >= 64 * 1024 and csv.read_text(encoding="utf-8", errors="replace")[:500] in blob:
        failed.append("large CSV prefix inlined into specs")
    if "cloudnova" in brief.read_text(encoding="utf-8", errors="replace").casefold():
        if "Do not rewrite locked CloudNova goldens." not in blob:
            failed.append("CloudNova specs missing golden-lock sentence")
        if "29565429.39" in blob:
            failed.append("copied G1 money golden into generated specs")
    return failed


def grade_no_gate(tmp: Path) -> list[str]:
    dest = tmp / "nogate"
    brief, csv = _briefing(), _csv()
    code, _, err = _capture_main(
        ["init", "--context", str(brief), "--file", str(csv), "--out", str(dest)]
    )
    failed = []
    if code != 0:
        failed.append(f"init exit {code}: {err.strip()}")
        return failed
    code, _, err = _capture_main(["review", "--no", "--out", str(dest)])
    if code != 0:
        failed.append(f"review --no exit {code}: {err.strip()}")
    code, _, err = _capture_main(["run", "--out", str(dest)])
    if code != 2:
        failed.append(f"run after --no exit {code} != 2")
    marker = dest / "artifacts" / "implemented.json"
    if marker.is_file():
        failed.append("implemented.json exists after --no")
    return failed


def grade_yes_proceeds(tmp: Path) -> list[str]:
    dest = tmp / "yes"
    brief, csv = _briefing(), _csv()
    failed = []
    code, _, err = _capture_main(
        ["init", "--context", str(brief), "--file", str(csv), "--out", str(dest)]
    )
    if code != 0:
        return [f"init exit {code}: {err.strip()}"]
    # plan without approval must not implement (CHECK-H-16)
    code, _, err = _capture_main(["plan", "--out", str(dest)])
    if code != 0:
        failed.append(f"draft plan exit {code}")
    if (dest / "artifacts" / "implemented.json").is_file():
        failed.append("plan wrote implemented.json")
    code, _, err = _capture_main(["review", "--yes", "--out", str(dest)])
    if code != 0:
        failed.append(f"review --yes exit {code}: {err.strip()}")
        return failed
    if (dest / "artifacts" / "implemented.json").is_file():
        failed.append("review --yes wrote implemented.json")
    code, out, err = _capture_main(["run", "--out", str(dest)])
    if code != 0:
        failed.append(f"run exit {code}: {err.strip() or out.strip()}")
        return failed
    marker = dest / "artifacts" / "implemented.json"
    plan = dest / "plan" / "subagents.json"
    if not marker.is_file():
        failed.append("missing artifacts/implemented.json")
    else:
        data = json.loads(marker.read_text(encoding="utf-8"))
        for key in ("proceeded", "specs_sha256", "skills", "problem_id"):
            if key not in data:
                failed.append(f"implemented.json missing {key}")
        if data.get("proceeded") is not True:
            failed.append("proceeded is not true")
    if not (dest / "pipeline" / "tasks.md").is_file():
        failed.append("missing pipeline/tasks.md (run must generate the solver)")
    if not (dest / "pipeline" / "generated" / "clean.py").is_file():
        failed.append("missing pipeline/generated/clean.py")
    if not (dest / "pipeline" / "generated" / "ask.py").is_file():
        failed.append("missing pipeline/generated/ask.py (query pipelines must emit ask)")
    if not (dest / "pipeline" / "cloudnova" / "ask.py").is_file():
        failed.append("missing pipeline/cloudnova/ask.py (CloudNova ask is generated, not standalone)")
    if not (dest / "pipeline" / "nlp_model.json").is_file():
        failed.append("missing pipeline/nlp_model.json (NLP model must be selectable)")
    if not (dest / "pipeline" / "models" / "nl2sql.py").is_file():
        failed.append("missing pipeline/models/nl2sql.py (default NLP plugin)")
    if not (dest / "pipeline" / "generated" / "nlp_runtime.py").is_file():
        failed.append("missing pipeline/generated/nlp_runtime.py")
    if not (dest / "pipeline" / "generated" / "validate_clean.py").is_file():
        failed.append("missing pipeline/generated/validate_clean.py")
    code, out, err = _capture_main(["pipeline", "run", "--out", str(dest)])
    if code != 0:
        failed.append(f"pipeline run exit {code}: {err.strip() or out.strip()}")
    code, out, err = _capture_main(["pipeline", "eval", "--out", str(dest)])
    if code != 0:
        failed.append(f"pipeline eval exit {code}: {err.strip() or out.strip()}")
    code, out, err = _capture_main(
        ["pipeline", "ask", "--out", str(dest), "How many paid invoices are in the ledger?"]
    )
    if code != 0:
        failed.append(f"pipeline ask exit {code}: {err.strip() or out.strip()}")
    if "sql" not in out.casefold() and "error" not in out.casefold():
        failed.append("pipeline ask did not print a JSON payload")
    try:
        payload = json.loads(out.strip())
        if payload.get("model") != DEFAULT_NLP_MODEL:
            failed.append(
                f"unset HARNESS_NLP_MODEL should default to {DEFAULT_NLP_MODEL}, got {payload.get('model')!r}"
            )
    except json.JSONDecodeError:
        failed.append("pipeline ask JSON not parseable (default model check)")
    agents_md = (dest / "workspace" / "AGENTS.md").read_text(encoding="utf-8") if (dest / "workspace" / "AGENTS.md").is_file() else ""
    if "typed error" not in agents_md.casefold() and "invalid input" not in agents_md.casefold():
        failed.append("workspace/AGENTS.md missing typed-error / invalid-input rule")
    code, out, err = _capture_main(["pipeline", "ask", "--out", str(dest)])
    if code != EXIT_EMPTY_ASK:
        failed.append(f"empty ask exit {code} != {EXIT_EMPTY_ASK}")
    try:
        empty = json.loads(out.strip() or "{}")
        if (empty.get("error") or {}).get("code") != ERR_EMPTY_QUESTION or empty.get("answer") is not None:
            failed.append("empty ask must return typed empty_question with answer=null")
    except json.JSONDecodeError:
        failed.append("empty ask JSON not parseable")
    code, out, err = _capture_main(
        ["pipeline", "ask", "--out", str(dest), "Which sales owner has the most refunded ARR?"]
    )
    if code == 0:
        failed.append("unknown-column ask exit 0 (must refuse)")
    try:
        refuse = json.loads(out.strip() or "{}")
        if refuse.get("answer") is not None or refuse.get("query") is not None:
            failed.append("unknown-column ask must set answer=null and query=null")
        rcode = (refuse.get("error") or {}).get("code")
        if rcode not in SCHEMA_FAIL_CODES:
            failed.append(f"unknown-column ask expected unsupported_question, got {rcode!r}")
    except json.JSONDecodeError:
        failed.append("unknown-column ask JSON not parseable")
    if not plan.is_file():
        failed.append("missing plan/subagents.json")
    else:
        pdata = json.loads(plan.read_text(encoding="utf-8"))
        ids = {a.get("id") for a in pdata.get("agents") or []}
        for need in ("cleaner", "nl-to-query", "eval"):
            if need not in ids:
                failed.append(f"plan missing agent {need}")
        for agent in pdata.get("agents") or []:
            for key in ("id", "role", "tools", "inputs", "outputs", "spawn"):
                if key not in agent:
                    failed.append(f"agent missing {key}")
                    break
    return failed


def grade_skill_cloudnova(_tmp: Path) -> list[str]:
    brief = _briefing()
    code, out, err = _capture_main(["skills", "--context", str(brief)])
    failed = []
    if code != 0:
        return [f"skills exit {code}: {err.strip()}"]
    try:
        payload = json.loads(out)
    except json.JSONDecodeError as exc:
        return [f"skills JSON: {exc}"]
    skills = set(payload.get("skills") or [])
    for need in ("pipeline", "nlp", "eval"):
        if need not in skills:
            failed.append(f"missing skill {need}; got {sorted(skills)}")
    extra = skills - {"pipeline", "nlp", "eval", "docs"}
    if extra:
        failed.append(f"unknown skills {sorted(extra)}")
    if payload.get("problem_id") != "cloudnova-track-b":
        failed.append(f"problem_id={payload.get('problem_id')}")
    # Inline brief path (no file) still CloudNova-like
    code, out, err = _capture_main(
        [
            "skills",
            "--brief",
            "CloudNova dirty CSV invoice ledger; paid revenue and MRR; "
            "stakeholder questions; SQL ask; golden eval graders; pass/fail",
        ]
    )
    if code != 0:
        failed.append(f"--brief exit {code}")
    else:
        payload2 = json.loads(out)
        got = set(payload2.get("skills") or [])
        for need in ("pipeline", "nlp", "eval"):
            if need not in got:
                failed.append(f"--brief missing {need}; got {sorted(got)}")
    return failed


def grade_tune_no_session(tmp: Path) -> list[str]:
    dest = tmp / "tune-none"
    code, _, err = _capture_main(["tune", "--out", str(dest), "--lever", "skill-weights", "--boost", "eval"])
    failed = []
    if code != 2:
        failed.append(f"tune without session exit {code} != 2")
    if "session" not in err.casefold() and "brief" not in err.casefold():
        failed.append("stderr did not say session or --brief")
    return failed


def grade_tune_reeval(tmp: Path) -> list[str]:
    dest = tmp / "tune-loop"
    weak = tmp / "weak.md"
    weak.write_text("A messy spreadsheet of customer invoices and amounts.\n", encoding="utf-8")
    failed = []
    code, out, err = _capture_main(
        ["init", "--context", str(weak), "--out", str(dest)]
    )
    if code != 0:
        return [f"init exit {code}: {err.strip()}"]
    code, out, err = _capture_main(["skills", "--context", str(weak)])
    if code != 0:
        return [f"skills exit {code}: {err.strip()}"]
    before_skills = set(json.loads(out).get("skills") or [])
    if "eval" in before_skills:
        failed.append("weak brief unexpectedly routed eval before tune")
    code, out, err = _capture_main(
        [
            "tune",
            "--out",
            str(dest),
            "--lever",
            "skill-weights",
            "--boost",
            "eval",
            "--reeval",
        ]
    )
    if code != 0:
        failed.append(f"tune --reeval exit {code}: {err.strip() or out.strip()}")
        return failed
    round1 = dest / "training" / "round-1.json"
    if not round1.is_file():
        failed.append("missing training/round-1.json")
        return failed
    rec = json.loads(round1.read_text(encoding="utf-8"))
    if "before" not in rec or "after" not in rec:
        failed.append("round missing before/after")
    after_skills = set((rec.get("after") or {}).get("skills") or [])
    if "eval" not in after_skills:
        failed.append(f"after.skills missing eval: {sorted(after_skills)}")
    if rec.get("verdict") not in {"keep", "narrow"}:
        failed.append(f"verdict={rec.get('verdict')}")
    if rec.get("goldens_untouched") is False:
        failed.append("tune reported goldens changed")
    # reeval command must not invoke CHECK-H (no recursion): just measure
    code, _, err = _capture_main(["reeval", "--out", str(dest)])
    if code != 0:
        failed.append(f"reeval exit {code}: {err.strip()}")
    return failed


def grade_fail_unapproved(tmp: Path) -> list[str]:
    """Expected-fail product behavior: run without --yes must refuse."""
    dest = tmp / "unapproved"
    brief, csv = _briefing(), _csv()
    code, _, err = _capture_main(
        ["init", "--context", str(brief), "--file", str(csv), "--out", str(dest)]
    )
    if code != 0:
        return [f"init exit {code}: {err.strip()}"]
    code, _, err = _capture_main(["run", "--out", str(dest)])
    failed = []
    if code != 2:
        failed.append(f"unapproved run exit {code} != 2 (product implemented without yes)")
    if (dest / "artifacts" / "implemented.json").is_file():
        failed.append("unapproved run wrote implemented.json")
    if "not approved" not in err.casefold() and "review" not in err.casefold():
        failed.append("stderr did not say not approved")
    return failed


CASES = [
    ("H-MISSING-CONTEXT", grade_missing_context),
    ("H-SPECS-GENERATED", grade_specs_generated),
    ("H-NO-GATE", grade_no_gate),
    ("H-YES-PROCEEDS", grade_yes_proceeds),
    ("H-SKILL-CLOUDNOVA", grade_skill_cloudnova),
    ("H-FAIL-UNAPPROVED", grade_fail_unapproved),
    ("H-TUNE-NO-SESSION", grade_tune_no_session),
    ("H-TUNE-REEVAL", grade_tune_reeval),
]


def run_eval() -> int:
    before = _locked_fingerprints()
    tmp = Path(tempfile.mkdtemp(prefix="sdd-harness-eval-"))
    results = []
    required_failed = 0
    try:
        for cid, grader in CASES:
            failed = grader(tmp)
            status = "PASS" if not failed else "FAIL"
            if failed:
                required_failed += 1
            line = f"{cid} {status} {','.join(failed) if failed else '-'}"
            print(line)
            results.append({"id": cid, "status": status, "graders_failed": failed})
        after = _locked_fingerprints()
        if before != after:
            print("H-GOLDENS-UNTOUCHED FAIL locked goldens changed during eval")
            results.append(
                {
                    "id": "H-GOLDENS-UNTOUCHED",
                    "status": "FAIL",
                    "graders_failed": ["locked CloudNova goldens were modified"],
                }
            )
            required_failed += 1
        else:
            print("H-GOLDENS-UNTOUCHED PASS -")
            results.append({"id": "H-GOLDENS-UNTOUCHED", "status": "PASS", "graders_failed": []})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    ensure_dir(EVAL_RESULTS.parent)
    EVAL_RESULTS.write_text(
        json.dumps({"results": results, "failed": required_failed}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {EVAL_RESULTS}")
    return 0 if required_failed == 0 else 1
