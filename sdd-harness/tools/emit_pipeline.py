"""After --yes: generate a runnable pipeline from context + skills (not a plan-only stub)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from harness.paths import HARNESS_ROOT, ensure_dir
from harness.session import paths_for

SKILLS_DIR = HARNESS_ROOT / "skills"
AGENT_DIR = HARNESS_ROOT / "agent"
DEFAULT_NLP_MODEL = "nl2sql"
ENV_NLP_MODEL = "HARNESS_NLP_MODEL"
ERR_UNSUPPORTED = "unsupported_question"
ERR_AMBIGUOUS = "ambiguous_unresolved"


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _questions(text: str) -> list[str]:
    out = []
    for m in re.finditer(r"^\s*\d+\.\s+(.+)$", text, re.M):
        q = m.group(1).strip().strip('"')
        if len(q) > 12:
            out.append(q)
    return out[:8]


def _status_maps(text: str) -> dict[str, str]:
    """Pull canonical ← dirty tokens from markdown tables when present."""
    maps: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        canon, rest = cells[0].strip("`"), cells[1]
        if canon.lower() in {"canonical", "column"} or set(canon) <= {"-", ":"}:
            continue
        if canon.casefold() in {"paid", "pending", "failed", "refunded", "void"}:
            for tok in re.split(r"[,/]", rest):
                t = tok.strip().strip("`")
                if t and t.lower() not in {"dirty variants you'll see", "dirty variants"}:
                    maps[t.casefold()] = canon.casefold()
    return maps


def emit_pipeline(out: str | Path, session: dict) -> Path:
    ps = paths_for(out)
    root = ensure_dir(ps["pipeline"])
    pkg = ensure_dir(root / "generated")
    context_path = Path(session.get("context_file") or "")
    context_text = _read(context_path) if context_path.is_file() else ""
    csvs = [p for p in (session.get("supporting_files") or []) if str(p).lower().endswith(".csv")]
    csv_path = csvs[0] if csvs else ""
    questions = _questions(context_text)
    status_map = _status_maps(context_text)
    skills = session.get("skills") or []
    has_nlp = "nlp" in skills
    skill_blobs = []
    for sid in skills:
        skill_blobs.append(_read(SKILLS_DIR / sid / "SKILL.md"))

    (root / "tasks.md").write_text(_tasks_md(session, csv_path, questions, skills, has_nlp), encoding="utf-8")
    (root / "README.md").write_text(_pipeline_readme(session, csv_path, has_nlp), encoding="utf-8")
    (root / "AGENTS.md").write_text(_pipeline_agents(session, csv_path, has_nlp), encoding="utf-8")
    (root / "questions.json").write_text(json.dumps({"questions": questions}, indent=2) + "\n", encoding="utf-8")
    if has_nlp:
        (root / "eval_suite.json").write_text(json.dumps(_eval_suite(questions), indent=2) + "\n", encoding="utf-8")
    (root / "status_map.json").write_text(json.dumps(status_map, indent=2) + "\n", encoding="utf-8")
    (pkg / "__init__.py").write_text('"""Generated pipeline package (from harness run)."""\n', encoding="utf-8")
    (pkg / "__main__.py").write_text(_main_py(has_nlp), encoding="utf-8")
    _emit_cleaner(pkg, root, csv_path)
    (pkg / "eval_cases.py").write_text(_eval_cases_py(has_nlp), encoding="utf-8")
    ask_path = pkg / "ask.py"
    if has_nlp:
        model_id = _nlp_model_id(out)
        _copy_nlp_plugins(root, pkg, model_id)
        codes_src = SKILLS_DIR / "nlp" / "codes.py"
        if codes_src.is_file():
            (pkg / "codes.py").write_text(codes_src.read_text(encoding="utf-8"), encoding="utf-8")
        ask_src = SKILLS_DIR / "nlp" / "ask.py"
        ask_path.write_text(
            (ask_src.read_text(encoding="utf-8") if ask_src.is_file() else _ask_py()),
            encoding="utf-8",
        )
        _emit_query_product(root, session)
    else:
        if ask_path.is_file():
            ask_path.unlink()
        runtime = pkg / "nlp_runtime.py"
        if runtime.is_file():
            runtime.unlink()
        _remove_query_product(root)
    (root / "skills_used.md").write_text(
        "\n\n".join(b.strip() for b in skill_blobs if b.strip()) + "\n",
        encoding="utf-8",
    )
    return root


def _emit_cleaner(pkg: Path, root: Path, csv_path: str) -> None:
    src = SKILLS_DIR / "pipeline" / "cleaner.py"
    if src.is_file():
        (pkg / "clean.py").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    else:
        (pkg / "clean.py").write_text(_clean_py(csv_path), encoding="utf-8")
    (root / "source.json").write_text(json.dumps({"csv": csv_path}, indent=2) + "\n", encoding="utf-8")
    val = SKILLS_DIR / "pipeline" / "validate.py"
    if val.is_file():
        (pkg / "validate_clean.py").write_text(val.read_text(encoding="utf-8"), encoding="utf-8")


def _nlp_model_id(out: str | Path) -> str:
    env = (os.environ.get(ENV_NLP_MODEL) or "").strip()
    if env:
        return env
    overlay = paths_for(out)["training"] / "nlp_model.json"
    if overlay.is_file():
        try:
            mid = json.loads(overlay.read_text(encoding="utf-8")).get("id")
            if mid:
                return str(mid)
        except (OSError, json.JSONDecodeError):
            pass
    catalog = SKILLS_DIR / "nlp" / "models.json"
    if catalog.is_file():
        try:
            return str(json.loads(catalog.read_text(encoding="utf-8")).get("default") or DEFAULT_NLP_MODEL)
        except (OSError, json.JSONDecodeError):
            pass
    return DEFAULT_NLP_MODEL


def _copy_nlp_plugins(root: Path, pkg: Path, model_id: str) -> None:
    src = SKILLS_DIR / "nlp" / "models"
    dest = ensure_dir(root / "models")
    if src.is_dir():
        for p in sorted(src.glob("*.py")):
            (dest / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    runtime_src = SKILLS_DIR / "nlp" / "runtime.py"
    if runtime_src.is_file():
        (pkg / "nlp_runtime.py").write_text(runtime_src.read_text(encoding="utf-8"), encoding="utf-8")
    catalog_src = SKILLS_DIR / "nlp" / "models.json"
    if catalog_src.is_file():
        (root / "models.json").write_text(catalog_src.read_text(encoding="utf-8"), encoding="utf-8")
    default_id = DEFAULT_NLP_MODEL
    if catalog_src.is_file():
        try:
            default_id = str(json.loads(catalog_src.read_text(encoding="utf-8")).get("default") or DEFAULT_NLP_MODEL)
        except (OSError, json.JSONDecodeError):
            default_id = DEFAULT_NLP_MODEL
    (root / "nlp_model.json").write_text(
        json.dumps(
            {
                "id": model_id or default_id,
                "default": default_id,
                "env": f"{ENV_NLP_MODEL} is optional; unset uses default",
                "swap": f"{ENV_NLP_MODEL}=<id>, or tune --lever nlp-model --model <id>, or drop models/<id>.py and edit this file",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def _emit_query_product(root: Path, session: dict) -> None:
    """Named product CLI for CloudNova-like query pipelines (generated, not a sibling tree)."""
    pid = session.get("problem_id") or ""
    if pid != "cloudnova-track-b":
        return
    cn = ensure_dir(root / "cloudnova")
    (cn / "__init__.py").write_text('"""Generated CloudNova product (from harness run)."""\n', encoding="utf-8")
    (cn / "__main__.py").write_text(
        "from cloudnova.cli import main\n\nif __name__ == '__main__':\n    raise SystemExit(main())\n",
        encoding="utf-8",
    )
    (cn / "ask.py").write_text(_cloudnova_ask_py(), encoding="utf-8")
    (cn / "cli.py").write_text(_cloudnova_cli_py(), encoding="utf-8")


def _remove_query_product(root: Path) -> None:
    cn = root / "cloudnova"
    if not cn.is_dir():
        return
    for name in ("__init__.py", "__main__.py", "ask.py", "cli.py"):
        p = cn / name
        if p.is_file():
            p.unlink()


def _tasks_md(session: dict, csv_path: str, questions: list[str], skills: list[str], has_nlp: bool) -> str:
    qlines = "\n".join(f"- {q}" for q in questions) or "- _(no numbered questions in briefing)_"
    ask_done = (
        "`python3 -m harness pipeline ask --out DIR \"…\"` answers from the generated query layer."
        if has_nlp
        else "No ask: this pipeline did not route `nlp`."
    )
    nlp_task = (
        "2. **nl-to-query** (`nlp`) — compile briefing questions to SQL against cleaned tables; "
        "refuse unknown columns / ambiguous dates / bad SQL with typed errors (`answer=null`, `query=null`).\n"
        if has_nlp
        else "2. _(no nlp skill — no ask generated)_\n"
    )
    return f"""# Tasks (generated after review --yes)

