# CLAUDE.md

Same rules as `AGENTS.md`, for Claude Code. Closest file wins. If I contradict this in chat, follow chat, then write the decision into session `specs/`.

Full notes: `sdd-harness/agent/instructions.md`.

- This is Track B. Aggregations are SQL on cleaned tables, not RAG.
- Spec before code. I `review --yes` before `run`.
- Point at files. Don't paste the CSV.
- Bad input: typed `error.code`, `answer=null`, `query=null`. Never a fake `0`.
- Binary evals. Don't edit goldens to hide a bug.
- CLI: `cd sdd-harness && python3 -m harness eval`
