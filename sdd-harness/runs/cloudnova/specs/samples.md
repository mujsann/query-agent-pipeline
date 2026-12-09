# Sample rows (bounded)

The supporting CSV is **not** inlined. Code reads it from disk.

- Path: `/cursor/stores/bc-25c94491-0843-49e2-8848-6b969bc77ece/uploads/cloudnova_invoices (1).csv`
- Bytes: 747934
- SHA-256: `01f89052fda7ddd8a89ad96933397d6fe5243b2d5858d06b298759294b0d641a`
- Rows scanned (capped): 200
- Header: `invoice_id`, `account_id`, `account_name`, `contact_email`, `region`, `industry`, `plan`, `billing_cycle`, `seats`, `currency`, `amount`, `discount_pct`, `status`, `payment_method`, `signup_date`, `invoice_date`, `churned`, `csat_score`, `support_tickets`

At most 3 dirt-exhibiting rows (fallback: first rows):

| invoice_id | account_id | account_name | contact_email | region | industry | plan | billing_cycle | seats | currency | amount | discount_pct | status | payment_method | signup_date | invoice_date | churned | csat_score | support_tickets |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| INV-104380 | ACC-8389 | Initech Corp | billing@initech.com | LATAM | Education | STARTER | yearly | 100 | EUR | 52920.00 | 0 | awaiting |  | 06/23/2023 | 01/16/2026 | N | 5 | 0 |
| INV-102746 | ACC-7599 | Wayne Co | billing@wayne.com | LATAM | Education | starter | annually | 10 | USD | $4,900.00 | 0 | completed | Credit Card | 11/20/2023 | 05/20/2026 | 0 | 4 | 0 |
| INV-101502 | ACC-8931 | Globex Ltd | billing@globex.com | APAC | Gaming | Tier 2 | annual | 25 | GBP | 31432 | 0 | awaiting | ach | 04/12/2024 | 2026-08-10 | FALSE | 3 | 0 |
