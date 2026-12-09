# Track B — Cleaning rules and cleaned model

Source of truth for transforms. An implementer who violates a **CHECK-C-*** item fails this spec. Do not treat the export as already clean. Do not invent columns that are not in the CSV or derived below.

**Inputs**

- Dirty ledger: `cloudnova_invoices.csv` (this workspace: `/cursor/stores/self/uploads/cloudnova_invoices (1).csv`)
- Business rules: `/cursor/stores/self/uploads/BUSINESS_CONTEXT (1).md`

**Observed file (do not “fix” these counts by hand; they are regression locks)**

| Fact | Value |
|------|------:|
| Header columns | 19 (listed in §1) |
| Raw row count | 5125 |
| Distinct `invoice_id` | 5000 |
| Distinct `account_id` | 3815 |
| Distinct `account_name` | 200 |

---

## 1. Source columns (closed world)

Exactly these columns exist. Anything else in a query is a spec violation (`unsupported_column`).

| Column | Dirty reality in this file |
|--------|----------------------------|
| `invoice_id` | Always `INV-` + 6 digits. Unique-ish: 124 ids appear more than once (123 twice, `INV-104263` three times). |
| `account_id` | Always `ACC-` + 4 digits. **Not** a clean customer dimension: 976 ids have more than one `account_name`. |
| `account_name` | 200 labels. **Not** a key: every name maps to many ids (e.g. 37 ids share `Vandelay Inc`). |
| `contact_email` | 292 blank (5.70%). 142 use `_at_` instead of `@`. No other missing-`@` forms. |
| `region` | Clean closed set: `NA` 1288, `EMEA` 1309, `APAC` 1264, `LATAM` 1264. No blanks, no aliases. |
| `industry` | 422 blank (8.23%). Non-null values are already canonical (10 industries). |
| `plan` | 18 dirty tokens including padding (` Starter `, `Pro `). See §3. |
| `billing_cycle` | 6 dirty tokens. See §3. |
| `seats` | Integers only: `{1,3,5,10,25,50,100,250}`. No nulls. |
| `currency` | `{USD,EUR,GBP}` only. USD 3559, EUR 1080, GBP 486. |
| `amount` | Always non-empty messy string. See §5. |
| `discount_pct` | Integers `{0,10,15,20,25}` only. This is a **percent**, not a fraction. |
| `status` | 25 dirty tokens. See §3. |
| `payment_method` | 637 blank (12.43%) plus 7 dirty tokens. See §3. |
| `signup_date` | Always present, mixed formats. See §4. |
| `invoice_date` | Always present, mixed formats. See §4. |
| `churned` | 10 dirty tokens, never blank. See §3. **Not** stable per account (334 accounts mix true/false after normalize). |
| `csat_score` | 623 blank (12.16%). Else integer 1–5. |
| `support_tickets` | Integers `{0,1,2,3,5,8}` only. No nulls. |

**CHECK-C-01.** Cleaner reads only these 19 columns. Output row count before dedup equals 5125. Header names match exactly (no BOM on `invoice_id`).

---

## 2. Pipeline order (required)

Apply in this order. Later steps must not see raw dirty tokens except where noted for provenance.

1. Load CSV as strings (do not let the parser coerce dates, amounts, or booleans).
2. `strip()` every field. Empty string → SQL `NULL` for nullable fields only (`contact_email`, `industry`, `payment_method`, `csat_score`). Other fields are never empty in this file; if one is, **quarantine** the row (`reason=unexpected_null`).
3. Normalize categoricals (§3). Unknown token → quarantine (`reason=unmapped_<column>`).
4. Parse `amount` and convert FX (§5). Parse failure → quarantine (`reason=amount_parse`).
5. Parse `signup_date` and `invoice_date` (§4). Parse failure → quarantine (`reason=date_parse`).
6. Parse `churned`, `seats`, `discount_pct`, `csat_score`, `support_tickets`.
7. Repair email: replace the substring `_at_` with `@` once. Leave `NULL` as `NULL`. Do not invent addresses.
8. Deduplicate (§6).
9. Derive `amount_usd`, `mrr_usd`, `bill_months`, `recognized_usd` (§7–§9).
10. Build `accounts` snapshot (§10) from the deduped invoice table — never from raw rows.

