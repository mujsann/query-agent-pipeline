---
id: eval
agent: eval
---

# Skill: eval

Edit by hand or by prompt.

## Do

- Binary pass/fail from stakeholder questions in the **uploaded** briefing.
- Include expected-fail for invalid inputs (unknown column, unresolved date, empty question). A fluent number on those cases is a fail.
- Grade the number **and** the SQL. Isolate trials. Print `id status graders_failed`.

## Do not

- 1–5 helpfulness judges.
- Change expected answers to match a buggy pipeline.
- Recurse into `python3 -m harness eval` from product eval.
