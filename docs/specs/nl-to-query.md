# Track B — Natural-language question → query contract

This spec is the contract between a stakeholder question and the **cleaned** tables in `cleaning-and-model.md`. It is not a license to RAG over raw CSV rows or to invent columns.

An implementer who violates a **CHECK-Q-*** item fails this spec.

---

## 1. What the system is

A question-answering layer over `invoices` and `accounts` (and, when needed, `invoices_rejected`).

**Required architecture:** NL → **structured query** → **execute** against the cleaned store → **typed answer**. Vector search over invoice text is **not** allowed for totals, rates, rankings, or filters on the model. Those stakeholder questions are aggregations; retrieval is the wrong tool.

The NL parser **may** be an LLM. The cleaner **must not** be. The executed query **must** be valid against the closed schema in §3.

---

## 2. Required outputs (every successful ask)

Every successful response (CLI or `POST /ask`) **must** include all of the following keys. Extra keys are allowed; missing keys fail CHECK-Q-01.

```json
{
  "answer": { "type": "money_usd | number | percent | ranking | list | text", "value": "...", "unit": "USD | invoices | accounts | percent | null" },
  "query": { "language": "sqlite", "sql": "SELECT ...", "tables": ["invoices"] },
  "assumptions": [ "status = paid (recognized, paid-only)", "calendar year from invoice_date" ],
  "provenance": { },
  "warnings": [ ],
  "error": null
}
```

| Field | Rule |
|-------|------|
| `answer.type` | Closed set above. Money uses `money_usd`. |
| `answer.value` | For `money_usd`: string or number with **exactly 2 decimal places**, half-up from the full-precision sum (see cleaning spec §5.2). For `percent`: one decimal place, half-up, e.g. `21.9`. For `ranking`: array of objects. |
| `query.sql` | The **executed** statement, not a paraphrase. Must run as-is against the cleaned store and reproduce `answer.value` (CHECK-Q-02). |
| `query.tables` | Subset of `{invoices, accounts, invoices_rejected}`. |
| `assumptions` | Human-readable list of spec rules that affected interpretation (status class, FX, snapshot grain, paid-only vs net of refunds). Minimum one item for metric questions. |
| `provenance` | §5. |
| `warnings` | Must include a warning when the result set includes any `invoice_date_ambiguous=TRUE` **and** the question filters or groups by month/day (not required for year-only filters). Must warn when `status_conflict=TRUE` rows are in the metric. |
| `error` | `null` on success. On failure use the object in §6 instead of faking an answer. |

**CHECK-Q-01.** Successful responses have `answer`, `query.sql`, `assumptions`, `provenance`, `error=null`.

**CHECK-Q-02.** Re-executing `query.sql` on the cleaned store yields a result that rounds to `answer.value` under the same type rules. If they diverge, the system fails (the model must not “correct” the SQL in prose).

---

## 3. Closed query schema (allowlist)

The generator may use only these relation and column names. **No raw CSV column names** (`amount` as string, dirty `status`, etc.).

**`invoices`** — columns exactly as `cleaning-and-model.md` §7.1.

**`accounts`** — at least:

`account_id, account_name, name_variants, region, plan, churned, csat_score, mrr_usd, mrr_region, recognized_usd_total`

**`invoices_rejected`** — `invoice_id, source_row_index, reason, raw_json`

SQL dialect for the contract: **SQLite 3** (portable, file-backed). Implementations may use DuckDB/Postgres internally only if they still **emit** SQLite-executable SQL against views with these names **or** they set `query.language` to that engine **and** the eval runner uses the same engine. Default and eval goldens assume SQLite.

Forbidden in emitted SQL (CHECK-Q-03):

- Identifiers not in the allowlist (e.g. `sales_owner`, `arr`, `nrr`, `ae`, `tax`, `raw_amount`)
- `SELECT *` without a documented exception (allowed only for debug endpoints, not `/ask`)
- File I/O, pragmas that mutate, `ATTACH`, or writes (`INSERT`/`UPDATE`/`DELETE`/`DROP`)
- Comments that instruct the runner to ignore filters

**CHECK-Q-03.** Schema validator rejects unknown columns/tables before execute. A question that requires an unknown column takes the §6 `unsupported_question` path — it does not execute a guessed query.

---

## 4. Interpretation contract (NL → metric)

The parser must apply these bindings. If the question is explicit, the explicit wording wins (e.g. “paid invoices” ≠ “recognized including refunds”).

