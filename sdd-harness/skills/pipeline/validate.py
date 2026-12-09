"""Validate cleaned tables. Binary C-* lines. Copied to generated/validate_clean.py."""

from __future__ import annotations

import sqlite3
from decimal import Decimal, ROUND_HALF_UP

from generated.clean import DB_PATH, materialize

CANON_STATUS = {"paid", "pending", "failed", "refunded", "void"}
CANON_PLAN = {"starter", "pro", "enterprise"}
KIND_CLOUDNOVA = "cloudnova"
KIND_GENERIC = "generic"
KIND_UNKNOWN = "unknown"
MONEY_QUANT = Decimal("0.01")
FX_EUR = Decimal("1.08")
FX_TOLERANCE = Decimal("0.02")
EXPECT_STATUS = {"paid": 3417, "pending": 505, "failed": 398, "void": 388, "refunded": 292}
EXPECT_INVOICES = 5000
EXPECT_ACCOUNTS = 3815
EXPECT_MRR_AVG = {
    "APAC": Decimal("6162.91"),
    "EMEA": Decimal("5714.60"),
    "NA": Decimal("5599.91"),
    "LATAM": Decimal("5183.19"),
}
REGION_APAC = "APAC"
SAMPLE_SLASH_DATE = "01/05/2024"
SAMPLE_SLASH_ISO = "2024-01-05"
SAMPLE_DASH_DATE = "22-11-2025"
SAMPLE_DASH_ISO = "2025-11-22"
SAMPLE_AMT_USD_RAW = "$-4,900.00"
SAMPLE_AMT_USD = Decimal("-4900.00")
SAMPLE_AMT_GBP_RAW = "31432"
SAMPLE_AMT_GBP = Decimal("31432")
DUP_KEEP_ID = "INV-104263"
DUP_CONFLICT_ID = "INV-102076"
DUP_CONFLICT_STATUS = "refunded"
MRR_STARTER_SEATS = 10
MRR_STARTER_DISCOUNT = 0
MRR_STARTER_USD = 490
CURRENCY_EUR = "EUR"
CURRENCY_USD = "USD"
CURRENCY_GBP = "GBP"
STATUS_PAID = "paid"