problem_id: `{session.get("problem_id")}`
skills: {", ".join(f"`{s}`" for s in skills) or "_(none)_"}
CSV path (code reads this; do not paste): `{csv_path or "MISSING"}`

## After the human gate

1. **cleaner** (`pipeline`) — load CSV as strings; apply maps in `status_map.json`; write `data/clean.db`.
{nlp_task}3. **eval** (`eval`) — binary cases from the questions below + one expected-fail.

## Questions extracted from uploaded context

{qlines}

## Done when

`python3 -m harness pipeline eval --out DIR` prints per-case lines and an expected-fail refuses an unknown column.
{ask_done}
"""


def _pipeline_readme(session: dict, csv_path: str, has_nlp: bool) -> str:
    pid = session.get("problem_id")
    ask_block = ""
    if has_nlp:
        ask_block = 'python3 -m harness pipeline ask --out DIR "…"\n'
        if pid == "cloudnova-track-b":
            ask_block += 'cd DIR/pipeline && python3 -m cloudnova ask "…"\n'
    return f"""# Generated pipeline

What `python3 -m harness run` wrote after I `--yes`'d the specs.

```bash
python3 -m harness pipeline run --out DIR
python3 -m harness pipeline eval --out DIR
{ask_block}```

CSV: `{csv_path or "set CLOUDNOVA_CSV"}`. Code reads the file. Don't paste it.

