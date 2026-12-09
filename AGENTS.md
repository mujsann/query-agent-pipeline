# AGENTS.md

Notes I want Cursor to follow on this repo. Longer version: `sdd-harness/agent/instructions.md`.
Background: `docs/teaching-guide.md`, `docs/subagents.md`, `docs/specs/process-harness.md`.

- Harness lives in `sdd-harness/` (`agent/`, `skills/`, `tools/`). CLI is `python3 -m harness`.
- Generated product is `sdd-harness/runs/*/pipeline/` after I `--yes`. CloudNova: `cd pipeline && python3 -m cloudnova ask`.
- NLP plugins are `sdd-harness/skills/nlp/models/`. Default is `nl2sql`. Don't use keyword COUNT(*) unless I say so.
- Context is under `uploads/`. Point at the files. Don't paste the CSV.
- Problem rules come from session `runs/*/specs/` after `review --yes`.
- Spec before code. I am the gate. Path, not dump. SQL for totals, not RAG.
- Bad input is a typed `error.code` with `answer=null` and `query=null`. Never a fake `0` or SQL on a column that isn't there.
- Evals are binary and include an expected-fail. Grade the number **and** the SQL. Don't edit expected answers to hide a bug.
- If I contradict this in chat, follow chat, then write the decision into the session specs.
