"""Binary eval: clean validate first, then query cases if nlp."""

from __future__ import annotations

import json
from pathlib import Path

from generated.clean import materialize
from generated.validate_clean import run_validate

ROOT = Path(__file__).resolve().parent.parent


def run_eval() -> int:
    materialize()
    failed = run_validate(rematerialize=False)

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

    return 0 if failed == 0 else 1
