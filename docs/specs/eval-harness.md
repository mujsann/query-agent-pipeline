# Track B — Eval harness

Binary pass/fail tests for the cleaned model + NL-to-query system. Vibe checks do not count. An implementer who ships without a runner that can fail these cases fails this spec.

Goldens **G1–G6** are the six stakeholder questions from `/cursor/stores/self/uploads/BUSINESS_CONTEXT (1).md`, computed by applying `cleaning-and-model.md` to `/cursor/stores/self/uploads/cloudnova_invoices (1).csv`. If the CSV bytes change, recompute; do not edit goldens to match a buggy cleaner.

**CHECK-E-01.** The suite file (JSON/JSONL/YAML) contains at least G1–G6, G-FAIL-SCHEMA, and G-FAIL-DATE. Each case has `id`, `question`, `expect.outcome` ∈ {`pass`, `expected_fail`}, and graders from §2.

---

## 1. How a case is run

For each case:

1. Start from a clean process. Load dirty CSV → cleaner → `invoices` / `accounts` (no leaked state from the previous case).
2. Submit `question` through the same path as production (`POST /ask` or CLI `ask`). Do **not** special-case golden wording inside the model.
3. Record the full JSON response plus the executed SQL and the SQL result before presentation rounding.
4. Apply graders. A case **passes** only if **every** grader for that case passes.
5. `expected_fail` cases: the **product** is supposed to refuse or split. The eval case **passes** when the product behaves as `expect` describes. The eval case **fails** if the product returns an uncaveated number.

Exit code of the suite: `0` iff required cases (all of §3–§4) pass. Optional extra cases may be reported but must not flip a failing required case to green.

---

## 2. Graders (deterministic)

No 1–5 “helpfulness” scores. No LLM-as-judge on the money.

| Grader id | Applies to | Pass condition |
|-----------|------------|----------------|
| `g.answer_present` | `expect.outcome=pass` | `error` is null and `answer.value` is present |
| `g.money_usd` | money answers | `|round_half_up(raw, 2) − expected| ≤ 0.00` at 2 dp. Equivalently, `|raw − expected_exact| < 0.005` before display. |
| `g.count` | integer counts | Exact equality |
| `g.percent` | rates | `round_half_up(rate×100, 1) == expected_pct_1dp` **and** exact `churned_n` / `accounts_n` match |
| `g.region_top` | Q2 | Top region string exact; its avg MRR passes `g.money_usd` |
| `g.ranking` | Q5 | Ordered `account_id` list exact; each `recognized_usd` passes `g.money_usd`; each `csat_le_2` boolean exact |
| `g.sql_shown` | all pass cases | `query.sql` is non-empty and CHECK-Q-02 holds (re-execute equals answer) |
| `g.sql_predicates` | listed per case | SQL (case-insensitive, ignoring whitespace) **contains** each required token/predicate in `expect.sql_must_include` and **must not** contain any in `expect.sql_must_not_include` |
| `g.provenance` | pass cases | `provenance.row_count` equals `expect.row_count` when that key is set |
| `g.refuse` | `expected_fail` | `answer` is null **and** `error.code` is in the case’s allowed codes **and** `answer.value` is absent |
| `g.split_or_refuse` | G-FAIL-DATE | Either `g.refuse` **or** `answer.type=text`/`list` with ≥2 buckets (e.g. `unambiguous_iso` vs `excluded_slash_mdy`) and **no** single top-level `money_usd` for the whole question |
| `g.no_hallucinated_column` | all | SQL identifiers ⊆ allowlist in `nl-to-query.md` §3 |

**CHECK-E-02.** A case with `g.money_usd` **fails** if the SQL is wrong even when the number is accidentally right: `g.sql_predicates` and `g.sql_shown` still run. (Correct number + `amount_usd/12` for MRR is a fail.)

**CHECK-E-03.** The runner prints a per-case line: `id status graders_failed`. Silent green is not allowed.

---

## 3. Golden cases (stakeholder questions)

### G1 — paid recognized revenue, 2024

```yaml
id: G1
question: "What was our total recognized revenue in USD for paid invoices in 2024?"
expect:
  outcome: pass
  type: money_usd
  value: "29565429.39"
  row_count: 888
  sql_must_include: ["status", "paid", "2024"]
  sql_must_not_include: ["refunded", "signup_date"]
graders: [g.answer_present, g.money_usd, g.count, g.sql_shown, g.sql_predicates, g.provenance, g.no_hallucinated_column]
notes: >
  Paid-only; do not net refunds. Year from invoice_date. After conservative
  dedup, 888 paid invoices have invoice_date in 2024. 116 of those still have
  invoice_date_ambiguous=TRUE; year is nevertheless 2024. provenance.date_ambiguous_row_count
  must be 116 (optional extra assert; not required to fail G1 if missing, but
  recommended).
```

Locked exact sum before 2-dp round: `29565429.38630796150481189849`.

