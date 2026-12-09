# Tasks (generated after review --yes)

problem_id: `cloudnova-track-b`
skills: `pipeline`, `nlp`, `eval`, `docs`
CSV (code reads this; don't paste it): `../../../uploads/cloudnova_invoices (1).csv`

## After the human gate

1. **cleaner** (`pipeline`) — load CSV as strings; apply maps in `status_map.json`; write `data/clean.db`.
2. **nl-to-query** (`nlp`) — compile briefing questions to SQL against cleaned tables; refuse unknown columns.
3. **eval** (`eval`) — binary cases from the questions below + one expected-fail.

## Questions extracted from uploaded context

- What was our total recognized revenue in USD for **paid** invoices in 2024?
- Which **region** has the highest average MRR per account?
- How much have we given back in **refunds**?
- What's the **churn rate** among Enterprise accounts vs Starter?
- List the top 5 accounts by revenue, and flag any with **CSAT ≤ 2**.
- How many invoices are stuck in **pending/failed** and what's the exposed $?

## Done when

`python3 -m harness pipeline eval --out DIR` prints per-case lines and an expected-fail refuses an unknown column.
`python3 -m harness pipeline ask --out DIR "…"` answers from the generated query layer.
