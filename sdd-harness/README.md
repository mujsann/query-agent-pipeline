# SDD process harness

This is the data-pipeline harness I built for the take-home: dirty file → specs I review → clean tables → SQL → eval. It is not a general coding agent. After I `--yes`, it generates the pipeline from `agent/`, `skills/`, and `tools/`.

Rules I want the agent to follow are in `agent/instructions.md`: spec before code, point at files instead of dumping them, SQL for totals (not RAG), typed errors on bad input, binary evals.

Skills get picked at `init` (and again if I `tune` / `reeval`). Hits come from `skills/registry.json` plus any CSV/TSV/Parquet `--file` → `pipeline`. It looks at filenames and briefing text, never the CSV body. `review` and `run` reuse whatever was routed.

If the briefing is Q&A, skill `nlp` is on and ask gets generated with the pipeline. CloudNova is one of those runs, not a separate product tree I have to keep around.

```text
sdd-harness/
├── agent/          instructions.md + roles/
├── skills/         registry.json + pipeline | nlp | eval | docs
├── tools/          emit_pipeline.py — writes runs/.../pipeline/ after --yes
└── harness/        python3 -m harness
```

## Setup

Python 3.11+ (I used 3.12). Stdlib only — `requirements.txt` has no packages.

```bash
cd sdd-harness
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Run from this directory so `python3 -m harness` imports. Same CLI as `python3 -m sdd_harness`.

From the repo root: `task --list`, then `task run evals` (Docker, both suites) or `task python:evals` (no Docker). Direct Docker is `docker build -t cloudnova .` then `docker run --rm cloudnova` in that same parent folder so `uploads/` is in the image.

## Single demo command

```bash
python3 -m harness eval
```

Spins up temp sessions, grades CHECK-H-*, prints `id status graders_failed`, writes `eval/results.json`. Exit `0` only if the required cases pass.

That covers: missing context fails; specs get written; `review --no` does not implement; `--yes` then `run` proceeds; CloudNova-like skill routing; `run` without `--yes` is refused.

## CloudNova

Point at the briefing and the ledger. Don't paste the CSV.

```bash
python3 -m harness init \
  --context "../uploads/BUSINESS_CONTEXT (1).md" \
  --file "../uploads/cloudnova_invoices (1).csv" \
  --notes "Track B: dirty ledger Q&A" \
  --out ./runs/cloudnova

python3 -m harness review --yes --out ./runs/cloudnova   # or --no
python3 -m harness run --out ./runs/cloudnova
python3 -m harness status --out ./runs/cloudnova
```

Interactive `init` (TTY, no `--context`) asks for the briefing, supporting files, notes, and output dir.

After `--yes`, `run` writes `plan/` and generates `runs/cloudnova/pipeline/`:

```text
sdd-harness/runs/cloudnova/pipeline/
  tasks.md
  nlp_model.json          # {"id": "nl2sql"} — swap this to change the compiler
  models/nl2sql.py        # TF-IDF centroids → SQL (default)
  models/http.py
  generated/clean.py
  generated/ask.py
  generated/nlp_runtime.py
  cloudnova/              # CLI for this problem
```

Ask is part of every query pipeline (`nlp`). `run` writes `pipeline/` locally via `tools/emit_pipeline.py`.

Don't edit `ask.py` to switch models. Drop a plugin in `models/` or set `HARNESS_NLP_MODEL`. Unset, it uses `nl2sql` (not keyword COUNT(*)).

```bash
python3 -m harness pipeline ask --out ./runs/cloudnova "…"
HARNESS_NLP_MODEL=http HARNESS_NLP_ENDPOINT=https://example/sql \
  python3 -m harness pipeline ask --out ./runs/cloudnova "…"
python3 -m harness tune --out ./runs/cloudnova --lever nlp-model --model nl2sql
```

## Commands

| Command | What I use it for |
|---------|-------------------|
| `init` | Collect + specify (`--context`, `--file`, `--notes`, `--out`) |
| `review --yes` / `--no` | I approve or reject the specs |
| `run` | Generate from the agreed specs |
| `skills --context PATH` | Print `{skills, problem_id}` |
| `plan` | Rewrite `plan/` without implementing |
| `status` | Show the session |
| `eval` | Process CHECK-H-* |
| `pipeline run` | Clean the CSV, then validate |
| `pipeline validate` | C-* on the materialized tables |
| `pipeline eval` | Validate, then G1–G6 / expected-fail |
| `pipeline ask` | Ask a generated query pipeline |
| `tune` | One lever (`skill-weights`, `fewshot`, `constitution`, `nlp-model`); optional `--reeval` |
| `reeval` | Remeasure this session (does not re-run CHECK-H-*) |

Closed skills: `pipeline`, `nlp`, `eval`, `docs`. Routed from briefing text, notes, and filenames — never CSV bodies. There is no `rag` skill. Aggregations stay SQL.

### Tune

Not GPU training. After a measure I change one lever, remeasure, and keep it only if it's better and the goldens didn't move.

```bash
python3 -m harness tune --out ./runs/cloudnova --lever skill-weights --boost eval --reeval
python3 -m harness tune --out ./runs/cloudnova --lever fewshot --from-eval eval/results.json --notes "refuse unknown columns"
python3 -m harness reeval --out ./runs/cloudnova
```

Writes `runs/.../training/round-N.json` (`before` / `after` / `verdict`).

## Specs that drove the build

Root contracts: `../docs/specs/` (cleaning, NL→SQL, eval, API) and `../docs/architecture.md`. After `init`: `runs/cloudnova/specs/`.

## Key decisions and trade-offs

Track B, not RAG. FX is divide. Slash dates are MDY, dash dates are DMY. Default NLP is `nl2sql`. Ask is CLI; I didn't ship HTTP.

## Known limitations

- Specs are templates plus extracted hard rules. I still review them myself — there's no LLM spec writer.
- Skill routing is keyword hits, not an embedding classifier. A briefing with none of the signals will under-route.
- After `--yes`, `run` generates `pipeline/` locally. It does not spawn Cursor cloud agents.
- Ask is NL→SQL. Default compiler is `nl2sql` (TF-IDF + class centroids, then SQL). Keyword COUNT(*) is leftover.
- The CSV sampler stops after a handful of dirty rows (or 200 scanned). It is not a profiler of the whole ledger.
- Interactive prompts need a TTY. `eval` uses `--context` / `--yes` / `--no`.
- `--delegate-cloudnova` is optional. `python3 -m harness eval` does not need it.
- `tune` is not model fine-tuning. No gradients, LoRA, or API training jobs.

## Improvements for production-grade work

This harness is a local, stdlib CLI. Production would need:

- HTTP `POST /ask` + `GET /health`, auth, timeouts, rate limits
- A hosted NL2SQL plugin behind the same allowlist (not TF-IDF alone)
- CSV SHA-256 refuse so goldens cannot silently drift
- Full provenance (`date_ambiguous_row_count`, `source_row_indexes`)
- Postgres (or equivalent) instead of a laptop SQLite file; migrations and backups
- Hash or drop `contact_email` before the store leaves a laptop
- CI that runs `python3 -m harness eval` and `pipeline eval` on every change. The Dockerfile is at the repo root; CI is not.
- Structured logs and an audit of SQL that ran
- Repeatable `--context` (concatenate briefings) instead of one path
- Secrets in the environment / a secret store, never on argv

`--context` is still one path. Extra datasets go through repeatable `--file`. A second briefing today has to be `--file` too (stored; the filename can affect routing; it is not merged into the constitution).
