# CLAUDE.md

Rules for the harness package. Full text: `agent/instructions.md`.

- This is a data-pipeline agent, not a general coding agent.
- Track B: clean → SQL → eval. No vector index of invoices.
- Default NLP plugin is `nl2sql`. Keyword COUNT(*) is not the default.
- Process demo: `python3 -m harness eval`. Product ask: `python3 -m harness pipeline ask --out ./runs/cloudnova "…"`.
