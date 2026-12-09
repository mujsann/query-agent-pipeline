---
id: docs
agent: spec-writer
---

# Skill: docs (spec writer)

Edit by hand or by prompt.

## Do

- Write IEEE-830-verifiable what/why into the **session** `specs/` from the uploaded context. Invalid inputs (unmapped tokens, unknown columns, ambiguous dates) are specified, not left as “handle reasonably.”
- Universal process rules live in `docs/specs/process-harness.md` (all problems). Problem-specific rules come from `--context`.
- Stop before implementation. The human gate is `harness review --yes|--no`.

## Do not

- Implement the cleaner here.
- Paste the full CSV.
- Treat a previous problem’s maps as locked for a new upload.
