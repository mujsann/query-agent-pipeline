---
id: pipeline
agent: cleaner
---

# Skill: pipeline (cleaner)

Edit this file by hand or by prompt. The harness reads it on `run` after `--yes`.

## Do

- Read the supporting CSV **path**. Do not paste the file into specs or prompts.
- Generate a deterministic cleaner: same bytes in → same tables out. No LLM in the transform.
- Specify invalid inputs (unmapped tokens → quarantine), not only the happy path. Completeness includes the failure path.
- After `--yes`, emit `pipeline/` from agreed session specs + this skill.
- After materialize, **validate** the tables (`python3 -m harness pipeline validate`). Dirty tokens, missing `amount_usd`, or wrong grain must FAIL.

## Do not

- Vector-index rows to “total revenue.”
- Invent columns that are not in the briefing dictionary.
- Edit expected answers to hide a failing cleaner.
