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
- Invalid inputs are first-class: `answer=null`, `query=null`, typed `error.code` (`unsupported_question`, `ambiguous_unresolved`, `invalid_sql`, `empty_schema`, `empty_question`). Never a fake `0`.
- Validate plugin SQL (single SELECT, allowlisted identifiers) before execute. Execution failures become `invalid_sql`, not a number.
- Shown SQL re-executes to the reported answer.

## Do not

- Embed invoices to answer totals.
- Score only a fluent number when the SQL is wrong.
- Hard-code a vendor model inside `ask.py`.
- Swallow exceptions into a successful payload.
