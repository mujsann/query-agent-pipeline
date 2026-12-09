# Skills

Skills here are the stages of the pipeline I built: clean → query → eval, plus spec-writer. Not a general-purpose agent.

## When they get picked

At `init`, after the harness can read `--context` and `--file` names, before it writes `specs/`. Printed as `skills: …` and stored in `session.json`.

Not at `review` or `run` — those reuse the session list. `tune` / `reeval` can add a boost (e.g. `--boost eval`) and remeasure.

## How

1. Load `registry.json` (I edit this folder by hand or by prompt).
2. Match `signals` against briefing text + notes + **filenames** (never the CSV bytes).
3. If any supporting file is `.csv` / `.tsv` / `.parquet` / `.jsonl` → always include `pipeline`.
4. Markdown briefing → also `docs`.

| Skill | When it fires | Who runs after `--yes` |
|-------|----------------|------------------------|
| `pipeline` | data file suffix **or** dirty/ledger/csv signals | `cleaner` → `pipeline/` |
| `nlp` | questions / SQL / ask / stakeholder | `nl-to-query` + generated ask; compiler is `models/<id>.py` |
| `eval` | eval / golden / grader / pass/fail | `eval` |
| `docs` | markdown briefing | `spec-writer` (before the gate) |
