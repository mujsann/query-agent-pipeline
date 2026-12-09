# CloudNova — fixture briefing (eval only)

CloudNova is a B2B SaaS company. Finance exports the invoice ledger to
`cloudnova_invoices.csv`. The export is dirty.

## Pricing & revenue rules

- List price per seat per month: Starter $49, Pro $99, Enterprise $299 (USD).
- Annual invoices bill 10 months, not 12.
- FX: EUR→USD 1.08, GBP→USD 1.27.
- MRR = list_price[plan] × seats × (1 − discount_pct/100), in USD.
- Recognized revenue: only invoices whose status normalizes to **paid**.
- pending/failed/void are not revenue. refunded rows are negative and net.

## Stakeholder questions (seed evals; binary pass/fail; include a grader)

1. Total recognized revenue in USD for paid invoices in 2024?
2. Which region has the highest average MRR per account?
3. How much given back in refunds?
4. Churn rate Enterprise vs Starter?
5. Top 5 accounts by revenue, flag CSAT ≤ 2.
6. How many invoices are pending/failed and the exposed $?

NL-to-query / SQL over the cleaned ledger, not vector RAG. Ask with shown SQL.
Golden expected-fail: refuse unknown columns.