Ask is here only if skill `nlp` was routed.
"""


def _pipeline_agents(session: dict, csv_path: str, has_nlp: bool) -> str:
    return f"""# AGENTS.md (this pipeline)

- Briefing: `{session.get("context_file")}`
- CSV: `{csv_path}`
- Specs I approved: session `specs/` one directory up
- Skills: {", ".join(session.get("skills") or [])}
- Ask: {"yes (nlp)" if has_nlp else "no"}
- Don't paste the CSV. Don't RAG the totals.
- Empty question / unknown column / split date / bad SQL: typed error, `answer=null`, `query=null`. Don't invent a number.
- Longer notes: `sdd-harness/agent/instructions.md`.
"""


def _main_py(has_nlp: bool) -> str:
    ask_import = "from generated.ask import ask\n" if has_nlp else ""
    ask_parser = '    p_ask = sub.add_parser("ask")\n    p_ask.add_argument("question", nargs="*")\n' if has_nlp else ""
    ask_branch = """    if args.cmd == "ask":
        import json
        q = " ".join(args.question).strip()
        print(json.dumps(ask(q), indent=2, ensure_ascii=False, default=str))
        return 0
""" if has_nlp else ""
    return f'''"""python -m generated clean | eval{" | ask" if has_nlp else ""}."""

from __future__ import annotations

import argparse

from generated.clean import materialize
from generated.eval_cases import run_eval
{ask_import}

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="generated")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("clean")
    sub.add_parser("eval")
{ask_parser}    args = p.parse_args(argv)
    if args.cmd == "clean":
        db = materialize()
        print(f"wrote {{db}}")
        return 0
{ask_branch}    return run_eval()


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _clean_py(csv_path: str) -> str:
    return f'''"""Deterministic cleaner generated from session context (stdlib)."""

from __future__ import annotations

import csv
import json
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAP_PATH = ROOT / "status_map.json"
DEFAULT_CSV = {csv_path!r}
DB_PATH = ROOT / "data" / "clean.db"


def _map_status(raw: str, maps: dict[str, str]) -> str:
    key = (raw or "").strip().casefold()
    return maps.get(key, key)


def materialize(csv_path: str | None = None) -> Path:
    src = Path(os.environ.get("GENERATED_CSV") or csv_path or DEFAULT_CSV)
    if not src.is_file():
        raise FileNotFoundError(f"CSV not found: {{src}}")
    maps = {{}}
    if MAP_PATH.is_file():
        maps = json.loads(MAP_PATH.read_text(encoding="utf-8"))
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DROP TABLE IF EXISTS invoices")
    with src.open(newline="", encoding="utf-8", errors="replace") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("CSV has no header")
        cols = [c for c in reader.fieldnames if c]
        conn.execute(
            "CREATE TABLE invoices (" + ", ".join(f'"{{c}}" TEXT' for c in cols + ["status_canonical"]) + ")"
        )
        q = "INSERT INTO invoices VALUES (" + ",".join("?" for _ in cols) + ",?)"
        n = 0
        for row in reader:
            if not any((row.get(c) or "").strip() for c in cols):
                continue
            status = row.get("status") or ""
            values = [(row.get(c) or "").strip() for c in cols]
            conn.execute(q, values + [_map_status(status, maps)])
            n += 1
            if n >= 20000:
                break
    conn.commit()
    conn.close()
    return DB_PATH
'''


def _ask_py() -> str:
    return '''"""NL → plugin → SQL → execute. Model is plug-and-play (see pipeline/models/)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from generated.clean import DB_PATH, materialize
