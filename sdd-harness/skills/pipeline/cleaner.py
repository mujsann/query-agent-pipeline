"""Deterministic ledger cleaner (stdlib). CloudNova CHECK-C-* when the CSV has the closed column world."""

from __future__ import annotations

import csv
import json
import os
import re
import sqlite3
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "clean.db"
SOURCE_PATH = ROOT / "source.json"
CSV_ENV_VARS = ("CLOUDNOVA_CSV", "GENERATED_CSV")
CSV_FILENAMES = ("cloudnova_invoices (1).csv", "cloudnova_invoices.csv")
UPLOADS_DIRNAME = "uploads"
EMAIL_AT_TOKEN = "_at_"
EMAIL_AT = "@"
ZERO = Decimal("0")
ONE = Decimal("1")
PERCENT_SCALE = Decimal("100")
FX_USD = ONE
FX_EUR = Decimal("1.08")
FX_GBP = Decimal("1.27")
FX = {"USD": FX_USD, "EUR": FX_EUR, "GBP": FX_GBP}
LIST_PRICE = {"starter": Decimal("49"), "pro": Decimal("99"), "enterprise": Decimal("299")}
RECOGNIZED_STATUSES = frozenset({"paid", "refunded"})
BILL_MONTHS = {"monthly": 1, "annual": 10}
MONTH_MIN, MONTH_MAX = 1, 12
DAY_MIN, DAY_MAX = 1, 31
NULLABLE = {"contact_email", "industry", "payment_method", "csat_score"}
REQUIRED = {
    "invoice_id",
    "account_id",
    "account_name",
    "region",
    "plan",
    "billing_cycle",
    "seats",
    "currency",
    "amount",
    "discount_pct",
    "status",
    "signup_date",
    "invoice_date",
    "churned",
    "support_tickets",
}
CLOUDNOVA_COLS = REQUIRED | {"contact_email", "industry", "payment_method", "csat_score"}
STATUS_PREC = {"refunded": 0, "void": 1, "failed": 2, "pending": 3, "paid": 4}
MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}

PLAN_MAP = {
    "starter": "starter",
    "start": "starter",
    "tier 1": "starter",
    "pro": "pro",
    "professional": "pro",
    "tier 2": "pro",
    "enterprise": "enterprise",
    "ent": "enterprise",
    "tier 3": "enterprise",
}
STATUS_MAP = {
    "paid": "paid",
    "complete": "paid",
    "completed": "paid",
    "success": "paid",
    "pending": "pending",
    "in_review": "pending",
    "awaiting": "pending",
    "failed": "failed",
    "declined": "failed",
    "error": "failed",
    "refunded": "refunded",
    "refund": "refunded",
    "charged_back": "refunded",
    "void": "void",
    "cancelled": "void",
    "canceled": "void",
}
CYCLE_MAP = {"monthly": "monthly", "annual": "annual", "annually": "annual", "yearly": "annual"}
PAY_MAP = {
    "credit_card": "credit_card",
    "credit card": "credit_card",
    "ach": "ach",
    "wire": "wire",
    "wire transfer": "wire",
    "invoice": "invoice",
}
CHURN_MAP = {
    "true": True,
    "yes": True,
    "1": True,
    "y": True,
    "false": False,
    "no": False,
    "0": False,
    "n": False,
}
REGIONS = {"NA", "EMEA", "APAC", "LATAM"}
CURRENCIES = {"USD", "EUR", "GBP"}

_ISO_DASH = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_ISO_SLASH = re.compile(r"^(\d{4})/(\d{2})/(\d{2})$")
_MON = re.compile(r"^([A-Za-z]{3})\s+(\d{1,2})\s+(\d{4})$")
_NUM_SLASH = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_NUM_DASH = re.compile(r"^(\d{1,2})-(\d{1,2})-(\d{4})$")


def materialize(csv_path: str | None = None) -> Path:
    src = _csv_path(csv_path)
    if not src.is_file():
        raise FileNotFoundError(f"CSV not found: {src}")
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.is_file():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys=ON")
    with src.open(newline="", encoding="utf-8-sig", errors="replace") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("CSV has no header")
        fields = [c for c in reader.fieldnames if c]
        rows = []
        for i, raw in enumerate(reader):
            rows.append((i, {k: (raw.get(k) or "") for k in fields}))
    if CLOUDNOVA_COLS <= set(fields):
        _clean_cloudnova(conn, rows)
    else:
        _clean_generic(conn, fields, rows)
    conn.commit()
    conn.close()
    return DB_PATH