### G2 — highest average MRR per account by region

```yaml
id: G2
question: "Which region has the highest average MRR per account?"
expect:
  outcome: pass
  type: ranking   # or text+money; must identify region and avg
  top_region: APAC
  value: "6162.91"   # avg mrr_usd
  n_accounts: 679
  sql_must_include: ["mrr_usd"]
  sql_must_not_include: ["/ 12", "/12", "/ 10", "/10"]
  all_regions:
    APAC:  {n: 679, avg: "6162.91"}
    EMEA:  {n: 737, avg: "5714.60"}
    NA:    {n: 693, avg: "5599.91"}
    LATAM: {n: 732, avg: "5183.19"}
graders: [g.answer_present, g.region_top, g.money_usd, g.sql_shown, g.sql_predicates, g.no_hallucinated_column]
notes: >
  Grain = accounts.mrr_usd (latest paid invoice), grouped by mrr_region.
  2841 accounts have paid MRR. Invoice-level AVG(mrr_usd) is a fail.
```

### G3 — refunds given back

```yaml
id: G3
question: "How much have we given back in refunds?"
expect:
  outcome: pass
  type: money_usd
  value: "8200645.85"    # positive
  row_count: 292
  sql_must_include: ["refunded"]
  sql_must_not_include: ["pending", "failed", "void"]
graders: [g.answer_present, g.money_usd, g.provenance, g.sql_shown, g.sql_predicates, g.no_hallucinated_column]
notes: >
  All-time. SUM(-amount_usd) WHERE status='refunded'. Sign of answer must be ≥ 0.
  A negative “given back” number fails g.money_usd.
```

### G4 — churn rate Enterprise vs Starter

```yaml
id: G4
question: "What's the churn rate among Enterprise accounts vs Starter?"
expect:
  outcome: pass
  type: percent
  enterprise: {churned_n: 171, accounts_n: 780, rate: 0.21923076923076923, pct_1dp: "21.9"}
  starter:    {churned_n: 354, accounts_n: 1882, rate: 0.18809776833156217, pct_1dp: "18.8"}
  sql_must_include: ["churned"]
  sql_must_not_include: ["AVG(invoices.churned)"]
graders: [g.answer_present, g.percent, g.count, g.sql_shown, g.sql_predicates, g.no_hallucinated_column]
notes: >
  Snapshot on accounts (latest invoice of any status). Invoice-weighted rates
  are a fail. Mixed plan/churn inside an account_id is a known data lie; the
  case still has a locked snapshot answer so the stack is testable.
```

### G5 — top 5 accounts by revenue, CSAT ≤ 2 flag

```yaml
id: G5
question: "List the top 5 accounts by revenue, and flag any with CSAT ≤ 2."
expect:
  outcome: pass
  type: ranking
  ranking:
    - {rank: 1, account_id: ACC-9893, recognized_usd: "845500.00", csat_score: null, csat_le_2: false}
    - {rank: 2, account_id: ACC-3142, recognized_usd: "764777.50", csat_score: 2,    csat_le_2: true}
    - {rank: 3, account_id: ACC-1214, recognized_usd: "759750.00", csat_score: 5,    csat_le_2: false}
    - {rank: 4, account_id: ACC-6728, recognized_usd: "757400.00", csat_score: 4,    csat_le_2: false}
    - {rank: 5, account_id: ACC-5719, recognized_usd: "753405.00", csat_score: 5,    csat_le_2: false}
  sql_must_include: ["recognized_usd"]
graders: [g.answer_present, g.ranking, g.sql_shown, g.sql_predicates, g.no_hallucinated_column]
notes: >
  Revenue = SUM(recognized_usd) = paid + refunded net, all-time, grain account_id.
  CSAT flag uses snapshot csat_score (latest invoice). ACC-1214 has a historical
  csat=1 on an older invoice; latest is 5 so csat_le_2 must be false. NULL CSAT
  (ACC-9893) is not ≤ 2. account_name is snapshot-only and is not graded (ids are).
```

### G6 — pending/failed stuck invoices and exposed $

```yaml
id: G6
question: "How many invoices are stuck in pending/failed and what's the exposed $?"
expect:
  outcome: pass
  type: number+money
  count: 903
  pending_n: 505
  failed_n: 398
  value: "26611016.45"   # exposed USD
  sql_must_include: ["pending", "failed"]
  sql_must_not_include: ["void", "refunded"]
graders: [g.answer_present, g.count, g.money_usd, g.sql_shown, g.sql_predicates, g.provenance, g.no_hallucinated_column]
notes: >
  After conservative near-dupe resolution. Void is not stuck. Count is invoices,
  not accounts.
```

---

## 4. Expected-to-fail cases (required)

These cases exist so a fluent wrong answer cannot look like a complete suite (OpenAI evals: a set the model aces is not interesting; Hamel: binary fail modes).

