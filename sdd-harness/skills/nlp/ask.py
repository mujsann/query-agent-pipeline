"""NL → plugin SQL → execute on cleaned tables. Copied to generated/ask.py.

Invalid inputs are first-class: typed error, answer=null, query=null.
Never return a fake number.
"""

from __future__ import annotations

import json
import re
import sqlite3
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from pathlib import Path

from generated.clean import DB_PATH, materialize
from generated.codes import (
    CSAT_LE_MAX,
    ERR_EMPTY_QUESTION,
    ERR_EMPTY_SCHEMA,
    ERR_INVALID_SQL,
    ERR_UNSUPPORTED,
    ERR_UNSUPPORTED_COLUMN,
    EXIT_EMPTY_QUESTION,
    MONEY_QUANT,
    PERCENT_QUANT,
    PERCENT_SCALE,
    PLUGIN_ERROR_CODES,
    QUERY_LANGUAGE,
    UNIT_USD,
    ZERO,
)
from generated.nlp_runtime import compile_question, selected_id

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS_PATH = ROOT / "questions.json"
STATUS_MAP_PATH = ROOT / "status_map.json"

SHAPE_MONEY_SUM = "money_sum"
SHAPE_MONEY_SUM_NEG = "money_sum_neg"
SHAPE_REGION_AVG = "region_avg_mrr"
SHAPE_CHURN_PAIR = "churn_pair"
SHAPE_RANKING_CSAT = "ranking_csat"
SHAPE_STUCK = "stuck_money"
SHAPE_SCALAR = "scalar"
CHURN_PLANS = ("enterprise", "starter")
STATUS_PENDING = "pending"
STATUS_FAILED = "failed"

_SQL_WORDS = {
    "select", "from", "where", "and", "or", "not", "in", "is", "null", "as", "on",
    "join", "left", "right", "inner", "outer", "cross", "group", "by", "order",
    "limit", "offset", "asc", "desc", "cast", "real", "integer", "int", "text",
    "numeric", "decimal", "blob", "avg", "sum", "count", "min", "max", "case",
    "when", "then", "else", "end", "distinct", "like", "between", "exists",
    "true", "false", "union", "all", "having", "with", "values", "coalesce",
    "ifnull", "nullif", "abs", "round", "length", "lower", "upper", "substr",
    "trim", "replace", "typeof", "glob", "isnull", "notnull", "collate",
}
_WRITE = (
    " insert ", " update ", " delete ", " drop ", " alter ", " attach ",
    " detach ", " create ", " replace ", " pragma ", " vacuum ", " reindex ",
    " trigger ", " into ",
)
_TABLES = {"invoices", "accounts", "invoices_rejected"}


def validate_question(question: str) -> tuple[str, dict | None, int]:
    q = (question or "").strip()
    if not q:
        return "", _fail(ERR_EMPTY_QUESTION, "question is required"), EXIT_EMPTY_QUESTION
    return q, None, 0


def _fail(code: str, message: str, *, assumptions: list | None = None, extra: dict | None = None) -> dict:
    err: dict = {"code": code, "message": message}
    if extra:
        err.update(extra)
    return {
        "answer": None,
        "query": None,
        "assumptions": list(assumptions or []),
        "provenance": {},
        "warnings": [],
        "model": selected_id(),
        "error": err,
    }


def _safe_sql(sql: str) -> bool:
    s = (sql or "").strip().rstrip(";").casefold()
    if not s.startswith("select"):
        return False
    if ";" in s:
        return False
    padded = f" {s} "
    return not any(tok in padded for tok in _WRITE)


def _idents(sql: str) -> set[str]:
    stripped = re.sub(r"'[^']*'", " ", sql)
    stripped = re.sub(r'"[^"]*"', " ", stripped)
    return {m.group(0).casefold() for m in re.finditer(r"[A-Za-z_][A-Za-z0-9_]*", stripped)}


def _allowlisted(sql: str, columns: list[str]) -> str | None:
    allowed = {c.casefold() for c in columns} | _TABLES | _SQL_WORDS
    unknown = sorted(w for w in _idents(sql) if w not in allowed)
    if unknown:
        return unknown[0]
    return None


def _money(values: list) -> str:
    total = ZERO
    for v in values:
        if v is None or str(v) == "":
            continue
        try:
            total += Decimal(str(v))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError(f"non-numeric amount {v!r}") from exc
    return format(total.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP), "f")