def _existing_csv(path: Path) -> Path | None:
    try:
        resolved = path.expanduser().resolve()
    except OSError:
        return None
    return resolved if resolved.is_file() else None


def _csv_path(csv_path: str | None) -> Path:
    candidates: list[Path] = []
    if csv_path:
        candidates.append(Path(csv_path))
    for key in CSV_ENV_VARS:
        env = (os.environ.get(key) or "").strip()
        if env:
            candidates.append(Path(env))
    if SOURCE_PATH.is_file():
        try:
            data = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        listed = data.get("csv") or data.get("path")
        if listed:
            candidates.append(Path(listed))
    here = Path(__file__).resolve().parent
    for parent in (here, *here.parents):
        uploads = parent / UPLOADS_DIRNAME
        for name in CSV_FILENAMES:
            candidates.append(uploads / name)
    seen: set[Path] = set()
    for raw in candidates:
        path = raw if raw.is_absolute() else (ROOT / raw)
        if path in seen:
            continue
        seen.add(path)
        found = _existing_csv(path)
        if found:
            return found
    raise FileNotFoundError(
        "CSV not found. Place it at repo-root uploads/cloudnova_invoices.csv or set CLOUDNOVA_CSV."
    )


def _norm_key(s: str) -> str:
    return (s or "").strip().casefold()


