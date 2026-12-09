# Constitution (durable rules)

This file is the single source of truth for **this run**. Soft narrative in the
briefing is context, not a requirement. IEEE 830: only verifiable rules count.

CloudNova for this run is generated into `DIR/pipeline/` after I `review --yes` (cleaner, ask, eval).

- process harness spec: `/cursor/stores/self/docs/specs/process-harness.md`
- sub-agent teaching: `/cursor/stores/self/docs/subagents.md`


## Pointers (paths, not dumps)

- Problem context: `/cursor/stores/bc-25c94491-0843-49e2-8848-6b969bc77ece/uploads/BUSINESS_CONTEXT (1).md`
- Supporting files:
- `/cursor/stores/bc-25c94491-0843-49e2-8848-6b969bc77ece/uploads/cloudnova_invoices (1).csv`

## Skills routed

`pipeline`, `nlp`, `eval`, `docs`

`problem_id`: `cloudnova-track-b`

## Extra notes

Track B: dirty ledger Q&A

## Hard rules extracted from the briefing (bounded)

- **CloudNova** is a (fictional) B2B SaaS company. It sells a workflow product to
- to `cloudnova_invoices.csv` (~5k rows). Each row is **one invoice** issued to a
- customer **account**. An account can appear on many invoices over time.
- - **List price per seat per month:** Starter `$49`, Pro `$99`, Enterprise `$299` (USD).
- - **Billing cycle:** `monthly` or `annual`. **Annual invoices bill 10 months, not 12** — customers get 2 months free as an annual incentive.
- - **Discounts:** `discount_pct` is applied to the gross invoice amount.
- - **Invoice amount** is stored in the account's local `currency` (USD/EUR/GBP).
-   To compare or sum revenue, normalize to USD. Reference FX used to generate the
-   data: `EUR→USD 1.08`, `GBP→USD 1.27` (fine to treat as fixed for this exercise).
- - **MRR (monthly recurring revenue)** for an active subscription =
-   `list_price[plan] × seats × (1 − discount_pct/100)`, in USD. (Annual invoices
-   still map to the same underlying MRR — don't double-count the annual lump sum.)
- - **What counts as recognized revenue:** only invoices whose status normalizes to
-   **`paid`**. `pending`/`failed`/`void` are **not** revenue. `refunded` rows carry
-   a **negative** amount and should net against revenue.
- | Canonical | Dirty variants you'll see | Counts as revenue? |
- |-----------|---------------------------|--------------------|
- | `paid`     | Paid, PAID, Complete, completed, success | ✅ yes |
- | `pending`  | Pending, PENDING, in_review, awaiting     | ❌ no  |
- | `failed`   | Failed, declined, error                   | ❌ no  |
- | `refunded` | Refunded, REFUND, charged_back            | ➖ negative (nets out) |
- | `void`     | Void, cancelled, canceled                 | ❌ no  |
- - **Inconsistent categories:** `plan` and `status` appear in many casings/spellings
-   `annual`/`Annual`/`annually`/`yearly`.
- - **Mixed date formats:** `2024-01-05`, `01/05/2024`, `2024/01/05`, `Jan 5 2024`,
- - **Amounts as strings:** some are clean floats, others are `"$4,900.00"`,
-   `"31432"` (missing cents), or `"1,200.00 EUR"`. Refunds are negative.
- - **Nulls:** `contact_email`, `industry`, `csat_score` are sometimes blank.
- - **Malformed emails:** a few have `_at_` instead of `@`.
- - **Duplicates:** there are full-duplicate rows **and** near-duplicates
- - **Booleans:** `churned` shows up as `true/TRUE/Yes/1/Y` and `false/FALSE/No/0/N`.
- | Column | Meaning |
- |--------|---------|
- | `invoice_id` | Unique-ish invoice key (duplicated in the dirty near-dupes). |
- | `account_id` / `account_name` | The customer account. |
- | `contact_email` | Billing contact (may be null/malformed). |
- | `region` | NA / EMEA / APAC / LATAM. |
- | `industry` | Account's industry (may be null). |
- | `plan` | Starter / Pro / Enterprise (dirty). |
- | `billing_cycle` | monthly / annual (dirty). |
- | `seats` | Licensed seats on the invoice. |
- | `currency` | USD / EUR / GBP — invoice is in this currency. |
- | `amount` | Invoice amount as a (often messy) string; negative if refunded. |
- | `discount_pct` | Percentage discount applied. |
- | `status` | Payment status (dirty). |
- | `payment_method` | credit_card / ACH / wire / invoice (dirty; may be blank). |
- | `signup_date` | When the account first signed up (dirty format). |
- | `invoice_date` | When this invoice was issued (dirty format). |
- | `churned` | Whether the account has since churned (dirty boolean). |
- | `csat_score` | Latest CSAT 1–5 (may be null). |

## Non-requirements

- Soft company story (“stitched from three systems”) is labeled context.
- Do not paste a supporting CSV into later prompts.
- Do not invent columns that are not in the context dictionary / locked schema.
