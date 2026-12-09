# Architecture

Dirty ledger → cleaned tables → SQL → typed answer.

```mermaid
flowchart LR
  subgraph ingest [Ingest]
    CSV["uploads/cloudnova_invoices.csv<br/>path only, never pasted"]
    Brief["uploads/BUSINESS_CONTEXT.md"]
  end

  subgraph process [Process harness]
    Init["init → specs/"]
    Gate["review --yes"]
    Run["run → emit_pipeline"]
  end

  subgraph pipeline [Generated pipeline]
    Clean["cleaner<br/>stdlib CSV → SQLite"]
    DB[("data/clean.db<br/>invoices 5000<br/>accounts 3815")]
    NLP["nl2sql<br/>TF-IDF centroids → SQL"]
    Ask["ask CLI<br/>SELECT only, typed errors"]
  end

  subgraph evals [Evals]
    H["python3 -m harness eval<br/>CHECK-H-*"]
    P["pipeline eval<br/>C-* + G1–G6 + expected-fail"]
  end

  CSV --> Init
  Brief --> Init
  Init --> Gate --> Run --> Clean --> DB
  DB --> NLP --> Ask
  Clean --> P
  Ask --> P
  Run --> H
```

1. **Raw** — CSV on disk (`--file`). Briefing on disk (`--context`).
2. **Clean** — `skills/pipeline/cleaner.py` (copied to `pipeline/generated/clean.py`). Deterministic maps, FX divide, slash-MDY / dash-DMY, conservative dedup. No LLM in the transform.
3. **Store** — SQLite `invoices` / `accounts` / `invoices_rejected`.
4. **Ask** — question → `nl2sql.compile_question` → allowlisted `SELECT` → JSON `{answer, query.sql, provenance, error}`.
