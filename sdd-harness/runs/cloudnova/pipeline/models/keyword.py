"""Legacy keyword COUNT(*) plugin. Not the default. No network, no extra deps.

Replace by adding another file in this directory and selecting its id
(HARNESS_NLP_MODEL, nlp_model.json, or `harness tune --lever nlp-model`).
"""

from __future__ import annotations

UNKNOWN = ("salesforce", "sales owner", "arr ", " opportunity", "crm owner")
ERR_UNSUPPORTED_COLUMN = "unsupported_column"
COL_STATUS_CANONICAL = "status_canonical"
STATUS_PAID = "paid"
SQL_COUNT_INVOICES = "SELECT COUNT(*) FROM invoices"
SQL_COUNT_PAID = f"SELECT COUNT(*) FROM invoices WHERE {COL_STATUS_CANONICAL} = '{STATUS_PAID}'"


def compile_question(question: str, ctx: dict) -> dict:
    q = (question or "").strip()
    lower = q.casefold()
    if any(tok in lower for tok in UNKNOWN):
        return {
            "sql": "",
            "assumptions": ["unknown column — refuse"],
            "error": {"code": ERR_UNSUPPORTED_COLUMN, "message": "column not in cleaned schema"},
        }
    sql = SQL_COUNT_INVOICES
    assumptions = ["keyword model: default is row count"]
    if STATUS_PAID in lower:
        sql = SQL_COUNT_PAID
        assumptions = ["keyword model: paid → status_canonical = paid"]
    return {"sql": sql, "assumptions": assumptions, "error": None}