def run_validate(*, rematerialize: bool = False) -> int:
    if rematerialize or not DB_PATH.is_file():
        materialize()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    failed = 0
    kind = _meta(conn, "kind") or KIND_UNKNOWN
    print(f"C-KIND {'PASS' if kind in {KIND_CLOUDNOVA, KIND_GENERIC} else 'FAIL'} kind={kind}")
    if kind not in {KIND_CLOUDNOVA, KIND_GENERIC}:
        failed += 1

    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "invoices" not in tables:
        print("C-TABLES FAIL missing invoices")
        conn.close()
        return 1
    n = conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0]
    if n <= 0:
        print("C-NONEMPTY FAIL invoices=0")
        failed += 1
    else:
        print(f"C-NONEMPTY PASS invoices={n}")

    cols = {r[1] for r in conn.execute("PRAGMA table_info(invoices)")}

    if kind == KIND_GENERIC:
        conn.close()
        return 0 if failed == 0 else 1

    def _row(cid: str, ok: bool, detail: str) -> None:
        nonlocal failed
        print(f"{cid} {'PASS' if ok else 'FAIL'} {detail}")
        if not ok:
            failed += 1

    _row("C-DEDUP", n == EXPECT_INVOICES, f"invoices={n} expect={EXPECT_INVOICES}")
    counts = {
        r["status"]: r["c"]
        for r in conn.execute("SELECT status, COUNT(*) AS c FROM invoices GROUP BY status")
    }
    _row("C-STATUS", counts == EXPECT_STATUS, f"got={counts} expect={EXPECT_STATUS}")
    dirty_status = conn.execute(
        f"SELECT COUNT(*) FROM invoices WHERE status NOT IN ({','.join('?' for _ in CANON_STATUS)})",
        tuple(CANON_STATUS),
    ).fetchone()[0]
    _row("C-CANON-STATUS", dirty_status == 0, f"noncanonical_status={dirty_status}")
    if "plan" in cols:
        dirty_plan = conn.execute(
            f"SELECT COUNT(*) FROM invoices WHERE plan NOT IN ({','.join('?' for _ in CANON_PLAN)})",
            tuple(CANON_PLAN),
        ).fetchone()[0]
        _row("C-CANON-PLAN", dirty_plan == 0, f"noncanonical_plan={dirty_plan}")
    _row("C-AMOUNT-USD", "amount_usd" in cols, "column amount_usd")
    if "amount_usd" in cols:
        neg_paid = conn.execute(
            "SELECT COUNT(*) FROM invoices WHERE status=? AND CAST(amount_usd AS REAL) < 0",
            (STATUS_PAID,),
        ).fetchone()[0]
        _row("C-PAID-NEG", neg_paid == 0, f"paid_negative={neg_paid}")
    if "invoice_date" in cols:
        bad_dates = conn.execute(
            "SELECT COUNT(*) FROM invoices WHERE invoice_date NOT GLOB '????-??-??'"
        ).fetchone()[0]
        _row("C-ISO-DATES", bad_dates == 0, f"non_iso_invoice_date={bad_dates}")
    acct_n = 0
    if "accounts" in tables:
        acct_n = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        _row("C-ACCOUNTS", acct_n == EXPECT_ACCOUNTS, f"accounts={acct_n} expect={EXPECT_ACCOUNTS}")
        buckets: dict[str, list[Decimal]] = {}
        for r in conn.execute(
            "SELECT mrr_region AS region, mrr_usd FROM accounts WHERE mrr_usd IS NOT NULL"
        ):
            buckets.setdefault(r["region"], []).append(Decimal(r["mrr_usd"]))
        avgs = {
            k: (sum(v) / Decimal(len(v))).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            for k, v in buckets.items()
        }
        ok_mrr = all(avgs.get(k) == v for k, v in EXPECT_MRR_AVG.items()) and (
            max(avgs, key=lambda k: avgs[k]) == REGION_APAC if avgs else False
        )
        _row("C-MRR-REGION", ok_mrr, f"avg={ {k: str(v) for k, v in avgs.items()} }")
    rej = 0
    if "invoices_rejected" in tables:
        rej = conn.execute("SELECT COUNT(*) FROM invoices_rejected").fetchone()[0]
    _row("C-REJECTED", rej == 0, f"rejected={rej}")
    _row("C-ROWS", n == EXPECT_INVOICES, f"invoices={n} expect={EXPECT_INVOICES}")
    from generated.clean import PLAN_MAP, STATUS_MAP, _parse_amount, _parse_date

    _row("C-MAP-PLAN", PLAN_MAP.get("tier 1") == "starter" and PLAN_MAP.get("professional") == "pro" and PLAN_MAP.get("ent") == "enterprise", "tier1/professional/ent")
    _row(
        "C-MAP-STATUS",
        STATUS_MAP.get("success") == "paid"
        and STATUS_MAP.get("in_review") == "pending"
        and STATUS_MAP.get("charged_back") == "refunded"
        and STATUS_MAP.get("canceled") == "void"
        and STATUS_MAP.get("cancelled") == "void",
        "success/in_review/charged_back/canceled",
    )
    slash = _parse_date(SAMPLE_SLASH_DATE)
    dash = _parse_date(SAMPLE_DASH_DATE)
    _row("C-DATE-SLASH", bool(slash) and slash[0] == SAMPLE_SLASH_ISO and slash[2] is True, f"got={slash}")
    _row("C-DATE-DASH", bool(dash) and dash[0] == SAMPLE_DASH_ISO and dash[2] is False, f"got={dash}")
    amt = _parse_amount(SAMPLE_AMT_USD_RAW, CURRENCY_USD)
    gbp = _parse_amount(SAMPLE_AMT_GBP_RAW, CURRENCY_GBP)
    _row("C-AMT", amt == SAMPLE_AMT_USD and gbp == SAMPLE_AMT_GBP, f"usd={amt} gbp={gbp}")
    eur = conn.execute(
        "SELECT amount_local, amount_usd FROM invoices WHERE currency=? AND amount_local IS NOT NULL LIMIT 1",
        (CURRENCY_EUR,),
    ).fetchone()
    fx_ok = False
    if eur is not None:
        local = Decimal(str(eur["amount_local"]))
        usd = Decimal(str(eur["amount_usd"]))
        fx_ok = abs(usd - (local / FX_EUR)) < FX_TOLERANCE
    _row("C-FX", fx_ok, "amount_usd = amount_local/1.08 for EUR sample")
    dup_n = conn.execute("SELECT COUNT(*) FROM invoices WHERE invoice_id=?", (DUP_KEEP_ID,)).fetchone()[0]
    conflict = conn.execute(
        "SELECT status, dup_kind FROM invoices WHERE invoice_id=?",
        (DUP_CONFLICT_ID,),
    ).fetchone()
    _row(
        "C-DUP",
        dup_n == 1 and conflict is not None and conflict["status"] == DUP_CONFLICT_STATUS,
        f"{DUP_KEEP_ID} n={dup_n} {DUP_CONFLICT_ID}={None if conflict is None else dict(conflict)}",
    )
    mrr = conn.execute(
        """SELECT COUNT(*) FROM invoices
           WHERE plan='starter' AND CAST(seats AS INTEGER)=? AND CAST(discount_pct AS INTEGER)=?
             AND CAST(mrr_usd AS REAL)=?""",
        (MRR_STARTER_SEATS, MRR_STARTER_DISCOUNT, MRR_STARTER_USD),
    ).fetchone()[0]
    _row("C-MRR", mrr > 0, f"starter/{MRR_STARTER_SEATS}/{MRR_STARTER_DISCOUNT}% mrr={MRR_STARTER_USD} rows={mrr}")
    conn.close()
    return 0 if failed == 0 else 1


def _meta(conn: sqlite3.Connection, key: str) -> str | None:
    try:
        row = conn.execute("SELECT value FROM clean_meta WHERE key=?", (key,)).fetchone()
    except sqlite3.Error:
        return None
    return None if row is None else str(row[0])