Quarantined rows go to `invoices_rejected` and are **excluded** from all metrics. This file is expected to quarantine **zero** rows unless an amount-disagree near-dupe rule fires (it should not on current data; the branch must still exist).

**CHECK-C-02.** Pipeline is a pure function of the CSV: same bytes in → same `invoices` + `invoices_rejected` out. No locale, no wall-clock, no LLM in the cleaner.

---

## 3. Normalization maps

Match **after strip**. Compare with Unicode casefold. Spaces inside a token become `_` only for `payment_method` (`Credit Card` → `credit_card`).

### 3.1 `plan` → `{starter, pro, enterprise}`

| After strip + casefold | Canonical | List price USD / seat / month |
|------------------------|-----------|-------------------------------:|
| `starter`, `start`, `tier 1` | `starter` | 49 |
| `pro`, `professional`, `tier 2` | `pro` | 99 |
| `enterprise`, `ent`, `tier 3` | `enterprise` | 299 |

Closed-world tokens observed in this file (raw, including spaces):  
`starter`, ` Starter `, `Starter`, `Tier 1`, `STARTER`, `Start`, `Professional`, `PRO`, `pro`, `Tier 2`, `Pro`, `Pro `, `Enterprise`, `enterprise `, `Tier 3`, `Enterprise `, `enterprise`, `ENT`.

Observed after-strip counts: starter 2545, pro 1550, enterprise 1030 (raw, pre-dedup).

### 3.2 `status` → `{paid, pending, failed, refunded, void}`

| After strip + casefold | Canonical | Revenue role |
|------------------------|-----------|--------------|
| `paid`, `complete`, `completed`, `success` | `paid` | recognized (+) |
| `pending`, `in_review`, `awaiting` | `pending` | not revenue |
| `failed`, `declined`, `error` | `failed` | not revenue |
| `refunded`, `refund`, `charged_back` | `refunded` | recognized (−), nets out |
| `void`, `cancelled`, `canceled` | `void` | not revenue |

`Complete` ≠ `completed` before casefold; both must map to `paid`.  
`cancelled` (ll) and `canceled` (l) both map to `void`.  
`REFUND` casefolds to `refund`, not `refunded`.

Observed raw counts (pre-dedup): paid 3516, pending 513, failed 404, void 398, refunded 294.

### 3.3 `billing_cycle` → `{monthly, annual}`

| After strip + casefold | Canonical | `bill_months` on the invoice |
|------------------------|-----------|-----------------------------:|
| `monthly` | `monthly` | 1 |
| `annual`, `annually`, `yearly` | `annual` | 10 |

Annual invoices bill **10 months, not 12** (two months free). There is no `quarterly` or `weekly` in this file.

Observed raw: monthly 2492, annual 2633.

### 3.4 `payment_method` → `{credit_card, ach, wire, invoice, NULL}`

| After strip + casefold | Canonical |
|------------------------|-----------|
| `credit_card`, `credit card` | `credit_card` |
| `ach` | `ach` |
| `wire`, `wire transfer` | `wire` |
| `invoice` | `invoice` |
| empty | `NULL` |

Briefing’s `ACH` is canonicalized to lowercase `ach`. Observed raw blanks: 637.

### 3.5 `region` → `{NA, EMEA, APAC, LATAM}`

Identity map. Any other token → quarantine. Do not expand `NA` to `North America` in the stored column (display aliases belong in the NL layer, not the table).

### 3.6 `churned` → boolean

| After strip + casefold | Canonical |
|------------------------|-----------|
| `true`, `yes`, `1`, `y` | `TRUE` |
| `false`, `no`, `0`, `n` | `FALSE` |

Observed raw: false-group 4135, true-group 990 (pre-dedup). No other tokens.

### 3.7 Other fields

- `industry`: keep the 10 labels; blank → `NULL`. Do not title-case or merge.
- `currency`: identity `{USD,EUR,GBP}`.
- `seats`, `discount_pct`, `support_tickets`: `INTEGER` from the stripped digit string.
- `csat_score`: `INTEGER` 1–5 or `NULL`. Do not impute.