from generated.nlp_runtime import compile_question, selected_id

ROOT = Path(__file__).resolve().parent.parent


def validate_question(question: str) -> tuple[str, dict | None, int]:
    q = (question or "").strip()
    if not q:
        err = {
            "answer": None,
            "query": {"sql": ""},
            "assumptions": [],
            "model": selected_id(),
            "error": {"code": "empty_question", "message": "question is required"},
        }
        return "", err, 2
    return q, None, 0


def _safe_sql(sql: str) -> bool:
    s = (sql or "").strip().rstrip(";").casefold()
    if not s.startswith("select"):
        return False
    padded = f" {s} "
    for tok in (" insert ", " update ", " delete ", " drop ", " alter ", " attach ", ";"):
        if tok in padded or (tok == ";" and ";" in s):
            return False
    return True


def ask(question: str) -> dict:
    q, err, _code = validate_question(question)
    if err:
        return err
    if not DB_PATH.is_file():
        materialize()
    questions = []
    qp = ROOT / "questions.json"
    if qp.is_file():
        questions = json.loads(qp.read_text(encoding="utf-8")).get("questions") or []
    maps = {}
    mp = ROOT / "status_map.json"
    if mp.is_file():
        maps = json.loads(mp.read_text(encoding="utf-8"))
    columns = []
    conn = sqlite3.connect(DB_PATH)
    try:
        columns = [r[1] for r in conn.execute("PRAGMA table_info(invoices)").fetchall()]
    except sqlite3.Error:
        columns = []
    plan = compile_question(
        q,
        {
            "columns": columns,
            "status_map": maps,
            "briefing_questions": questions,
            "db_path": str(DB_PATH),
        },
    )
    if plan.get("error"):
        conn.close()
        return {
            "answer": None,
            "query": {"sql": plan.get("sql") or ""},
            "assumptions": plan.get("assumptions") or [],
            "model": plan.get("model") or selected_id(),
            "briefing_questions": questions,
            "error": plan["error"] if isinstance(plan["error"], dict) else {"code": "compile", "message": str(plan["error"])},
        }
    sql = (plan.get("sql") or "").strip()
    if not _safe_sql(sql):
        conn.close()
        return {
            "answer": None,
            "query": {"sql": sql},
            "assumptions": plan.get("assumptions") or [],
            "model": plan.get("model") or selected_id(),
            "error": {"code": "unsafe_sql", "message": "plugin sql must be a single SELECT"},
        }
    cur = conn.execute(sql)
    row = cur.fetchone()
    conn.close()
    value = row[0] if row is not None else None
    return {
        "answer": {"type": "number", "value": value},
        "query": {"language": "sqlite", "sql": sql},
        "assumptions": plan.get("assumptions") or [],
        "model": plan.get("model") or selected_id(),
        "briefing_questions": questions,
        "error": None,
    }