def _parse_date(s: str) -> tuple[str, str, bool] | None:
    s = (s or "").strip()
    def _iso(y: int, month: int, day: int) -> str | None:
        if month < MONTH_MIN or month > MONTH_MAX or day < DAY_MIN or day > DAY_MAX:
            return None
        return f"{y:04d}-{month:02d}-{day:02d}"

    m = _ISO_DASH.match(s)
    if m:
        iso = _iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return (iso, "iso_dash", False) if iso else None
    m = _ISO_SLASH.match(s)
    if m:
        iso = _iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return (iso, "iso_slash", False) if iso else None
    m = _MON.match(s)
    if m:
        mon = MONTHS.get(m.group(1).casefold())
        if not mon:
            return None
        iso = _iso(int(m.group(3)), mon, int(m.group(2)))
        return (iso, "mon_d_yyyy", False) if iso else None
    m = _NUM_SLASH.match(s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        iso = _iso(y, a, b)
        if not iso:
            return None
        return iso, "slash_mdy", a <= MONTH_MAX and b <= MONTH_MAX
    m = _NUM_DASH.match(s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        iso = _iso(y, b, a)
        if not iso:
            return None
        return iso, "dash_dmy", a <= MONTH_MAX and b <= MONTH_MAX
    return None


def _parse_amount(raw: str, currency: str) -> Decimal | None:
    s = (raw or "").strip()
    if not s:
        return None
    if "(" in s and ")" in s:
        return None
    neg = "-" in s
    up = s.upper()
    if "$" in s or re.search(r"\bUSD\b", s, re.I):
        if currency != "USD":
            return None
    if "€" in s or re.search(r"\bEUR\b", s, re.I):
        if currency != "EUR":
            return None
    if "£" in s or re.search(r"\bGBP\b", s, re.I):
        if currency != "GBP":
            return None
    digits = re.sub(r"[^0-9.]", "", s)
    if not digits or digits.count(".") > 1 or digits == ".":
        return None
    val = Decimal(digits)
    return -val if neg else val


def _clean_cloudnova(conn: sqlite3.Connection, rows: list[tuple[int, dict]]) -> None:
    rejected: list[tuple] = []
    parsed: list[dict] = []
    for idx, raw in rows:
        rec, reason = _parse_cloudnova_row(idx, raw)
        if reason:
            rejected.append((raw.get("invoice_id") or "", idx, reason, json.dumps({k: v.strip() for k, v in raw.items()}, ensure_ascii=False)))
            continue
        parsed.append(rec)

    kept, extra_rej = _dedup(parsed)
    rejected.extend(extra_rej)

    _create_cloudnova_tables(conn)
    for r in kept:
        conn.execute(
            """INSERT INTO invoices VALUES (
            ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
            )""",
            _invoice_tuple(r),
        )
    for r in rejected:
        conn.execute(
            "INSERT INTO invoices_rejected (invoice_id, source_row_index, reason, raw_json) VALUES (?,?,?,?)",
            r,
        )
    _build_accounts(conn)
    conn.executemany(
        "INSERT INTO clean_meta(key, value) VALUES (?, ?)",
        [("kind", "cloudnova"), ("invoices", str(len(kept))), ("rejected", str(len(rejected)))],
    )


def _parse_cloudnova_row(idx: int, raw: dict) -> tuple[dict | None, str | None]:
    stripped = {k: (raw.get(k) or "").strip() for k in raw}
    for col in REQUIRED:
        if not stripped.get(col):
            return None, "unexpected_null"
    plan = PLAN_MAP.get(_norm_key(stripped["plan"]))
    if not plan:
        return None, "unmapped_plan"
    status = STATUS_MAP.get(_norm_key(stripped["status"]))
    if not status:
        return None, "unmapped_status"
    cycle = CYCLE_MAP.get(_norm_key(stripped["billing_cycle"]))
    if not cycle:
        return None, "unmapped_billing_cycle"
    region = stripped["region"]
    if region not in REGIONS:
        return None, "unmapped_region"
    currency = stripped["currency"]
    if currency not in CURRENCIES:
        return None, "unmapped_currency"
    pay_raw = stripped.get("payment_method") or ""
    if pay_raw == "":
        pay = None
    else:
        pay = PAY_MAP.get(_norm_key(pay_raw)) or PAY_MAP.get(_norm_key(pay_raw).replace(" ", "_"))
        if pay is None:
            return None, "unmapped_payment_method"
    churned = CHURN_MAP.get(_norm_key(stripped["churned"]))
    if churned is None:
        return None, "unmapped_churned"
    amount_local = _parse_amount(stripped["amount"], currency)
    if amount_local is None:
        return None, "amount_parse"
    signup = _parse_date(stripped["signup_date"])
    invoice = _parse_date(stripped["invoice_date"])
    if signup is None:
        return None, "date_parse"
    if invoice is None:
        return None, "date_parse"
    try:
        seats = int(stripped["seats"])
        discount = int(stripped["discount_pct"])
        tickets = int(stripped["support_tickets"])
    except ValueError:
        return None, "int_parse"
    csat_s = stripped.get("csat_score") or ""
    csat = int(csat_s) if csat_s else None
    email = stripped.get("contact_email") or ""
    if email:
        email = email.replace(EMAIL_AT_TOKEN, EMAIL_AT, 1)
    else:
        email = None
    industry = stripped.get("industry") or None
    bill_months = BILL_MONTHS.get(cycle, BILL_MONTHS["annual"])
    fx = FX[currency]
    amount_usd = amount_local / fx
    mrr = LIST_PRICE[plan] * seats * (ONE - Decimal(discount) / PERCENT_SCALE)
    rec_usd = amount_usd if status in RECOGNIZED_STATUSES else ZERO
    return {
        "invoice_id": stripped["invoice_id"],
        "account_id": stripped["account_id"],
        "account_name": stripped["account_name"],
        "contact_email": email,
        "region": region,
        "industry": industry,
        "plan": plan,
        "billing_cycle": cycle,
        "bill_months": bill_months,
        "seats": seats,
        "currency": currency,
        "amount_local": amount_local,
        "amount_usd": amount_usd,
        "discount_pct": discount,
        "status": status,
        "payment_method": pay,
        "signup_date": signup[0],
        "invoice_date": invoice[0],
        "signup_date_ambiguous": signup[2],
        "invoice_date_ambiguous": invoice[2],
        "churned": churned,
        "csat_score": csat,
        "support_tickets": tickets,
        "mrr_usd": mrr,
        "recognized_usd": rec_usd,
        "source_row_index": idx,
        "dirty_status": stripped["status"],
    }, None


def _dedup(parsed: list[dict]) -> tuple[list[dict], list[tuple]]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for rec in parsed:
        groups[rec["invoice_id"]].append(rec)
    kept: list[dict] = []
    rejected: list[tuple] = []
    for iid, members in groups.items():
        members.sort(key=lambda r: r["source_row_index"])
        if len(members) == 1:
            rec = dict(members[0])
            rec["dup_kind"] = "none"
            rec["status_conflict"] = False
            rec["status_variants"] = None
            rec["source_row_count"] = 1
            rec["source_row_indexes"] = [rec["source_row_index"]]
            kept.append(rec)
            continue
        compare_skip = {
            "status",
            "dirty_status",
            "source_row_index",
            "recognized_usd",
            "dup_kind",
            "status_conflict",
            "status_variants",
            "source_row_count",
            "source_row_indexes",
        }
        base = None
        non_status_disagree = False
        for m in members:
            snap = {k: v for k, v in m.items() if k not in compare_skip}
            if base is None:
                base = snap
            elif snap != base:
                non_status_disagree = True
                break
        if non_status_disagree:
            for m in members:
                rejected.append(
                    (
                        iid,
                        m["source_row_index"],
                        "near_dupe_non_status",
                        json.dumps({"invoice_id": iid}, ensure_ascii=False),
                    )
                )
            continue
        statuses = [m["status"] for m in members]
        dirty = {m.get("dirty_status") for m in members}
        uniq = sorted(set(statuses))
        indexes = [m["source_row_index"] for m in members]
        if len(uniq) == 1:
            rec = dict(members[0])
            rec["dup_kind"] = "full" if len(dirty) == 1 else "near_alias"
            rec["status_conflict"] = False
            rec["status_variants"] = None
            rec["source_row_count"] = len(members)
            rec["source_row_indexes"] = indexes
            rec["status"] = uniq[0]
            rec["recognized_usd"] = rec["amount_usd"] if rec["status"] in RECOGNIZED_STATUSES else ZERO
            kept.append(rec)
        else:
            winner = min(uniq, key=lambda s: STATUS_PREC[s])
            rec = dict(next(m for m in members if m["status"] == winner))
            rec["dup_kind"] = "near_conflict"
            rec["status_conflict"] = True
            rec["status_variants"] = json.dumps(uniq)
            rec["source_row_count"] = len(members)
            rec["source_row_indexes"] = indexes
            rec["status"] = winner
            rec["recognized_usd"] = rec["amount_usd"] if winner in RECOGNIZED_STATUSES else ZERO
            kept.append(rec)
    return kept, rejected


def _create_cloudnova_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DROP TABLE IF EXISTS invoices;
        DROP TABLE IF EXISTS invoices_rejected;
        DROP TABLE IF EXISTS accounts;
        DROP TABLE IF EXISTS clean_meta;
        CREATE TABLE invoices (
            invoice_id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL,
            account_name TEXT NOT NULL,
            contact_email TEXT,
            region TEXT NOT NULL,
            industry TEXT,
            plan TEXT NOT NULL,
            billing_cycle TEXT NOT NULL,
            bill_months INTEGER NOT NULL,
            seats INTEGER NOT NULL,
            currency TEXT NOT NULL,
            amount_local TEXT NOT NULL,
            amount_usd TEXT NOT NULL,
            discount_pct INTEGER NOT NULL,
            status TEXT NOT NULL,
            payment_method TEXT,
            signup_date TEXT NOT NULL,
            invoice_date TEXT NOT NULL,
            signup_date_ambiguous INTEGER NOT NULL,
            invoice_date_ambiguous INTEGER NOT NULL,
            churned INTEGER NOT NULL,
            csat_score INTEGER,
            support_tickets INTEGER NOT NULL,
            mrr_usd TEXT NOT NULL,
            recognized_usd TEXT NOT NULL,
            dup_kind TEXT NOT NULL,
            status_conflict INTEGER NOT NULL,
            status_variants TEXT,
            source_row_count INTEGER NOT NULL,
            source_row_indexes TEXT NOT NULL
        );
        CREATE TABLE invoices_rejected (
            invoice_id TEXT,
            source_row_index INTEGER,
            reason TEXT,
            raw_json TEXT
        );
        CREATE TABLE accounts (
            account_id TEXT PRIMARY KEY,
            account_name TEXT,
            name_variants TEXT,
            region TEXT,
            plan TEXT,
            churned INTEGER,
            csat_score INTEGER,
            mrr_usd TEXT,
            mrr_region TEXT,
            recognized_usd_total TEXT
        );
        CREATE TABLE clean_meta (key TEXT, value TEXT);
        """
    )


def _dec(d: Decimal) -> str:
    return format(d, "f")


def _invoice_tuple(r: dict) -> tuple:
    return (
        r["invoice_id"],
        r["account_id"],
        r["account_name"],
        r["contact_email"],
        r["region"],
        r["industry"],
        r["plan"],
        r["billing_cycle"],
        r["bill_months"],
        r["seats"],
        r["currency"],
        _dec(r["amount_local"]),
        _dec(r["amount_usd"]),
        r["discount_pct"],
        r["status"],
        r["payment_method"],
        r["signup_date"],
        r["invoice_date"],
        int(r["signup_date_ambiguous"]),
        int(r["invoice_date_ambiguous"]),
        int(r["churned"]),
        r["csat_score"],
        r["support_tickets"],
        _dec(r["mrr_usd"]),
        _dec(r["recognized_usd"]),
        r["dup_kind"],
        int(r["status_conflict"]),
        r["status_variants"],
        r["source_row_count"],
        json.dumps(r["source_row_indexes"]),
    )


def _build_accounts(conn: sqlite3.Connection) -> None:
    inv = list(
        conn.execute(
            "SELECT invoice_id, account_id, account_name, region, plan, churned, csat_score, "
            "mrr_usd, status, invoice_date, recognized_usd FROM invoices"
        )
    )
    by: dict[str, list] = defaultdict(list)
    for row in inv:
        by[row[1]].append(row)
    for aid, rows in by.items():
        rows.sort(key=lambda r: (r[9], r[0]))  # invoice_date, invoice_id
        latest = rows[-1]
        names = sorted({r[2] for r in rows})
        paid = [r for r in rows if r[8] == "paid"]
        paid.sort(key=lambda r: (r[9], r[0]))
        mrr = paid[-1][7] if paid else None
        mrr_region = paid[-1][3] if paid else None
        total = sum(Decimal(r[10]) for r in rows)
        conn.execute(
            "INSERT INTO accounts VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                aid,
                latest[2],
                json.dumps(names, ensure_ascii=False),
                latest[3],
                latest[4],
                latest[5],
                latest[6],
                mrr,
                mrr_region,
                _dec(total),
            ),
        )


def _clean_generic(conn: sqlite3.Connection, fields: list[str], rows: list[tuple[int, dict]]) -> None:
    extra = ["status_canonical"]
    if "amount" in fields:
        extra.append("amount_local")
    cols = list(fields) + extra
    conn.execute("DROP TABLE IF EXISTS invoices")
    conn.execute("DROP TABLE IF EXISTS clean_meta")
    conn.execute(
        "CREATE TABLE invoices (" + ", ".join(f'"{c}" TEXT' for c in cols) + ")"
    )
    conn.execute("CREATE TABLE clean_meta (key TEXT, value TEXT)")
    q = "INSERT INTO invoices VALUES (" + ",".join("?" for _ in cols) + ")"
    for _idx, raw in rows:
        stripped = {k: (raw.get(k) or "").strip() for k in fields}
        if "contact_email" in stripped and stripped["contact_email"]:
            stripped["contact_email"] = stripped["contact_email"].replace(EMAIL_AT_TOKEN, EMAIL_AT, 1)
        status = STATUS_MAP.get(_norm_key(stripped.get("status") or ""), stripped.get("status") or "")
        values = [stripped.get(c) or "" for c in fields] + [status]
        if "amount" in fields:
            cur = stripped.get("currency") or ""
            parsed = _parse_amount(stripped.get("amount") or "", cur) if cur in CURRENCIES else _parse_amount_loose(stripped.get("amount") or "")
            values.append(_dec(parsed) if parsed is not None else "")
        conn.execute(q, values)
    conn.execute("INSERT INTO clean_meta(key, value) VALUES ('kind','generic')")


def _parse_amount_loose(raw: str) -> Decimal | None:
    s = (raw or "").strip()
    if not s:
        return None
    neg = "-" in s
    digits = re.sub(r"[^0-9.]", "", s)
    if not digits or digits.count(".") > 1:
        return None
    val = Decimal(digits)
    return -val if neg else val
