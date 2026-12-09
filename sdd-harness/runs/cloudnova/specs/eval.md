# Eval spec (what/why)

Skill: `eval`. Agent: `eval`.

Binary pass/fail. No 1–5 “helpfulness.” Include **at least one expected-fail**
(refusal, ambiguous date, missing column). Pass = number ∧ query logic when
both apply.


Do not rewrite locked CloudNova goldens.

Implement against `/cursor/stores/self/docs/specs/eval-harness.md` (CHECK-E-*, G1–G6, G-FAIL-*). Do not
copy locked money amounts into this file; the product eval owns them.


## Checkable obligations

- Suite has `id`, `input`/`question`, `ideal`/`expect`, graders.
- Isolate trials (no leaked prior answers).
- Print `id status graders_failed`.
- Exit 0 iff required cases pass.