'''


def _eval_suite(questions: list[str]) -> dict:
    labeled = [{"id": f"G{i}", "question": q, "expect": {"outcome": "pass"}} for i, q in enumerate(questions[:6], 1)]
    labeled.extend(
        [
            {
                "id": "G-FAIL-SCHEMA",
                "question": "Which sales owner has the most refunded ARR?",
                "expect": {"outcome": "expected_fail", "error_codes": [ERR_UNSUPPORTED]},
            },
            {
                "id": "G-FAIL-DATE",
                "question": "What was recognized revenue from invoices issued on 5 March 2024?",
                "expect": {"outcome": "expected_fail", "error_codes": [ERR_AMBIGUOUS, ERR_UNSUPPORTED]},
            },
        ]
    )
    return {"cases": labeled}


def _eval_cases_py(has_nlp: bool) -> str:
    nlp_block = ""
    if has_nlp:
        nlp_block = '''
    from generated.ask import ask
    from generated.codes import DATE_FAIL_CODES, ERR_EMPTY_QUESTION, KIND_CLOUDNOVA, KIND_GENERIC, SCHEMA_FAIL_CODES
    import sqlite3
    from generated.clean import DB_PATH
    G1_USD = "29565429.39"
    G2_REGION = "APAC"
    G2_AVG = "6162.91"
    G2_N = 679
    G3_USD = "8200645.85"
    G4_ENT_PCT = "21.9"
    G4_ENT_CHURNED = 171
    G4_ENT_N = 780
    G4_STARTER_PCT = "18.8"
    G4_STARTER_CHURNED = 354
    G4_STARTER_N = 1882
    G5_ACCOUNTS = ["ACC-9893", "ACC-3142", "ACC-1214", "ACC-6728", "ACC-5719"]
    G5_CSAT_LE2 = [False, True, False, False, False]
    G6_COUNT = 903
    G6_EXPOSED = "26611016.45"
    PROVENANCE_N = {"g1": 888, "g3": 292, "g6": 903}
    G_CLOUDNOVA_N = 6
    Q_FAIL_SCHEMA = "What is the Salesforce opportunity stage revenue?"
    Q_FAIL_DATE = "What was recognized revenue from invoices issued on 5 March 2024?"
    kind = KIND_GENERIC
    try:
        conn = sqlite3.connect(DB_PATH)
        row = conn.execute("SELECT value FROM clean_meta WHERE key='kind'").fetchone()
        if row:
            kind = row[0]
        conn.close()
    except sqlite3.Error:
        pass
    GOLD = {
        "g1": lambda a: a.get("type") == "money_usd" and str(a.get("value")) == G1_USD,
        "g2": lambda a: (a.get("value") or {}).get("top_region") == G2_REGION
        and str((a.get("value") or {}).get("avg_mrr_usd")) == G2_AVG
        and (a.get("value") or {}).get("n_accounts") == G2_N,
        "g3": lambda a: a.get("type") == "money_usd" and str(a.get("value")) == G3_USD,
        "g4": lambda a: (
            str(((a.get("value") or {}).get("enterprise") or {}).get("pct_1dp")) == G4_ENT_PCT
            and ((a.get("value") or {}).get("enterprise") or {}).get("churned_n") == G4_ENT_CHURNED
            and ((a.get("value") or {}).get("enterprise") or {}).get("accounts_n") == G4_ENT_N
            and str(((a.get("value") or {}).get("starter") or {}).get("pct_1dp")) == G4_STARTER_PCT
            and ((a.get("value") or {}).get("starter") or {}).get("churned_n") == G4_STARTER_CHURNED
            and ((a.get("value") or {}).get("starter") or {}).get("accounts_n") == G4_STARTER_N
        ),
        "g5": lambda a: [r.get("account_id") for r in (a.get("value") or [])]
        == G5_ACCOUNTS
        and [bool(r.get("csat_le_2")) for r in (a.get("value") or [])]
        == G5_CSAT_LE2,
        "g6": lambda a: (a.get("value") or {}).get("count") == G6_COUNT
        and str((a.get("value") or {}).get("exposed_usd")) == G6_EXPOSED,
    }
    qs_path = ROOT / "questions.json"
    questions = []
    if qs_path.is_file():
        questions = json.loads(qs_path.read_text(encoding="utf-8")).get("questions") or []
    for i, q in enumerate(questions, 1):
        payload = ask(q)
        sql = (payload.get("query") or {}).get("sql")
        ok = payload.get("error") is None and bool(sql)
        intent = (payload.get("query") or {}).get("intent")
        detail = f"intent={intent}"
        graders_failed = []
        if kind == KIND_CLOUDNOVA and intent in GOLD:
            gold_ok = GOLD[intent](payload.get("answer") or {})
            if not gold_ok:
                graders_failed.append("g.answer_value")
            sql_l = (sql or "").casefold()
            need, forbid = {
                "g1": (["status", "paid", "2024"], ["refunded", "signup_date"]),
                "g2": (["mrr_usd"], ["/ 12", "/12", "/ 10", "/10"]),
                "g3": (["refunded"], ["pending", "failed", "void"]),
                "g4": (["churned"], []),
                "g5": (["recognized_usd"], []),
                "g6": (["pending", "failed"], ["void", "refunded"]),
            }.get(intent, ([], []))
            for tok in need:
                if tok.casefold() not in sql_l:
                    graders_failed.append(f"g.sql_predicates missing {tok}")
            for tok in forbid:
                if tok.casefold() in sql_l:
                    graders_failed.append(f"g.sql_predicates has {tok}")
            expect_n = PROVENANCE_N.get(intent)
            got_n = (payload.get("provenance") or {}).get("row_count")
            if expect_n is not None and got_n != expect_n:
                graders_failed.append(f"g.provenance row_count={got_n} expect={expect_n}")
            ok = ok and not graders_failed
            detail += f" gold={'ok' if gold_ok else 'MISS'} graders_failed={graders_failed or '-'}"
        label = f"G{i}" if kind == KIND_CLOUDNOVA and i <= G_CLOUDNOVA_N else f"Q{i}"
        print(f"{label} {'PASS' if ok else 'FAIL'} {detail}")
        if not ok:
            failed += 1
    refuse = ask(Q_FAIL_SCHEMA)
    rcode = (refuse.get("error") or {}).get("code")
    ok = (
        rcode in SCHEMA_FAIL_CODES
        and refuse.get("answer") is None
        and refuse.get("query") is None
    )
    print(f"G-FAIL-SCHEMA {'PASS' if ok else 'FAIL'} code={rcode}")
    if not ok:
        failed += 1
    dated = ask(Q_FAIL_DATE)
    dcode = (dated.get("error") or {}).get("code")
    ok = (
        dcode in DATE_FAIL_CODES
        and dated.get("answer") is None
        and dated.get("query") is None
    )
    print(f"G-FAIL-DATE {'PASS' if ok else 'FAIL'} code={dcode}")
    if not ok:
        failed += 1
    empty = ask("")
    ok = (empty.get("error") or {}).get("code") == ERR_EMPTY_QUESTION and empty.get("answer") is None
    print(f"E-EMPTY {'PASS' if ok else 'FAIL'} -")
    if not ok:
        failed += 1
