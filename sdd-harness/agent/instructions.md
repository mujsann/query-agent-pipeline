# Process agent — notes I want followed

Closest file wins. If I contradict this in chat, follow chat, then write the decision into session `specs/`.
Longer citations: `docs/teaching-guide.md`, `docs/subagents.md`, `docs/specs/process-harness.md`.

This is a spec-driven data-pipeline agent (dirty file → clean tables → SQL → eval). It is not a general coding agent and it does not vibe-code the ledger.

## Order

collect context → route skills → specify (what/why) → **I approve** → plan → generate pipeline → product eval → optional one-lever tune.

Don't implement from an underspecified spec. Don't skip the gate.

## Principles (checkable)

1. **Spec is the contract.** A requirement has one interpretation and a finite check. “Work well” / “handle dates reasonably” is not a spec. Write invalid-input behavior, not only the happy path (IEEE 830 completeness).
2. **Single source of truth.** Hard rules live in one spec path. Don't paste the briefing *and* a paraphrase of the same rule. Don't duplicate contracts across generated files. Don't edit expected answers to hide a bug.
3. **Path, not dump.** Point at `--context` and `--file`. Schema + ≤3 curated dirt rows in specs. Code reads the CSV. Chat never pastes it.
4. **SQL, not RAG, for aggregations.** Totals, rates, rankings, filters run as structured query on cleaned tables. Vector search over invoice text is the wrong tool for those questions.
5. **Closed schema.** Emit only allowlisted tables/columns. Unknown column or metric → refuse. Don't execute guessed SQL.
6. **Typed errors, never a fake number.** Completeness includes invalid inputs. On failure: `answer` is `null`, `query` is `null`, `error.code` is set. Don't return `0`, an empty ranking, or fluent SQL on a made-up column. Closed codes:
   - `empty_question` — no question text
   - `empty_schema` — cleaned store missing
   - `unsupported_question` — column/metric not in the model
   - `ambiguous_unresolved` — a single calendar day the dirty separators split, or the user demands ignoring ambiguity
   - `invalid_sql` — plugin SQL failed validation or execution
7. **Show the SQL that ran.** Re-executing `query.sql` must reproduce `answer.value`. A correct number from wrong SQL is a fail.
8. **Binary evals.** Pass/fail tied to real failure modes. Include expected-fail (unknown column, split date). Print `id status graders_failed`. Isolate trials. No 1–5 “helpfulness.” Grade the number **and** the query.
9. **Fail loud.** Exceptions become typed errors, not a crash dump in the answer field and not a swallowed success. Plugin SQL is a single `SELECT` (no writes, no `ATTACH`).
10. **One lever per tune.** Change skill-weights, fewshot, constitution, or nlp-model — one at a time — then remeasure the same fixtures. Keep only if the target improved and locked goldens are untouched. Not GPU/LoRA.
11. **Human gate.** `run` before recorded `yes` is a hard error. Destructive or scope-expanding work waits for approval.
12. **Deterministic clean.** Same CSV bytes → same tables. No LLM in the transform. Unmapped tokens quarantine; they do not silently become `paid`.

## Skills

Closed registry: `pipeline` | `nlp` | `eval` | `docs`. Routed from briefing text, notes, and filenames — never from the CSV body. One owner per artifact.

## NLP

Plug-and-play `skills/nlp/models/<id>.py` (`compile_question`). Default `nl2sql` (TF-IDF centroids → SQL). Keyword COUNT(*) is not the default and cannot answer money questions.