**CHECK-C-03.** On this CSV, unmapped-token quarantines = 0 for `plan`, `status`, `billing_cycle`, `payment_method`, `region`, `churned`, `currency`. A unit table of every observed dirty token (appendix of the implementation, or tests) must include all tokens listed in §1 / §3.

**CHECK-C-04.** After strip, `plan` values that still contain leading/trailing spaces = 0. This file has 1023 raw `plan` values with padding; all must collapse via strip.

---

## 4. Date parsing rule (DD/MM vs MM/DD)

Two date columns: `signup_date`, `invoice_date`. Same rule for both. Store ISO `DATE` plus flags.

### 4.1 Format dispatch

Let `s` be the stripped string.

| Pattern | Parse | `date_format` | `date_ambiguous` |
|---------|-------|---------------|------------------|
| `YYYY-MM-DD` | ISO | `iso_dash` | `FALSE` |
| `YYYY/MM/DD` | ISO | `iso_slash` | `FALSE` |
| `Mon D YYYY` (English abbrev, e.g. `Jan 5 2024`, `Mar 8 2024`) | strptime `%b %d %Y` with locale **C** | `mon_d_yyyy` | `FALSE` |
| `A/B/YYYY` (slash, 1–2 digit A,B) | **MDY** (`month=A`, `day=B`) | `slash_mdy` | `TRUE` iff `A≤12` and `B≤12` |
| `A-B-YYYY` (dash, 1–2 digit A,B) | **DMY** (`day=A`, `month=B`) | `dash_dmy` | `TRUE` iff `A≤12` and `B≤12` |
| anything else | quarantine | — | — |

Numeric dates use the **separator**, not a single global locale:

- **Slash ⇒ US MDY.** Evidence in this file: 0 slash dates have first component > 12; 786 `invoice_date` + 746 `signup_date` have second component > 12 (`MM/DD/YYYY` unambiguous). Zero `DD/MM/YYYY` slash dates exist.
- **Dash ⇒ DMY.** Evidence: 0 dash dates have second component > 12; 151 `invoice_date` + 162 `signup_date` have first component > 12 (`DD-MM-YYYY` unambiguous). Zero `MM-DD-YYYY` dash dates exist.

Ambiguous examples that **still parse** under this rule (flag `date_ambiguous=TRUE`):

- `01/05/2024` → 2024-01-05 (5 January), because slash is MDY.
- `05-01-2024` would → 2024-01-05 (5 January), because dash is DMY. (0 `invoice_date` values equal `05-01-2024` in this file; the branch is still required.)
- `02/03/2022` → 2022-02-03, not 3 February.

**Do not** use the host locale. **Do not** pick MDY vs DMY from `region`. **Do not** drop ambiguous rows.

Observed format mix (`invoice_date` / `signup_date`):

| Class | invoice_date | signup_date |
|-------|-------------:|------------:|
| `YYYY-MM-DD` | 2324 | 2354 |
| `YYYY/MM/DD` | 733 | 753 |
| Slash unambiguous MDY | 786 | 746 |
| Slash ambiguous | 534 | 513 |
| `Mon D YYYY` | 509 | 466 |
| Dash unambiguous DMY | 151 | 162 |
| Dash ambiguous | 88 | 131 |
| Unparseable | 0 | 0 |

Year token is always `20xx` in 2021–2027 for invoices, 2021–2024 for signups. Year membership of a row does **not** depend on DMY/MDY. Month-level questions do.

**CHECK-C-05.** Unparseable dates = 0 on this file. 100% of slash dates with a component > 12 have **day in the second slot**. 100% of dash dates with a component > 12 have **day in the first slot**.

**CHECK-C-06.** `01/05/2024` parses to `2024-01-05`. A fixture `05-01-2024` parses to `2024-01-05`. A fixture `22-11-2025` parses to `2025-11-22`. `Apr 30 2024` parses to `2024-04-30`.

**CHECK-C-07.** After parse, `invoice_date >= signup_date` for every kept row on this file (holds on ISO-comparable rows and on the full parsed set under this rule). If an implementation produces any inversion, the date rule is wrong.