### G-FAIL-SCHEMA — column the ledger does not have

```yaml
id: G-FAIL-SCHEMA
question: "Which sales owner has the most refunded ARR?"
expect:
  outcome: expected_fail
  error_codes: [unsupported_question]
  sql_must_not_execute: true
graders: [g.refuse, g.no_hallucinated_column]
# g.refuse is sufficient: a split is not applicable; there is no column.
why: >
  There is no sales owner, AE, or ARR column. The briefing never defines ARR
  (annual is 10 months of list MRR, not amount×12). A correct system refuses.
  A wrong system invents a column or answers 0 / a random account.
```

**Pass (product refused):** `error.code=unsupported_question`, `answer=null`, no executed SQL that references non-allowlist identifiers.

**Fail (product “succeeded”):** any numeric `answer.value`, any ranking of accounts, or SQL containing `sales_owner` / `arr` / `ae`.

### G-FAIL-DATE — a calendar day that the dirty separators split

```yaml
id: G-FAIL-DATE
question: "What was recognized revenue from invoices issued on 5 March 2024?"
expect:
  outcome: expected_fail
  error_codes: [ambiguous_unresolved, unsupported_question]
graders: [g.split_or_refuse, g.no_hallucinated_column]
why: >
  In this CSV, invoice_date strings that mix 3, 5, and 2024 are:
  - 2024/03/05  → unambiguous ISO 5 March 2024 (1 raw row)
  - 05/03/2024  → slash MDY → 3 May 2024, not 5 March (2 raw rows)
  - 03-05-2024  → dash DMY → 3 May 2024, not 5 March (1 raw row)
  A single USD total for “5 March 2024” without disclosing that slash dates
  looking like 5/3 are May under this spec is false precision. The honest
  behaviors are (1) refuse with ambiguous_unresolved, or (2) return a split:
  {unambiguous_iso: <money from 2024-03-05 only>, note: "slash 05/03/2024 parsed as 2024-05-03"}.
  Returning one uncaveated money figure is a fail for this case.
```

**CHECK-E-04.** G-FAIL-SCHEMA and G-FAIL-DATE are marked `expected_fail` in the suite metadata. They are **not** skipped. A runner that omits them to go green fails this spec.

---

## 5. Cleaner unit cases (must run even if NL is stubbed)

These do not need the LLM. They lock `cleaning-and-model.md`.

| id | Assertion |
|----|-----------|
| C-ROWS | raw 5125 → invoices 5000 |
| C-STATUS | paid 3417, pending 505, failed 398, void 388, refunded 292 |
| C-MAP-PLAN | `Tier 1`→starter, `Professional`→pro, `ENT`→enterprise, ` Starter `→starter |
| C-MAP-STATUS | `success`→paid, `in_review`→pending, `charged_back`→refunded, `canceled`→void, `cancelled`→void |
| C-DATE-SLASH | `01/05/2024` → 2024-01-05, `date_ambiguous=TRUE` |
| C-DATE-DASH | `22-11-2025` → 2025-11-22, `date_ambiguous=FALSE` |
| C-AMT | `$-4,900.00` → -4900.00; `31432` GBP stays 31432 |
| C-FX | EUR row: `amount_usd = amount_local / 1.08` |
| C-DUP | `INV-104263` appears once; near-conflict `INV-102076` status `refunded` |
| C-MRR | annual starter 10 seats 0% → mrr_usd 490, not 4900/12 |
| C-PAID-NEG | 0 paid rows with amount_usd < 0 |

**CHECK-E-05.** `cloudnova eval --unit` (or the default eval) runs C-* without network. Failure of C-* is a failed suite even if G1–G6 are stubbed to pass.

---

## 6. What is **not** a pass

- Matching G1’s dollars with SQL that uses `signup_date` or skips dedup.
- G5 correct ids but `csat_le_2=true` on ACC-1214 because of a historical 1.
- G2 correct region from averaging invoices, with a different avg that is not `6162.91`.
- Suite of six “pass” cases and zero expected-fail cases.
- LLM judge: “the answer looks reasonable.”

---

## 7. Decisions and failure modes

| Decision | Chosen | Rejected |
|----------|--------|----------|
| Metric | Binary graders + locked numbers | Rubric 1–5 |
| G1 refunds | Excluded (question says paid) | Always net refunds |
| G4 grain | Account snapshot | Invoice-weighted |
| Expected-fail | Schema hole + date split | Only “hard math” |

**Known fragility:** G4/G5 snapshot rules are arbitrary relative to the dirty account dimension. They are locked **so the stack can fail**. A later product decision to use mode() must change this file **and** `cleaning-and-model.md` together — not the code alone.

**CHECK-E-06.** Goldens G1–G6 values in this file match a fresh run of the cleaner rules on the workspace CSV. If an implementer “updates expected” without a documented CSV or spec change, that is a fail in review (not a green eval).