def _present(shape: str, rows: list[tuple], sql: str) -> dict:
    if shape == SHAPE_MONEY_SUM:
        return {"type": "money_usd", "value": _money([r[0] for r in rows]), "unit": UNIT_USD}
    if shape == SHAPE_MONEY_SUM_NEG:
        total = ZERO
        for r in rows:
            if r[0] is None:
                continue
            total -= Decimal(str(r[0]))
        return {
            "type": "money_usd",
            "value": format(total.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP), "f"),
            "unit": UNIT_USD,
        }
    if shape == SHAPE_REGION_AVG:
        buckets: dict[str, list[Decimal]] = {}
        for region, mrr in rows:
            buckets.setdefault(region, []).append(Decimal(str(mrr)))
        avgs = {
            k: (sum(v) / Decimal(len(v))).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            for k, v in buckets.items()
            if v
        }
        top = max(avgs, key=lambda k: avgs[k]) if avgs else None
        return {
            "type": "ranking",
            "value": {
                "top_region": top,
                "avg_mrr_usd": format(avgs[top], "f") if top else None,
                "n_accounts": len(buckets.get(top or "", [])),
                "all_regions": {k: format(v, "f") for k, v in avgs.items()},
            },
            "unit": UNIT_USD,
        }
    if shape == SHAPE_CHURN_PAIR:
        out = {}
        for plan in CHURN_PLANS:
            subset = [r for r in rows if r[0] == plan]
            n = len(subset)
            c = sum(int(r[1]) for r in subset)
            pct = (
                (Decimal(c) / Decimal(n) * PERCENT_SCALE).quantize(PERCENT_QUANT, rounding=ROUND_HALF_UP)
                if n
                else ZERO
            )
            out[plan] = {"churned_n": c, "accounts_n": n, "pct_1dp": format(pct, "f")}
        return {"type": "percent", "value": out, "unit": "percent"}
    if shape == SHAPE_RANKING_CSAT:
        ranking = []
        for i, row in enumerate(rows, 1):
            if len(row) < 3:
                raise ValueError("ranking row missing account_id/revenue/csat")
            aid, tot, csat = row[0], row[1], row[2]
            score = None if csat is None else int(csat)
            ranking.append(
                {
                    "rank": i,
                    "account_id": aid,
                    "recognized_usd": _money([tot]),
                    "csat_score": score,
                    "csat_le_2": score is not None and score <= CSAT_LE_MAX,
                }
            )
        return {"type": "ranking", "value": ranking}
    if shape == SHAPE_STUCK:
        n = len(rows)
        pending = sum(1 for r in rows if r[0] == STATUS_PENDING)
        failed = sum(1 for r in rows if r[0] == STATUS_FAILED)
        return {
            "type": "number+money",
            "value": {
                "count": n,
                "pending_n": pending,
                "failed_n": failed,
                "exposed_usd": _money([r[1] for r in rows]),
            },
            "unit": UNIT_USD,
        }
    value = rows[0][0] if rows else None
    return {"type": "number", "value": value}


def _read_json(path: Path, key: str | None = None):
    if not path.is_file():
        return [] if key else {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return [] if key else {}
    if key:
        return data.get(key) or []
    return data if isinstance(data, dict) else {}


def ask(question: str) -> dict:
    try:
        return _ask(question)
    except Exception as exc:
        return _fail(ERR_INVALID_SQL, str(exc))


def _ask(question: str) -> dict:
    q, err, _code = validate_question(question)
    if err:
        return err
    if not DB_PATH.is_file():
        try:
            materialize()
        except Exception as exc:
            return _fail(ERR_EMPTY_SCHEMA, f"cleaned store missing: {exc}")
    if not DB_PATH.is_file():
        return _fail(ERR_EMPTY_SCHEMA, "cleaned store missing (run pipeline first)")

    questions = _read_json(QUESTIONS_PATH, "questions")
    maps = _read_json(STATUS_MAP_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        try:
            columns = [r[1] for r in conn.execute("PRAGMA table_info(invoices)").fetchall()]
            if not columns:
                return _fail(ERR_EMPTY_SCHEMA, "invoices table missing")
            try:
                columns += [r[1] for r in conn.execute("PRAGMA table_info(accounts)").fetchall()]
            except sqlite3.Error:
                pass
        except sqlite3.Error as exc:
            return _fail(ERR_EMPTY_SCHEMA, str(exc))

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
            raw = plan["error"]
            if not isinstance(raw, dict):
                raw = {"code": ERR_UNSUPPORTED, "message": str(raw)}
            code = str(raw.get("code") or ERR_UNSUPPORTED)
            if code in PLUGIN_ERROR_CODES:
                code = ERR_UNSUPPORTED if code == ERR_UNSUPPORTED_COLUMN else code
            return {
                "answer": None,
                "query": None,
                "assumptions": plan.get("assumptions") or [],
                "provenance": {},
                "warnings": [],
                "model": plan.get("model") or selected_id(),
                "briefing_questions": questions,
                "error": {"code": code, "message": str(raw.get("message") or "refused")},
            }

        sql = (plan.get("sql") or "").strip()
        if not _safe_sql(sql):
            return _fail(ERR_INVALID_SQL, "plugin sql must be a single SELECT")
        bad = _allowlisted(sql, columns)
        if bad:
            return _fail(
                ERR_UNSUPPORTED,
                f"column not in cleaned schema: {bad}",
                extra={"missing": [bad]},
            )
        try:
            rows = list(conn.execute(sql).fetchall())
        except sqlite3.Error as exc:
            return _fail(ERR_INVALID_SQL, str(exc))
        try:
            answer = _present(str(plan.get("shape") or SHAPE_SCALAR), rows, sql)
        except (ValueError, InvalidOperation, TypeError, IndexError) as exc:
            return _fail(ERR_INVALID_SQL, f"could not present sql result: {exc}")
        tables = sorted(_TABLES & _idents(sql))
        return {
            "answer": answer,
            "query": {
                "language": QUERY_LANGUAGE,
                "sql": sql,
                "intent": plan.get("intent"),
                "tables": tables,
            },
            "assumptions": plan.get("assumptions") or [],
            "provenance": {"row_count": len(rows)},
            "warnings": [],
            "model": plan.get("model") or selected_id(),
            "briefing_questions": questions,
            "error": None,
        }
    finally:
        conn.close()