| Stakeholder language | Binding |
|----------------------|---------|
| recognized revenue / revenue | `SUM(recognized_usd)` (paid + refunded net) |
| paid invoices / paid revenue | `SUM(amount_usd) WHERE status = 'paid'` |
| refunds / given back | `SUM(-amount_usd) WHERE status = 'refunded'` (positive number) |
| MRR | `mrr_usd` as defined in the cleaning spec; **not** `amount_usd/12` |
| average MRR per account (by region) | `AVG(accounts.mrr_usd)` grouped by `accounts.mrr_region`, excluding `mrr_usd IS NULL` |
| churn / churned | `accounts.churned` (latest-invoice snapshot), not `invoices.churned` aggregated as a mean of invoices |
| Enterprise vs Starter | `accounts.plan` snapshot |
| region | `invoices.region` for invoice metrics; `mrr_region` for account-MRR metrics |
| 2024 / a calendar year | `invoice_date` year, **not** `signup_date` |
| stuck / exposed | `status IN ('pending','failed')`; exposed $ = `SUM(amount_usd)` for those rows (positive) |
| CSAT ≤ 2 | `accounts.csat_score IS NOT NULL AND accounts.csat_score <= 2`. NULL is **not** ≤ 2 |
| top N accounts by revenue | `accounts.recognized_usd_total` desc, tie-break `account_id` asc |

**Active / current** without more context → latest-paid snapshot (`accounts.mrr_usd`).

**CHECK-Q-04.** A question that says “paid” must not net refunds. A question that says “recognized revenue” without “paid” must net refunds. A question that says “MRR” must not use invoice lumps.

---

## 5. Citations and row provenance

Aggregations cannot honestly “cite” two retrieved chunks. Provenance is **the executed filter + the invoices it touched**.

`provenance` **must** contain:

| Key | When | Rule |
|-----|------|------|
| `row_count` | always | Number of `invoices` (or `accounts`) rows that entered the aggregate or list |
| `source_invoice_ids` | `row_count ≤ 25` | Sorted array of `invoice_id` |
| `source_invoice_ids` | `row_count > 25` | Omitted or `null`; do **not** dump thousands of ids into the answer payload |
| `filter` | always | Structured copy of the WHERE grain: `{status, date_from, date_to, plan, region, ...}` using cleaned values |
| `source_row_indexes` | `row_count ≤ 25` | Union of `invoices.source_row_indexes` for those invoices (0-based CSV data rows). This is how a reviewer jumps back to dirty rows. |
| `date_ambiguous_row_count` | always when querying `invoices` | Count of contributing invoices with `invoice_date_ambiguous=TRUE` |
| `status_conflict_row_count` | always when querying `invoices` | Count of contributing invoices with `status_conflict=TRUE` |
| `rejected_excluded_count` | always | `COUNT(*)` from `invoices_rejected` that **would** have matched the filter if not quarantined (0 on current CSV for amount-disagree) |
| `account_name_is_snapshot` | ranking/list of accounts | `true`; include `name_variants` on each ranking row |

Ranking item shape:

```json
{
  "rank": 1,
  "account_id": "ACC-9893",
  "account_name": "Prestige Ltd",
  "name_variants": ["Prestige Labs", "Prestige Ltd"],
  "recognized_usd": "845500.00",
  "csat_score": null,
  "csat_le_2": false
}
```

**CHECK-Q-05.** For any money/count answer with `row_count ≤ 25`, every `invoice_id` in `source_invoice_ids` exists in `invoices` and satisfies `query.sql`’s filter. For `row_count > 25`, `source_invoice_ids` is not a partial cherry-picked list presented as complete.

**CHECK-Q-06.** Provenance `source_row_indexes` point at the dirty CSV (skip header). A reviewer opening those lines must see the same `invoice_id`.

Do **not** attach vector-similarity scores. Do **not** cite `BUSINESS_CONTEXT.md` as if it were an invoice.

---

## 6. Failure and refusal (typed errors)

When the question cannot be answered under this spec, **do not return a number**. Response shape:

```json
{
  "answer": null,
  "query": null,
  "assumptions": [],
  "provenance": {},
  "warnings": [],
  "error": {
    "code": "unsupported_question | ambiguous_unresolved | invalid_sql | empty_schema",
    "message": "human readable",
    "missing": ["sales_owner"]
  }
}
```

