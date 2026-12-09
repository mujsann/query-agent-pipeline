# CloudNova Track B

I built a spec-driven pipeline for CloudNova's dirty invoice ledger. The six questions are totals, rates, and rankings, so I clean the CSV into SQLite and answer with SQL. RAG would only retrieve a handful of rows and still couldn't honestly sum paid 2024 revenue, so I didn't go that way.

The loop is in `sdd-harness`. It writes specs, I approve with `--yes`, then it generates the cleaner, the SQLite store, the ask CLI, and the evals.

## Setup + single demo command

Python 3.11+ (I used 3.12). Stdlib only — `requirements.txt` is empty. The CSV has to sit in `uploads/` next to `sdd-harness/` (or set `CLOUDNOVA_CSV`).

A reviewer can use Task (Docker underneath), Docker directly, or Python. Same grades.

**Task**

Needs [Task](https://taskfile.dev) and Docker. From the repo root, `task --list` shows every command.

```bash
task --list
task run evals
task run ask -- "What was our total recognized revenue in USD for paid invoices in 2024?"
task build
task python:evals    # same evals, no Docker
```

`task run evals` builds the image and runs process CHECK-H-* then CloudNova C-* / G1–G6. Exit `0` if both passed. `task` with no name does the same.

**Python**

```bash
cd sdd-harness
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python3 -m harness eval
python3 -m harness pipeline eval --out ./runs/cloudnova
```

`harness eval` is CHECK-H-* (process). `pipeline eval` is C-* + G1–G6. Exit `0` if that suite passed.

Ask:

```bash
python3 -m harness pipeline ask --out ./runs/cloudnova \
  "What was our total recognized revenue in USD for paid invoices in 2024?"
# or: cd runs/cloudnova/pipeline && python3 -m cloudnova ask "…"
```

**Docker**

From the repo root (`Dockerfile` next to `sdd-harness/` and `uploads/`). One `docker run` is process + CloudNova eval.

```bash
docker build -t cloudnova .
docker run --rm cloudnova
```

Ask:

```bash
docker run --rm cloudnova python3 -m harness pipeline ask --out ./runs/cloudnova \
  "What was our total recognized revenue in USD for paid invoices in 2024?"
```

```text
.
├── README.md
├── Taskfile.yml              `task --list` / `task run evals` / `task run ask`
├── Dockerfile                reviewer container (process + CloudNova eval)
├── scripts/docker-entrypoint.sh
├── AGENTS.md / CLAUDE.md
├── docs/architecture.md
├── docs/specs/ + specs/
├── uploads/                  briefing + the CSV
└── sdd-harness/              harness, evals, generated CloudNova pipeline
```

## Specs that drove the build

Index: [`specs/`](specs/). Contracts:

- [`docs/specs/cleaning-and-model.md`](docs/specs/cleaning-and-model.md) — types, maps, dates, FX, MRR, dedup
- [`docs/specs/nl-to-query.md`](docs/specs/nl-to-query.md) — question → SQL → typed answer
- [`docs/specs/eval-harness.md`](docs/specs/eval-harness.md) — G1–G6 plus the two expected failures
- [`docs/specs/api-and-run.md`](docs/specs/api-and-run.md) — how to run it
- [`docs/architecture.md`](docs/architecture.md) — data flow

Session specs I reviewed before generate: `sdd-harness/runs/cloudnova/specs/`.

## Key decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|----------|--------|----------|-----|
| Track | B — clean + SQL | A — RAG | Q1–Q6 are aggregations. A vector index can't total paid 2024 revenue. |
| FX | Divide local by 1.08 / 1.27 | Multiply the way the briefing arrow looks | Divide is what matches list prices in the file |
| Dates | Slash = MDY, dash = DMY | One locale, or drop the messy rows | This CSV actually splits; dropping 612 dates would bias months |
| Dedup | Conservative status ladder | Prefer paid / last-row-wins | Last row is arbitrary; prefer-paid books disputed cash |
| NL→SQL | TF-IDF centroids + SQL templates | Keyword `COUNT(*)`; hosted LLM by default | Keyword can't do money. Hosted model is optional via the `http` plugin |
| Ask | CLI (`python3 -m cloudnova ask`) | HTTP `/ask` | Only one of CLI or a thin API was required |
| Cleaner | Stdlib Python | pandas / Spark | Nothing extra to install |

## Known limitations

- English outside the six metrics and the two refusals comes back as `unsupported_question`.
- Provenance is `row_count` (G1 = 888), not the full citation object from the NL spec.
- No HTTP server. Specs are templates plus extracted rules, not an LLM writer.
- `tune` is overlay + remeasure, not GPU training.
- `--context` takes one path.

## Eval harness

| Command | What it grades |
|---------|----------------|
| `python3 -m harness eval` | Process CHECK-H-* (`sdd-harness/evals/cases.json`) |
| `python3 -m harness pipeline eval --out ./runs/cloudnova` | Cleaning (C-*) + G1–G6 + G-FAIL-SCHEMA + G-FAIL-DATE |

G-FAIL-SCHEMA is the Salesforce/ARR question — has to refuse. G-FAIL-DATE is “5 March 2024” — has to refuse or split, because slash vs dash vs ISO splits that day. Both come from `uploads/BUSINESS_CONTEXT (1).md`.

## How the AI was configured

- [`AGENTS.md`](AGENTS.md) — Cursor
- [`CLAUDE.md`](CLAUDE.md) — Claude Code, same rules
- [`sdd-harness/agent/instructions.md`](sdd-harness/agent/instructions.md) — longer notes I want the agent to follow

## Bonus

Input validation on ask: empty question, unknown columns, split dates, non-SELECT SQL, and a schema allowlist. Those return typed errors (`answer=null`, `query=null`) instead of a fake number.

## Improvements for production-grade work

This take-home is a local CLI on 5k rows. I would not ship it as-is.

- **HTTP API.** `POST /ask` and `GET /health` with auth, request size limits, timeouts, and rate limits. CLI is enough for the assignment; a product needs a service.
- **Real NL→SQL.** Point the `http` plugin at a hosted model, keep the same SELECT allowlist, and log every compiled query. The TF-IDF centroids only cover the six metrics plus the two refusals.
- **Provenance.** Attach `date_ambiguous_row_count`, `source_row_indexes` when the set is small, and a SHA-256 of the CSV. Refuse G1–G6 if the file bytes drifted.
- **Store.** SQLite is fine here. Production would be Postgres (or equivalent), migrations, backups, and a checksum of the cleaned tables.
- **PII.** `contact_email` is in the ledger. Hash or drop it before the store leaves a laptop.
- **CI.** A pipeline that runs `harness eval` and `pipeline eval` on every change. The Dockerfile is there; CI is not.
- **Observability.** Structured logs, latency, refuse-rate, and an audit of SQL that ran. The current eval prints lines to stdout.
- **Scale of English.** A review queue for `unsupported_question`, not a silent `0`. Multiple `--context` files concatenated for spec generation instead of one path.
- **Secrets.** NLP endpoint credentials via the environment / a secret store, never in the repo or on argv.

I would keep the same contracts: SQL on cleaned tables, typed errors, binary evals including expected-fail. The gap is packaging, auth, a real model, and evidence — not a different answer to Q1.