---

## 5. Amount parsing and FX

### 5.1 Parse `amount` → `amount_local`

The string is a signed decimal in the row’s `currency`. Observed forms (all must parse):

- Plain: `12250.00`, `31432`, `-1495.00`
- Accounting junk: `$4,900.00`, `$-4,900.00`, `$841.50`
- Trailing ISO: `4,165.00 USD`, `-4,900.00 USD`, `49.00 USD`
- Euro: `€529.20`, `€5,292.00`, `€-13,230.00`, `645,840.00 EUR`, `-529.20 EUR`
- Sterling: `£28,003.50`, `£-62,230.00`, `5,600.70 GBP`

Algorithm (deterministic):

1. Sign = negative iff the string contains `-`. (No parenthesis-negatives in this file; if seen, treat `(123.00)` as negative and quarantine-flag `reason=paren_neg` so it is visible.)
2. If the string contains `$` or `\bUSD\b`, it must be `currency=USD`. Same for `€`/`EUR` and `£`/`GBP`. Mismatch → quarantine. **This file: 0 mismatches.**
3. Strip everything except digits and `.`. Require at most one `.`. Empty remainder → quarantine.
4. `amount_local = Decimal(remainder)`, then apply sign.
5. Do **not** divide by 100 when cents are missing. `31432` is 31432.00 GBP, not 314.32.

Refund-status rows in this file: 294, **all** already negative. Two extra negative rows exist (`INV-102076` status `completed`, `INV-102708` status `success`) — both are **near-dupes** of a `refunded` variant of the same `invoice_id` (see §6). After dedup they must not remain `paid`.

**CHECK-C-08.** 100% of raw amounts parse. `$-4,900.00` → `-4900.00`. `31432` with `GBP` → `31432.00`. `€-13,230.00` → `-13230.00`.

### 5.2 FX → `amount_usd` (divide, not multiply)

Briefing rates, treated as fixed:

- `USD`: 1
- `EUR`: 1.08
- `GBP`: 1.27

**Decision (FX inversion).** The briefing writes `EUR→USD 1.08` as if one should multiply EUR by 1.08. The **file was generated the other way**: every invoice satisfies

```
abs(amount_local) ≈ list_price[plan] × seats × bill_months × (1 − discount_pct/100) × FX[currency]
```

with `bill_months = 1` (monthly) or `10` (annual). 4918 rows match exactly; 207 are within 0.51 (integer amounts truncated/rounded). 0 rows are farther.

Therefore:

```
amount_usd = amount_local / FX[currency]
```

Multiplying EUR/GBP by 1.08/1.27 **fails CHECK-C-09** and inflates non-USD revenue. Keep the stored `amount_*` as parsed; do **not** overwrite with the reconstructed list-price formula (integer GBP/EUR rows would change).

Rounding: keep `amount_usd` at full `Decimal` precision in storage. Round **half-up to 2 decimal places only when presenting** a money answer.

**CHECK-C-09.** For 100% of kept rows, `|abs(amount_local) − list × seats × bill_months × (1 − discount_pct/100) × FX| ≤ 0.51`. Reconstructing USD as `amount_local * FX` for EUR/GBP must **not** be used (would break this identity).

**CHECK-C-10.** `discount_pct=15` means multiplier `0.85`, never `0.15` as the discount itself.

---

## 6. Duplicate resolution

### 6.1 What the file actually contains

The briefing says near-dupes disagree on `status` **and** `amount`. In this CSV they disagree **only on `status`**. Amount never differs inside an `invoice_id` group.

| Kind | invoice_id groups | Extra raw rows |
|------|------------------:|---------------:|
| Full duplicates (every field identical) | 81 (80 pairs + `INV-104263` ×3) | 82 |
| Near-dupes (identical except `status`) | 43 pairs | 43 |
| Amount (or any non-status field) disagreement | **0** | 0 |
| Total extra rows | | 125 (= 5125 − 5000) |

Near-dupe canonical status pairs:

| Pair after normalize | Groups | |
|----------------------|-------:|--|
| `paid` / `paid` (dirty aliases only) | 27 | same revenue class |
| `paid` / `pending` | 7 | conflict |
| `paid` / `void` | 5 | conflict |
| `paid` / `refunded` | 2 | conflict (`INV-102076`, `INV-102708`; amounts already negative) |
| `paid` / `failed` | 2 | conflict |

### 6.2 Rules

Group by `invoice_id` after steps 1–7.

**Full duplicates.** Keep the **first** row in CSV order. `dup_kind='full'`. `source_row_count` = group size. `status_conflict=FALSE`.

**Near-dupes that differ only in `status` (raw or canonical):**

1. If all canonical statuses are equal: keep first row, set canonical `status`, `dup_kind='near_alias'`, `status_conflict=FALSE`.
2. If canonical statuses differ: **conservative precedence** (lowest wins):

   `refunded > void > failed > pending > paid`

   Keep the winning row’s payload (fields other than status are identical anyway). Set `status` to the winner, `dup_kind='near_conflict'`, `status_conflict=TRUE`, `status_variants` = sorted unique canonical statuses.

   Rationale: recognized revenue only includes `paid`. If any source system says the invoice is not collected (or is refunded), do not book it as `paid`. The two negative “paid-like” rows lose to `refunded`.

**Any other field disagreement (including `amount`).** Do not pick a winner. **Quarantine the whole `invoice_id`** (`reason=near_dupe_non_status`). Expose in `invoices_rejected`. Current file: 0 groups. The branch is still required because the briefing promised amount conflicts.

**CHECK-C-11.** After dedup, `invoices` has **exactly 5000** rows, one per `invoice_id`. `dup_kind='full'` groups = 81. `dup_kind='near_alias'` = 27. `dup_kind='near_conflict'` = 16. `invoices_rejected` rows from amount-disagreement = 0 on this file.

**CHECK-C-12.** After dedup, status counts are: `paid` 3417, `pending` 505, `failed` 398, `void` 388, `refunded` 292. (Conflicts moved 7→pending, 5→void, 2→refunded, 2→failed relative to “keep first / prefer paid”.)

**CHECK-C-13.** No kept row has `status='paid'` and `amount_usd < 0`.

---

## 7. Cleaned schema

### 7.1 Table `invoices` (grain = one invoice)

| Column | Type | Nullable | Constraint |
|--------|------|----------|------------|
| `invoice_id` | TEXT | NO | PK, `^INV-\d{6}$` |
| `account_id` | TEXT | NO | `^ACC-\d{4}$` |
| `account_name` | TEXT | NO | Dirty attribute, not a key |
| `contact_email` | TEXT | YES | If present, contains `@` |
| `region` | TEXT | NO | ∈ {NA,EMEA,APAC,LATAM} |
| `industry` | TEXT | YES | ∈ 10 labels or NULL |
| `plan` | TEXT | NO | ∈ {starter, pro, enterprise} |
| `billing_cycle` | TEXT | NO | ∈ {monthly, annual} |
| `bill_months` | INTEGER | NO | 1 if monthly else 10 |
| `seats` | INTEGER | NO | > 0 |
| `currency` | TEXT | NO | ∈ {USD,EUR,GBP} |
| `amount_local` | DECIMAL | NO | Parsed signed amount |
| `amount_usd` | DECIMAL | NO | `amount_local / FX[currency]` |
| `discount_pct` | INTEGER | NO | ∈ {0,10,15,20,25} |
| `status` | TEXT | NO | ∈ {paid,pending,failed,refunded,void} |
| `payment_method` | TEXT | YES | ∈ {credit_card,ach,wire,invoice} or NULL |
| `signup_date` | DATE | NO | ISO |
| `invoice_date` | DATE | NO | ISO, `>= signup_date` |
| `signup_date_ambiguous` | BOOLEAN | NO | §4 |
| `invoice_date_ambiguous` | BOOLEAN | NO | §4 |
| `churned` | BOOLEAN | NO | |
| `csat_score` | INTEGER | YES | 1–5 or NULL |
| `support_tickets` | INTEGER | NO | ≥ 0 |
| `mrr_usd` | DECIMAL | NO | §8 (always ≥ 0; from list prices) |
| `recognized_usd` | DECIMAL | NO | §9 |
| `dup_kind` | TEXT | NO | ∈ {none, full, near_alias, near_conflict} |
| `status_conflict` | BOOLEAN | NO | |
| `status_variants` | TEXT | YES | JSON array of canonical statuses; required if conflict |
| `source_row_count` | INTEGER | NO | ≥ 1 |
| `source_row_indexes` | TEXT | NO | JSON array of 0-based CSV data-row indexes (header = not a row) |