| `error.code` | When |
|--------------|------|
| `unsupported_question` | Needs a column/metric not in the model (sales owner, NRR, tax, seats over time, “true” CRM churn). |
| `ambiguous_unresolved` | Question depends on day/month of dates **and** the user asks the system to ignore `invoice_date_ambiguous` **or** to report a single calendar day that slash-MDY and dash-DMY would split **without** disclosing the split. See eval G-FAIL-DATE. |
| `invalid_sql` | Generated SQL failed validation/execution. Surface the validator error; do not retry with invented columns. |
| `empty_schema` | Cleaned store missing (run not done). |

**CHECK-Q-07.** For `unsupported_question`, `answer` is `null` and `query` is `null` (or a comment-only non-executed string is **not** acceptable). Returning `0` or a hallucinated ranking is a fail.

---

## 7. Worked bindings for the six stakeholder questions

These are the **logical** queries. Literal SQL may differ if CHECK-Q-02 still holds. Table names must be the cleaned ones.

### Q1 — paid revenue in 2024 (USD)

```sql
SELECT SUM(amount_usd) AS value
FROM invoices
WHERE status = 'paid'
  AND invoice_date >= '2024-01-01'
  AND invoice_date <  '2025-01-01';
```

`answer.type=money_usd`. Year filter does not require an ambiguous-date warning (year is identified). Include `date_ambiguous_row_count` anyway.

### Q2 — region with highest average MRR per account

```sql
SELECT mrr_region AS region, AVG(mrr_usd) AS avg_mrr, COUNT(*) AS n_accounts
FROM accounts
WHERE mrr_usd IS NOT NULL
GROUP BY mrr_region
ORDER BY avg_mrr DESC, region ASC;
```

`answer.value` is the top `region` string **plus** its `avg_mrr` money. Do not average invoice-level MRR (that double-counts accounts with many paid invoices).

### Q3 — refunds given back

```sql
SELECT SUM(-amount_usd) AS value
FROM invoices
WHERE status = 'refunded';
```

All-time (question does not name a year). `answer` is a **positive** USD amount.

### Q4 — churn rate Enterprise vs Starter

```sql
SELECT plan,
       SUM(CASE WHEN churned THEN 1 ELSE 0 END) AS churned_n,
       COUNT(*) AS accounts_n,
       1.0 * SUM(CASE WHEN churned THEN 1 ELSE 0 END) / COUNT(*) AS rate
FROM accounts
WHERE plan IN ('enterprise', 'starter')
GROUP BY plan;
```

Uses snapshot `accounts`, not invoice-weighted churn. `answer.type=percent` for each plan.

### Q5 — top 5 accounts by revenue, flag CSAT ≤ 2

```sql
SELECT account_id, account_name, name_variants, recognized_usd_total, csat_score,
       CASE WHEN csat_score IS NOT NULL AND csat_score <= 2 THEN 1 ELSE 0 END AS csat_le_2
FROM accounts
ORDER BY recognized_usd_total DESC, account_id ASC
LIMIT 5;
```

### Q6 — pending/failed count and exposed $

```sql
SELECT COUNT(*) AS n, SUM(amount_usd) AS exposed_usd
FROM invoices
WHERE status IN ('pending', 'failed');
```

Void is **not** stuck. Refunded is **not** stuck.

---

## 8. Decisions, trade-offs, failure modes

| Decision | Chosen | Rejected |
|----------|--------|----------|
| Execution target | SQL on cleaned tables | Embeddings over raw amount strings |
| Provenance | Filter + ids if ≤25 + CSV row indexes | “Cited chunk” of three invoices as if they were the total |
| Ambiguous month questions | Warn + optional split; refuse only when the user demands a single day **without** the rule | Silent MDY everywhere |
| Engine | SQLite in the contract | Hidden Pandas that never shows a query |

**Failure modes**

- LLM emits `WHERE status = 'Paid'` against the cleaned table → 0 rows. Validator should rewrite? **No.** The generator must use canonical tokens; eval CHECK-Q-04 / golden SQL predicates catch this.
- LLM divides annual `amount_usd` by 12 for MRR → fails CHECK-Q-04 and eval G2.
- LLM groups Q2 by `invoices.region` and averages invoice MRR → wrong grain.
- LLM answers Q1 from a few retrieved rows → fails CHECK-Q-02 (SQL would not match the number).
- Showing the query but executing a different one → fails CHECK-Q-02.

**CHECK-Q-08.** The six stakeholder questions in §7 each produce `error=null` and a `query.sql` that contains the required predicates listed in `eval-harness.md` for that case (status class, year bounds, grain).
