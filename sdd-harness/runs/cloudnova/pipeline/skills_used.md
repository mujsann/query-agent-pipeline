---
id: pipeline
agent: cleaner
---

# Skill: pipeline (cleaner)

Edit this file by hand or by prompt. The harness reads it on `run` after `--yes`.

## Do

- Read the supporting CSV **path**. Do not paste the file into specs or prompts.
- Generate a deterministic cleaner: same bytes in → same tables out. No LLM in the transform.
- Specify invalid inputs (unmapped tokens → quarantine), not only the happy path.
- After `--yes`, emit `pipeline/` from agreed session specs + this skill.
- After materialize, **validate** the tables (`python3 -m harness pipeline validate`). Dirty tokens, missing `amount_usd`, or wrong grain must FAIL.

## Do not

- Vector-index rows to “total revenue.”
- Invent columns that are not in the briefing dictionary.
- Edit expected answers to hide a failing cleaner.

---
id: nlp
agent: nl-to-query
---

# Skill: nlp (NL-to-query)

Edit by hand or by prompt.

NL → **plugin** → SQL → execute on cleaned tables. The compiler is plug-and-play.

## Model plugins

Live in `skills/nlp/models/<id>.py`. Each file must define:

```python
def compile_question(question: str, ctx: dict) -> dict:
    # ctx: columns, status_map, briefing_questions, db_path
    return {"sql": "SELECT ...", "assumptions": [], "error": None}
```

Shipped:

| id | When to use |
|----|-------------|
| `nl2sql` | **Default.** Small TF-IDF centroid model → SQL on cleaned tables. |
| `keyword` | Legacy COUNT(*). Do not use for money questions. |
| `http` | Any hosted model. Set `HARNESS_NLP_ENDPOINT`. |

### Swap (no ask.py edits)

`HARNESS_NLP_MODEL` is **optional**. If it is unset (or empty), the pipeline uses the catalog default (`nl2sql` in `skills/nlp/models.json`).

To override:

1. Drop `models/my_model.py` (in `skills/nlp/models/` or the session `pipeline/models/`).
2. Select it — first match wins:
   - `HARNESS_NLP_MODEL=my_model`
   - `python3 -m harness tune --out DIR --lever nlp-model --model my_model`
   - edit `DIR/pipeline/nlp_model.json` → `{"id": "my_model"}`

`run` copies every `models/*.py` into `DIR/pipeline/models/` so the session is self-contained.

## Do

- Aggregations, joins, sums: SQL, not vector RAG.
- Unknown columns: refuse. Ambiguous questions: refuse or split, recorded as eval cases.

## Do not

- Embed invoices to answer totals.
- Score only a fluent number when the SQL is wrong.
- Hard-code a vendor model inside `ask.py`.

---
id: eval
agent: eval
---

# Skill: eval

Edit by hand or by prompt.

## Do

- Binary pass/fail from stakeholder questions in the **uploaded** briefing.
- Include at least one expected-fail (unknown column, unresolved ambiguity).
- Isolate trials. Print `id status graders_failed`.

## Do not

- 1–5 helpfulness judges.
- Change expected answers to match a buggy pipeline.
- Recurse into `python -m harness eval` from product eval.

---
id: docs
agent: spec-writer
---

# Skill: docs (spec writer)

Edit by hand or by prompt.

## Do

- Write IEEE-830-verifiable what/why into the **session** `specs/` from the uploaded context.
- Universal process rules live in `docs/specs/process-harness.md` (all problems). Problem-specific rules come from `--context`.
- Stop before implementation. The human gate is `harness review --yes|--no`.

## Do not

- Implement the cleaner here.
- Paste the full CSV.
- Treat a previous problem’s maps as locked for a new upload.
