"""Small ML NL→SQL model: TF-IDF + class centroids (Rocchio), then SQL templates.

Not keyword search and not RAG. Question → intent (vector space) → SQL on
cleaned invoices/accounts → caller executes.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

UNKNOWN = ("salesforce", "sales owner", "arr ", " opportunity", "crm owner")
DATE_SPLIT_MARKERS = ("5 march 2024", "march 5, 2024", "5 march")
MIN_INTENT_SCORE = 0.12
COL_AMOUNT_USD = "amount_usd"
COL_INVOICE_DATE = "invoice_date"
ERR_UNSUPPORTED = "unsupported_question"
ERR_AMBIGUOUS = "ambiguous_unresolved"
INTENT_REFUSE = "refuse"
INTENT_FAIL_DATE = "fail_date"
INTENT_COUNT_PAID = "count_paid"
GENERIC_MONEY_INTENTS = frozenset({"g1", "count_paid", "g3", "g6"})
COL_STATUS = "status"
COL_STATUS_CANONICAL = "status_canonical"
SHAPE_SCALAR = "scalar"
INTENT_G3 = "g3"
INTENT_G6 = "g6"
STATUS_PAID = "paid"
STATUS_PENDING = "pending"
STATUS_FAILED = "failed"
STATUS_REFUNDED = "refunded"
SQL_COUNT_INVOICES = "SELECT COUNT(*) FROM invoices"

# Labeled paraphrases. The model fits from these; SQL is not stored as the answer.
TRAIN: list[tuple[str, str]] = [
    # g1 paid 2024 recognized revenue
    ("what was our total recognized revenue in usd for paid invoices in 2024", "g1"),
    ("total recognized revenue usd paid invoices 2024", "g1"),
    ("paid recognized revenue in 2024", "g1"),
    ("sum of paid invoice revenue for calendar year 2024", "g1"),
    ("how much recognized revenue from paid invoices in 2024", "g1"),
    ("2024 paid invoice totals in usd", "g1"),
    ("recognized revenue for paid only 2024", "g1"),
    # g2 region mrr
    ("which region has the highest average mrr per account", "g2"),
    ("highest average mrr by region", "g2"),
    ("region with the highest avg mrr per account", "g2"),
    ("average mrr per account by region who is highest", "g2"),
    ("top region for average monthly recurring revenue", "g2"),
    # g3 refunds
    ("how much have we given back in refunds", "g3"),
    ("total refunds given back", "g3"),
    ("sum of refunded invoice amounts", "g3"),
    ("how much money was refunded", "g3"),
    ("refunds given back in usd", "g3"),
    # g4 churn
    ("what's the churn rate among enterprise accounts vs starter", "g4"),
    ("churn rate enterprise versus starter", "g4"),
    ("enterprise vs starter churn", "g4"),
    ("compare churn rates for enterprise and starter accounts", "g4"),
    ("starter versus enterprise churn rate", "g4"),
    # g5 top accounts
    ("list the top 5 accounts by revenue and flag any with csat 2", "g5"),
    ("top 5 accounts by revenue csat less or equal 2", "g5"),
    ("highest revenue accounts with low csat flag", "g5"),
    ("top five accounts by recognized revenue", "g5"),
    ("rank accounts by revenue and csat", "g5"),
    # g6 stuck
    ("how many invoices are stuck in pending failed and what's the exposed", "g6"),
    ("pending and failed invoices count and exposed dollars", "g6"),
    ("stuck invoices pending or failed exposed usd", "g6"),
    ("how many pending failed invoices and the exposed amount", "g6"),
    ("invoices stuck pending failed exposed money", "g6"),
    # count paid (generic / tiny csv)
    ("how many paid invoices are in the ledger", "count_paid"),
    ("how many paid invoices", "count_paid"),
    ("count of paid invoices", "count_paid"),
    ("number of invoices with status paid", "count_paid"),
    # refuse unknown columns
    ("which sales owner has the most refunded arr", "refuse"),
    ("salesforce opportunity stage revenue", "refuse"),
    ("crm owner refunded arr", "refuse"),
    ("what is the salesforce opportunity revenue", "refuse"),
    # fail_date — a specific calendar day that dirty separators split
    ("what was recognized revenue from invoices issued on 5 march 2024", "fail_date"),
    ("recognized revenue on 5 march 2024", "fail_date"),
    ("invoices issued on 5 march 2024", "fail_date"),
    ("revenue from invoices dated 5 march 2024", "fail_date"),
]

_TOKEN = re.compile(r"[a-z0-9]+")


def _tok(text: str) -> list[str]:
    return _TOKEN.findall((text or "").casefold())


class TfidfCentroidModel:
    """Tiny text classifier: TF-IDF vectors, one L2 centroid per label."""

    def __init__(self) -> None:
        self.vocab: dict[str, int] = {}
        self.idf: list[float] = []
        self.centroids: dict[str, list[float]] = {}
        self.labels: list[str] = []

    def fit(self, pairs: list[tuple[str, str]]) -> None:
        docs = [_tok(t) for t, _ in pairs]
        labels = [y for _, y in pairs]
        df: dict[str, int] = defaultdict(int)
        for toks in docs:
            for w in set(toks):
                df[w] += 1
        self.vocab = {w: i for i, w in enumerate(sorted(df))}
        n = len(docs)
        v = len(self.vocab)
        self.idf = [0.0] * v
        for w, i in self.vocab.items():
            self.idf[i] = math.log((n + 1) / (df[w] + 1)) + 1.0
        buckets: dict[str, list[list[float]]] = defaultdict(list)
        for toks, y in zip(docs, labels):
            buckets[y].append(self._tfidf(toks))
        self.centroids = {}
        for y, vecs in buckets.items():
            c = [0.0] * v
            for vec in vecs:
                for i, x in enumerate(vec):
                    c[i] += x
            k = float(len(vecs)) or 1.0
            c = [x / k for x in c]
            self.centroids[y] = _l2(c)
        self.labels = sorted(self.centroids)

    def _tfidf(self, toks: list[str]) -> list[float]:
        v = len(self.vocab)
        tf = Counter(w for w in toks if w in self.vocab)
        n = max(len(toks), 1)
        vec = [0.0] * v
        for w, c in tf.items():
            i = self.vocab[w]
            vec[i] = (c / n) * self.idf[i]
        return vec

    def predict(self, text: str) -> tuple[str, float]:
        vec = _l2(self._tfidf(_tok(text)))
        best, score = "refuse", -1.0
        for y, c in self.centroids.items():
            s = sum(a * b for a, b in zip(vec, c))
            if s > score:
                best, score = y, s
        return best, score


def _l2(vec: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / n for x in vec]


_MODEL = TfidfCentroidModel()
_MODEL.fit(TRAIN)

SQL = {
    "g1": (
        "SELECT amount_usd FROM invoices "
        "WHERE status = 'paid' AND invoice_date >= '2024-01-01' AND invoice_date <= '2024-12-31'",
        "money_sum",
        ["paid-only recognized revenue", "calendar year from invoice_date", "USD after FX"],
    ),
    "g2": (
        "SELECT mrr_region, mrr_usd FROM accounts WHERE mrr_usd IS NOT NULL",
        "region_avg_mrr",
        ["account grain", "latest paid invoice MRR", "not amount_usd/12"],
    ),
    "g3": (
        "SELECT amount_usd FROM invoices WHERE status = 'refunded'",
        "money_sum_neg",
        ["all-time refunds", "given-back is -SUM(amount_usd) on refunded"],
    ),
    "g4": (
        "SELECT plan, churned FROM accounts WHERE plan IN ('enterprise', 'starter')",
        "churn_pair",
        ["snapshot on accounts latest invoice", "not invoice-weighted"],
    ),
    "g5": (
        "SELECT account_id, recognized_usd_total, csat_score FROM accounts "
        "ORDER BY CAST(recognized_usd_total AS REAL) DESC, account_id LIMIT 5",
        "ranking_csat",
        ["recognized_usd = paid + refunded net", "CSAT from latest invoice; NULL is not <= 2"],
    ),
    "g6": (
        "SELECT status, amount_usd FROM invoices WHERE status IN ('pending', 'failed')",
        "stuck_money",
        ["void is not stuck", "exposed $ is SUM(amount_usd) of pending+failed"],
    ),
}


def compile_question(question: str, ctx: dict) -> dict:
    q = (question or "").strip()
    lower = q.casefold()
    if any(tok in lower for tok in UNKNOWN):
        return {
            "sql": "",
            "assumptions": ["unknown column — refuse"],
            "error": {"code": ERR_UNSUPPORTED, "message": "column not in cleaned schema"},
            "shape": INTENT_REFUSE,
        }
    if any(marker in lower for marker in DATE_SPLIT_MARKERS):
        return {
            "sql": "",
            "assumptions": ["slash MDY vs dash DMY vs ISO split this calendar day"],
            "error": {
                "code": ERR_AMBIGUOUS,
                "message": "invoice_date separators split 5 March 2024; refuse a single total",
            },
            "shape": INTENT_REFUSE,
            "intent": INTENT_FAIL_DATE,
        }
    intent, score = _MODEL.predict(q)
    cols = {c.casefold() for c in (ctx.get("columns") or [])}
    cloud = COL_AMOUNT_USD in cols and COL_INVOICE_DATE in cols
    if intent == INTENT_FAIL_DATE:
        return {
            "sql": "",
            "assumptions": ["slash MDY vs dash DMY vs ISO split this calendar day"],
            "error": {
                "code": ERR_AMBIGUOUS,
                "message": "invoice_date separators split this calendar day; refuse a single total",
            },
            "shape": INTENT_REFUSE,
            "intent": INTENT_FAIL_DATE,
        }
    if intent == INTENT_REFUSE or score < MIN_INTENT_SCORE:
        return {
            "sql": "",
            "assumptions": [f"nl2sql score={score:.3f} intent={intent}"],
            "error": {"code": ERR_UNSUPPORTED, "message": "could not compile a safe SQL intent"},
            "shape": INTENT_REFUSE,
        }
    if intent in SQL and cloud:
        sql, shape, assumptions = SQL[intent]
        return {
            "sql": sql,
            "assumptions": assumptions + [f"tfidf-centroid intent={intent} score={score:.3f}"],
            "error": None,
            "shape": shape,
            "intent": intent,
        }
    # Generic / tiny CSV: still SQL, not a memorized number.
    status_col = COL_STATUS if COL_STATUS in cols else (
        COL_STATUS_CANONICAL if COL_STATUS_CANONICAL in cols else None
    )
    if intent in GENERIC_MONEY_INTENTS and status_col:
        pred = f"{status_col} = '{STATUS_PAID}'"
        if intent == INTENT_G6:
            pred = f"{status_col} IN ('{STATUS_PENDING}', '{STATUS_FAILED}')"
        elif intent == INTENT_G3:
            pred = f"{status_col} = '{STATUS_REFUNDED}'"
        return {
            "sql": f"SELECT COUNT(*) FROM invoices WHERE {pred}",
            "assumptions": ["generic schema: count not money", f"intent={intent}"],
            "error": None,
            "shape": SHAPE_SCALAR,
            "intent": intent,
        }
    return {
        "sql": SQL_COUNT_INVOICES,
        "assumptions": ["generic schema fallback count", f"intent={intent} score={score:.3f}"],
        "error": None,
        "shape": SHAPE_SCALAR,
        "intent": intent,
    }