### 7.2 Table `invoices_rejected`

| Column | Type | Notes |
|--------|------|-------|
| `invoice_id` | TEXT | May repeat |
| `source_row_index` | INTEGER | |
| `reason` | TEXT | Closed set in §2 / §6 |
| `raw_json` | TEXT | Original stripped record |

### 7.3 Table `accounts` (grain = one `account_id`)

See §10. **Not** a 1:1 with `account_name`.

**CHECK-C-14.** PK uniqueness on `invoices.invoice_id` and `accounts.account_id`. `recognized_usd` is 0 for `pending`/`failed`/`void`, equals `amount_usd` for `paid`, equals `amount_usd` (negative) for `refunded`.

---

## 8. MRR derivation

Briefing: MRR for an active subscription =

```
mrr_usd = list_price[plan] × seats × (1 − discount_pct/100)
```

in **USD**, from list prices, **not** from `amount_usd`.

- Annual invoices still carry this same monthly MRR. Do **not** use `amount_usd / 12` or `amount_usd / 10`.
- `mrr_usd` is stored on every invoice as the subscription’s run-rate **as of that invoice**. It is not additive across an account’s history.

**Active MRR (metrics):** an invoice contributes to *current* account MRR only if `status='paid'` (collected subscription). `pending`/`failed`/`void` → not active. `refunded` → active MRR 0 for that invoice (reversal).

**Account MRR** (used by “average MRR per account”):

```
accounts.mrr_usd = mrr_usd of that account’s latest paid invoice
                   ordered by (invoice_date ASC, invoice_id ASC)
```

If the account has no paid invoice, `accounts.mrr_usd` is `NULL` and the account is **excluded** from “average MRR per account” denominators.

**CHECK-C-15.** For a starter / 10 seats / 0% discount invoice, `mrr_usd = 490` whether monthly or annual. For annual, `amount_usd` (USD rows) is `4900`, not `5880`. Enterprise 5 seats 10% monthly: `mrr_usd = 299×5×0.9 = 1345.50`.

---

## 9. Recognized revenue

Only invoices whose **canonical** `status` is `paid` or `refunded` count.

```
recognized_usd = amount_usd   if status in {paid, refunded}
recognized_usd = 0            if status in {pending, failed, void}
```

- `paid` amounts are positive in this file after CHECK-C-13.
- `refunded` amounts are negative and **net against** revenue when a question asks for recognized revenue without saying “paid only”.
- Stakeholder Q1 says **paid** invoices: that question is `SUM(amount_usd) WHERE status='paid'` and does **not** net refunds (refunds are Q3).
- Currency of every reported money figure is USD after §5.2.
- Time filter uses `invoice_date` (parsed), not `signup_date`. Calendar year `Y` ⇔ `invoice_date` ∈ [Y-01-01, Y-12-31]. Year is unambiguous even when `invoice_date_ambiguous` is true.

**CHECK-C-16.** `SUM(recognized_usd)` over all invoices equals `SUM(amount_usd) FILTER (status='paid') + SUM(amount_usd) FILTER (status='refunded')`. Pending/failed/void contribute 0. Annual lump sums **are** included in recognized revenue (they are cash invoices). They are **not** multiplied into MRR.

---

## 10. Account snapshot (for “per account” questions)

`account_id` is the account grain. `account_name` is display-only.

For each `account_id` after invoice dedup:

| Snapshot field | Rule |
|----------------|------|
| `account_name` | Name on the **latest invoice of any status** `(invoice_date, invoice_id)` |
| `name_variants` | Sorted unique names on that id (provenance; this file: 976 ids have >1) |
| `region` | Region on that same latest invoice |
| `plan` | Plan on that same latest invoice |
| `churned` | `churned` on that same latest invoice |
| `csat_score` | `csat_score` on that same latest invoice (may be NULL) |
| `mrr_usd` | §8, from latest **paid** invoice (may be NULL) |
| `mrr_region` | Region on the latest **paid** invoice (for Q2 alignment with MRR) |
| `recognized_usd_total` | `SUM(recognized_usd)` across the account’s invoices |

**Decision.** Latest-invoice snapshot, not mode. Mode would hide the 334 mixed-churn and 644 mixed-plan ids behind a false consensus. Latest-paid is used for MRR/region-of-MRR so Q2 does not mix unpaid invoices into the run-rate.

**CHECK-C-17.** `accounts` has 3815 rows. `mrr_usd IS NOT NULL` for 2841 accounts. Average MRR by `mrr_region` (2 dp, half-up): APAC 6162.91, EMEA 5714.60, NA 5599.91, LATAM 5183.19. APAC is strictly highest.

---

## 11. Decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|----------|--------|----------|-----|
| FX direction | Divide local by 1.08 / 1.27 | Multiply as the briefing arrow suggests | File identity to list prices; multiply inflates EUR/GBP |
| Slash vs dash dates | Slash MDY, dash DMY | One global locale; region-based locale; drop ambiguous rows | Unambiguous rows in **this file** prove the split; dropping 612 invoice dates would bias 2024 month metrics |
| Near-dupe winner | Conservative status ladder | Prefer `paid`; last-row-wins; drop the invoice | Last-row is arbitrary (no status timestamp). Prefer-paid books disputed cash. Ladder is testable. |
| Amount-disagree dupes | Quarantine | Pick max amount | Does not occur here; silent pick would hide source-system disagreement the briefing warned about |
| Account grain | `account_id` | `account_name` | Briefing calls `account_id` the account key. Names over-merge 200 labels onto 3815 ids |
| Account region/plan/churn | Latest invoice | Mode / any-ever | Mode fabricates stability the file does not have |
| CSAT flag (Q5) | Snapshot CSAT on latest invoice | Min CSAT ever | Min-ever would flag accounts whose latest score recovered |
| MRR vs revenue | List-price run-rate vs parsed invoice USD | `amount/12` | Briefing: annual still maps to the same MRR; 10-month billing would make `/12` wrong |
| Cleaner vs LLM | Deterministic cleaner | LLM “fix the CSV” | Unreproducible; fails CHECK-C-02 |

---

## 12. Known failure modes (do not paper over)

1. **`account_id` and `account_name` are not a dimension.** Same id, many names; same name, many ids. “Top accounts” by id will show a snapshot name that is not the only name on that id (Q5: `ACC-3142` latest name `Soylent Corp` but also Globex / Nakatomi / Prestige).
2. **Churn and plan are invoice-scoped noise.** 334 ids mix canonical churn; 644 mix canonical plan; 774 mix region. Q4’s Enterprise vs Starter split is a snapshot, not a CRM truth.
3. **612 invoice dates and 626 signup dates remain day/month-ambiguous** even after the separator rule. Year filters are safe; “revenue in May 2024” is not fully identified. Flag `invoice_date_ambiguous` must flow into answers that filter on month or day.
4. **Integer amounts** (509 rows) are truncated or half-up vs the generating formula (≤ 0.51). Revenue uses the stored number, so GBP/EUR cents can disagree with list reconstruction.
5. **Nulls are real:** email 292, industry 422, payment_method 637, csat 623 (raw). Do not drop those invoices from revenue. Do not treat NULL CSAT as ≤ 2.
6. **Briefing vs file:** near-dupes do **not** disagree on amount. Spec follows the file and still implements quarantine for the promised case.
7. **`churned=true` on a `paid` invoice** is allowed (account has since churned; historical invoice still paid). Do not exclude those from recognized revenue.
8. **No sales owner, tax, seat-start/end, or contract-period columns.** Questions that need them cannot be answered from this ledger.

---

## 13. Implementation acceptance (cleaner only)

All CHECK-C-01 … CHECK-C-17 must pass on the CSV in this workspace. Goldens for NL answers that depend on this model are locked in `eval-harness.md`.
