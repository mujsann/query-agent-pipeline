# NL-to-query spec (what/why)

Skill: `nlp`. Agent: `nl-to-query`.

Required architecture: NL → **structured query** → **execute** against the
cleaned store → typed answer. Vector search over invoice text is **not**
allowed for totals, rates, rankings, or filters.


Do not rewrite locked CloudNova goldens.

NL→SQL compiler is plug-and-play: `skills/nlp/models/<id>.py`. Default `keyword`.
Swap with `HARNESS_NLP_MODEL` or `tune --lever nlp-model --model <id>`.
Aggregations are SQL against cleaned tables, not vector RAG.


## Checkable obligations

- Ground generation on the dictionary + ≤3 dirt samples, then execute.
- Unknown columns do not execute (`unsupported_column` / equivalent).
- Ambiguous questions: refuse or split, with a recorded behavior (eval case).
- Shown SQL re-executes to the reported answer.