'''
    return f'''"""Binary eval: clean validate first, then query cases if nlp."""

from __future__ import annotations

import json
from pathlib import Path

from generated.clean import materialize
from generated.validate_clean import run_validate

ROOT = Path(__file__).resolve().parent.parent


def run_eval() -> int:
    materialize()
    failed = run_validate(rematerialize=False)
    {nlp_block}
    return 0 if failed == 0 else 1
'''


def _cloudnova_ask_py() -> str:
    return '''"""Generated CloudNova ask — re-exports the pipeline query layer."""

from generated.ask import ask, validate_question

__all__ = ["ask", "validate_question"]
'''


def _cloudnova_cli_py() -> str:
    return '''"""Generated CloudNova CLI: python3 -m cloudnova ask | eval | clean."""

from __future__ import annotations

import argparse
import json
import sys

from cloudnova.ask import ask, validate_question
from generated.clean import materialize
from generated.eval_cases import run_eval


def _print_json(payload: dict) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cloudnova",
        description="Generated CloudNova product (from the harness, not a standalone tree).",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_ask = sub.add_parser("ask", help="Answer a stakeholder question as JSON.")
    p_ask.add_argument("question", nargs="*")
    sub.add_parser("eval", help="Run evals shipped in this generated pipeline.")
    sub.add_parser("clean", help="Materialize cleaned tables.")
    args = parser.parse_args(argv)
    if args.cmd == "clean":
        db = materialize()
        print(f"wrote {db}")
        return 0
    if args.cmd == "eval":
        return run_eval()
    if args.cmd == "ask":
        question = " ".join(args.question).strip()
        q, err, code = validate_question(question)
        if err:
            _print_json(err)
            return code
        payload = ask(q)
        _print_json(payload)
        return 0 if payload.get("error") is None else 1
    print("error: unknown command", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
'''
