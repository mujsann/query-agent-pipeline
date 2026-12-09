# Runbook

problem_id: `cloudnova-track-b`
skills: pipeline, nlp, eval, docs
specs I approved: `sdd-harness/runs/cloudnova/specs`
plan: `sdd-harness/runs/cloudnova/plan/subagents.json`

After `--yes`, `run` generates `pipeline/` from the briefing, the session specs, `skills/`, and `agent/roles/`.

```bash
python3 -m harness pipeline run --out ./runs/cloudnova
python3 -m harness pipeline eval --out ./runs/cloudnova
python3 -m harness pipeline ask --out ./runs/cloudnova "…"
```

CloudNova CLI:

```bash
cd runs/cloudnova/pipeline
python3 -m cloudnova ask "…"
```

## Order

1. spec-writer — only if specs must change; then I re-review.
2. cleaner — pipeline skill, file on disk.
3. nl-to-query — SQL + ask, because `nlp` was routed.
4. eval — binary suite including expected-fail.
