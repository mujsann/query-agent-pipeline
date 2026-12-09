# Spec-driven development — process harness

A **data-pipeline process harness** (dirty file → clean tables → structured query → eval). It is not a general-purpose coding agent and it is not CloudNova’s product eval (`python -m cloudnova eval`). Problem-specific rules come from the uploaded briefing; universal pipeline rules live in this file.

An implementer who violates a **CHECK-H-*** item fails this spec.

**Form.** After setup, the CLI is:

```bash
python -m harness <subcommand>
```

Accepted alias: `python -m sdd_harness` (same argv, same exit codes). Do not require both in one demo.

**First problem.** CloudNova Track B (dirty invoice ledger → cleaned model → NL-to-query → binary evals) is the first problem this harness must be able to run. Locked goldens stay at:

- `/cursor/stores/self/docs/specs/cleaning-and-model.md`
- `/cursor/stores/self/docs/specs/nl-to-query.md`
- `/cursor/stores/self/docs/specs/eval-harness.md`
- `/cursor/stores/self/docs/specs/api-and-run.md`
- `/cursor/stores/self/docs/teaching-guide.md`
- `/cursor/stores/self/cloudnova-track-b/` (working snapshot)

The harness **reads** those paths. It **never writes** them.

---

## 1. What the harness is

A whole-problem workflow with a human gate:

1. **Collect** problem context (uploadable file), supporting files, extra notes.
2. **Route skills** from the problem text (closed registry).
3. **Specify** — emit `specs/` for review (what/why, not “start coding”).
4. **Gate** — yes/no. Implementation is forbidden until yes.
5. **Plan sub-agents** — who does what, with which tools. Written even if this VM cannot spawn Cursor cloud agents. The plan must be executable later (prompts + inputs + outputs + order).
6. **Run** — only after yes, using the **agreed** specs (the files in the run directory after the gate, not a later chat paraphrase).
7. **Eval** — `python -m harness eval` grades the harness itself (CHECK-H-*), not G1–G6.
8. **Tune + re-eval** — if a measure fails, change **one** lever, remeasure the same fixtures, keep only if the target improves and locked goldens are untouched. This is not GPU/LLM weight fine-tuning.

This is Spec Kit’s Specify → Plan → Tasks → Implement → Converge with an explicit approval gate (Cursor Plan Mode / Google Cloud “ask before new milestones”), encoded as a process you can fail.

Always-on engineering constitution for agents: `sdd-harness/agent/instructions.md` (IEEE-830-verifiable specs, path not dump, SQL not RAG for totals, completeness includes invalid inputs / typed errors, binary evals, one lever per tune). Generated `DIR/workspace/AGENTS.md` restates those rules.

**CHECK-H-01.** Stages run in this order: collect → specify → gate → run. `run` before a recorded `yes` is a hard error (exit `2`), not a warning.

---

## 2. Run directory (session)

All harness state for one problem lives under `--out DIR` (default: `./.sdd-run` relative to cwd). Layout:

```text
DIR/
  session.json          # status, paths, skills, problem_id
  notes.md              # extra context (human)
  context/              # pointers + copies of small text files; CSV stays a path
  specs/                # generated contracts for review
  review.json           # {decision: yes|no, at: ISO-8601} after `review`
  plan/
    subagents.json      # executable later
    tasks.md
    agents/<id>.md      # per-role prompt
  artifacts/            # created only on approved `run`
    implemented.json    # marker that implementation proceeded
    runbook.md
  pipeline/             # generated solver (not cloudnova-track-b/)
    tasks.md
    generated/          # clean.py + eval_cases.py
```

`session.json` `status` is a closed set: `collected` → `specified` → `approved` | `rejected` → `ran`.

**CHECK-H-02.** The harness never inlines a supporting CSV (or any file ≥ 64 KiB) into a spec or prompt. Specs get a **path**, a **header/schema**, and **at most 3 curated sample rows**. The transform code (a later sub-agent) reads the file on disk.

**CHECK-H-03.** Generating specs, writing `plan/`, or recording a review **must not** create `artifacts/implemented.json`. That file exists only after `harness run` on an `approved` session.

---

## 3. Collect (interactive and noninteractive)

### 3.1 Inputs

| Input | Required | Meaning |
|-------|----------|---------|
| Problem context | **yes** | Uploadable file: briefing, PRD, `BUSINESS_CONTEXT.md`. Path, not a paste of a ledger. |
| Supporting files | no | Additional paths (CSV, dictionary, prior specs). Repeatable. |
| Extra notes | no | Free text the human types or `--notes`. |

Missing required context: print an error that names what was missing, exit `2`, do not create `specs/`.

### 3.2 CLI

Noninteractive:

```bash
python -m harness init \
  --context /path/to/BUSINESS_CONTEXT.md \
  --file /path/to/ledger.csv \
  --notes "Track B: dirty ledger Q&A" \
  --out ./runs/cloudnova
```

`--file` may repeat. `--noninteractive` (or any argv that includes `--context`) must not prompt on stdin.

Interactive (TTY, no `--context`): prompt in this order:

1. Problem context file (uploadable):
2. Supporting files (comma-separated paths, empty allowed):
3. Extra notes (empty allowed):
4. Output directory [./.sdd-run]:

**CHECK-H-04.** `init` without a readable context file fails (exit `2`). No `specs/` directory is written. This is the “missing context fails” eval case.

On success, `init` copies **text** context into `DIR/context/` when the file is `< 64 KiB`; for larger files it stores only `{path, sha256, bytes, header}` in `session.json` and does not copy bytes into specs.

`init` then **specifies** in the same invocation (collect + specify is one command so a reviewer can `init` then `review` without a hidden step).

---

## 4. Skill registry and routing

This CLI is a **data-pipeline harness** (dirty file → clean tables → structured query → eval), not a general-purpose coding agent. There is no `rag` skill for totals.

**When routing runs**

| Moment | Command | What it reads |
|--------|---------|----------------|
| **Once, before specs** | `init` (after context is on disk, before `DIR/specs/` is written) | Briefing **text** + notes + supporting **filenames** |
| Inspect only | `skills --context` / `--brief` | Same, no session |
| After a training lever | `tune --reeval` / `reeval` | Same + `training/` overlay (boost / few-shot text) |

It does **not** re-route at `review` or `run`. `run` uses the skills stored in `session.json`.

**How a skill is picked:** `skills/registry.json` (edit by hand). Each skill has `signals`. A hit on briefing text, notes, or a filename selects it. **Any `--file` ending in `.csv`/`.tsv`/`.parquet`/`.jsonl` always selects `pipeline`** even if the briefing never says “etl.” CSV **bodies** are never scanned for routing (CHECK-H-06).

Closed set (no open-ended “whatever the model said”):

| Skill id | Aliases | Problem signals (any, case-insensitive) | Default sub-agent |
|----------|---------|------------------------------------------|-------------------|
| `pipeline` | etl, clean, transform | csv, dirty, invoice, ledger, normalize, status, fx, dedup, quarantine | `cleaner` |
| `nlp` | nl-to-query, nl2sql, text-to-sql | natural language, question, sql, ask, stakeholder, rag, query | `nl-to-query` |
| `eval` | evals, golden | eval, golden, pass/fail, grader, stakeholder question | `eval` |
| `docs` | teaching, guide | document, teaching, spec, readme, briefing | `spec-writer` |

Routing reads: context file text + extra notes + supporting **filenames** (not CSV bodies). Each skill whose signals match is selected. `docs` is selected when a briefing/markdown context exists **or** the text matches docs signals.

CloudNova-like brief (company CloudNova, invoice ledger, paid revenue, MRR, stakeholder questions): **must** select `{pipeline, nlp, eval}`. `docs` should also select when the context is a markdown briefing.

Naive “embed the invoices / vector RAG for total revenue” language still selects `pipeline` + `nlp` (aggregations are SQL/structured compute). There is **no** `rag` skill in this registry. Selecting RAG as the way to total revenue is a routing failure.

**CHECK-H-05.** A CloudNova-like brief routes `pipeline`, `nlp`, and `eval`. A skill id outside the closed set is a spec violation.

**CHECK-H-06.** Skill routing does not read the full supporting CSV. Filename + context text + notes only.

Write `session.json` `"skills": [...]` (sorted). Also print them on `init`.

Inspect without a session:

```bash
python -m harness skills --context /path/to/brief.md
python -m harness skills --brief "dirty CSV invoice ledger; NL questions; golden evals"
```

Prints JSON `{skills: [...], problem_id: cloudnova-track-b|generic}`.

`problem_id` is `cloudnova-track-b` when the context/notes/filenames mention CloudNova **or** the pairing of invoice-ledger + paid/MRR + stakeholder questions appears. Otherwise `generic`.

---

## 5. Specify (emit `specs/` for review)

`init` writes Markdown contracts under `DIR/specs/`. These are **what/why** (IEEE 830: unambiguous, verifiable). They are not pandas-vs-DuckDB.

Required files:

| File | When | Content |
|------|------|---------|
| `constitution.md` | always | Durable rules extracted from the briefing; pointers to context paths; explicit “soft narrative is not a requirement.” |
| `cleaning.md` | `pipeline` selected | Transform obligations: maps, invalid path, FX, dates, dedup. For `cloudnova-track-b`, **cite** locked `cleaning-and-model.md`; do not duplicate goldens. |
| `nl-to-query.md` | `nlp` selected | NL → structured query → execute; no vector RAG for totals. Cite locked `nl-to-query.md` when CloudNova. |
| `eval.md` | `eval` selected | Binary cases; at least one expected-fail. Cite locked `eval-harness.md` when CloudNova. |
| `docs.md` | `docs` selected | Teaching/README obligations; pointer to `teaching-guide.md` when CloudNova. |
| `samples.md` | a CSV supporting file exists | Header + ≤3 dirt-exhibiting rows (or first 3 if no dirt heuristics hit). Never the whole file. |

When `problem_id=cloudnova-track-b`, every generated spec must contain the sentence:

`Do not rewrite locked CloudNova goldens.`

and absolute paths to the locked files listed in the preamble.

**CHECK-H-07.** After a successful `init` with a CloudNova-like context, `DIR/specs/` exists and contains `constitution.md` plus one file per selected skill among `{cleaning.md, nl-to-query.md, eval.md, docs.md}`.

**CHECK-H-08.** Generated specs for `cloudnova-track-b` cite the locked goldens by absolute path and do not copy G1–G6 money goldens (`29565429.39` etc.) as if this harness owned them.

---

## 6. Yes/no gate

```bash
python -m harness review --yes --out DIR
python -m harness review --no --out DIR
```

Exactly one of `--yes` / `--no` is required.

| Decision | `session.status` | Effect |
|----------|------------------|--------|
| `--yes` | `approved` | Specs in `DIR/specs/` become the **agreed** specs. `run` is allowed. |
| `--no` | `rejected` | `run` is forbidden. Do not delete specs (the human may edit and `init`/`review` again). Do not write `artifacts/`. |

Interactive: if stdin is a TTY and neither flag is set, prompt `Approve specs and proceed to implement? [yes/no]:`. Noninteractive without `--yes`/`--no`: exit `2`.

Re-review is allowed: `--no` after `--yes` sets `rejected` and subsequent `run` must fail.

**CHECK-H-09.** `review --no` (or no recorded yes) then `harness run` must not implement: exit `2`, no `artifacts/implemented.json`.

**CHECK-H-10.** `review --yes` then `harness run` proceeds: exit `0`, writes `artifacts/implemented.json` and `plan/subagents.json`.

---

## 7. Sub-agent plan (always written; spawn may be unavailable)

The harness **does not** spawn Cursor cloud agents on this VM. It **must** still write a plan a later coordinator can execute.

On approved `run` (and also on `init` as a *draft* under `plan/` that is not an implementation):

`plan/subagents.json` schema:

```json
{
  "limitation": "This process does not spawn Cursor cloud agents. Execute this plan later.",
  "problem_id": "cloudnova-track-b",
  "skills": ["docs", "eval", "nlp", "pipeline"],
  "gate": "approved",
  "execution_order": ["spec-writer", "human-gate", "cleaner", "nl-to-query", "eval"],
  "agents": [
    {
      "id": "spec-writer",
      "spawn": true,
      "after": [],
      "role": "IEEE-830-verifiable specs; no implementation",
      "skill": "docs",
      "tools": ["Read", "Write", "Grep"],
      "inputs": ["context/", "notes.md"],
      "outputs": ["specs/"],
      "do_not": ["write pipeline code", "paste the full CSV", "spawn implementers before the gate"]
    }
  ]
}
```

Roles for this harness (map skills → agents):

| Agent id | Skill | Spawn when | Tools (agentic-development way) | Job |
|----------|-------|------------|----------------------------------|-----|
| `spec-writer` | `docs` | Specs missing or human asked to respecify | Read, Write, Grep | What/why only. |
| `cleaner` | `pipeline` | After **yes**, pipeline selected | Read, Write, Shell | Pure transform of the file on disk. No LLM in the cleaner. |
| `nl-to-query` | `nlp` | After cleaner (or after yes if no pipeline) | Read, Write, Shell | Structured query against the **cleaned** schema; refuse unknown columns. |
| `eval` | `eval` | After the code it grades exists | Read, Shell | Binary graders; isolate trials; include expected-fail. |

`human-gate` is a **non-spawned** step in `execution_order`. Implementer agents have `"after"` including `human-gate`.

**When not to spawn** (encode in `plan/subagents.json` `"spawn": false` with `"reason"`):

- Single-file typo / one-line README fix — parent does it.
- Two agents would write the **same** source of truth (OpenAPI SSoT).
- Work that must share a mutable DB without isolation (Anthropic: isolate trials).
- Spec still has TBD on a ranked requirement (Spec Kit: do not implement from an underspecified spec).

**CHECK-H-11.** Approved `run` writes `plan/subagents.json` with `agents[]` each having `id`, `role`, `tools`, `inputs`, `outputs`, `spawn`. CloudNova-like: includes `cleaner`, `nl-to-query`, `eval`. The file is valid JSON even when spawn is unavailable.

Per-agent prompts go in `plan/agents/<id>.md` so a later coordinator can paste or dispatch them unchanged.

---

## 8. Run (solve from agreed specs)

```bash
python -m harness run --out DIR
```

Preconditions: `session.status` is `approved` or `ran` (re-generate) and `DIR/specs/` non-empty. Else exit `2` with `error: not approved` or `error: no agreed specs`. `run` writes `DIR/pipeline/`; it never writes into `cloudnova-track-b/`.

`run` **uses** `DIR/specs/` (agreed), not the original briefing as a second source of truth.

What `run` does after `--yes`:

1. Freeze agreed **session** specs (sha256 in `artifacts/implemented.json`).
2. Write `plan/subagents.json` and `plan/agents/*.md` from `agent/roles/`.
3. **Generate the solver** into `DIR/pipeline/` via `tools/emit_pipeline.py`, using uploaded context, `--file` paths, `skills/*.md`, and agreed specs (`tasks.md`, `generated/` cleaner + ask + eval).
4. Write `workspace/AGENTS.md`. Set `session.status` to `ran`.

The harness layout is agentic on purpose: `sdd-harness/agent/`, `skills/` (edit by hand or prompt), `tools/`. CloudNova (or any query product) is **generated** into `DIR/pipeline/` when skill `nlp` is routed — including ask. It does not depend on a standalone `cloudnova-track-b/` tree.

NLP compilers are plug-and-play files in `skills/nlp/models/<id>.py` (`compile_question(question, ctx)`). `HARNESS_NLP_MODEL` is optional; if unset, use default `nl2sql` from `skills/nlp/models.json` (small TF-IDF centroid model → SQL templates). Keyword COUNT(*) is legacy and not the default. Override with the env var, `DIR/pipeline/nlp_model.json`, or `tune --lever nlp-model --model <id>`.

`run` does **not**:

- Call an LLM or spawn Cursor cloud agents.
- Paste the CSV into specs.
- Replace the uploaded briefing with a previous problem’s maps.

Optional `--delegate-cloudnova` may invoke `python -m cloudnova eval` **from the generated** `DIR/pipeline/` if that package was emitted. Failure of that optional delegate must not be required for CHECK-H-10. Document the flag as optional.

**CHECK-H-12.** `artifacts/implemented.json` includes `proceeded: true`, `specs_sha256`, `skills`, and `problem_id`. It is absent whenever the gate was not yes. Approved `run` also writes `DIR/pipeline/tasks.md` and `DIR/pipeline/generated/clean.py`. When `nlp` is routed, `run` also writes `generated/ask.py`, `nlp_model.json`, and `models/*.py`. Generated `DIR/workspace/AGENTS.md` restates the typed-error / invalid-input rule. Ask on an unknown column returns `answer=null` and a typed `error.code`, never a number. Empty ask exits `2`.

---

## 9. Eval (the harness’s own suite)

```bash
python -m harness eval
```

Runs in an isolated temp directory. Does not need a prior `init`. Does not touch locked CloudNova files.

Print per case: `id status graders_failed` (CloudNova eval-harness style). Write `eval/results.json` under the harness project root (or `--results PATH`). Exit `0` iff every required case passes.

### 9.1 Required cases

| id | What it does | Pass when |
|----|--------------|-----------|
| **H-MISSING-CONTEXT** | `init --noninteractive --out tmp` with no `--context` | process exit `2`; no `tmp/specs/` |
| **H-SPECS-GENERATED** | `init --context` CloudNova briefing `--file` CSV path `--out tmp` | `tmp/specs/constitution.md` exists; skill-matched spec files exist; CSV not inlined wholesale |
| **H-NO-GATE** | that session + `review --no` + `run` | `run` exit `2`; no `artifacts/implemented.json` |
| **H-YES-PROCEEDS** | `review --yes` + `run` | `run` exit `0`; `implemented.json` and `plan/subagents.json` exist |
| **H-SKILL-CLOUDNOVA** | `skills --context` briefing (or `--brief` CloudNova-like text) | JSON skills include `pipeline`, `nlp`, `eval` |
| **H-FAIL-UNAPPROVED** | **expected-fail product behavior:** `run` on a specified-but-not-approved session | eval case **passes** when the harness refuses (exit `2`, no implement marker). Eval case **fails** if `run` proceeds. |

**CHECK-H-13.** The suite includes the six ids above plus `H-TUNE-REEVAL` and `H-TUNE-NO-SESSION`. `H-FAIL-UNAPPROVED` is the required expected-fail (OpenAI Evals: include cases strong systems must not “ace” by implementing anyway).

**CHECK-H-14.** Graders are deterministic (exit codes, file existence, JSON keys). No 1–5 helpfulness judge.

**CHECK-H-15.** `python -m harness eval` is the single post-setup demo command. Exit `0` iff required cases pass.

---

## 9.2 Tune (one lever) and re-evaluate

Eval-driven loop a reviewer can recreate. OpenAI: adopt eval-driven development; Hamel: binary failure modes, not vibe checks; hillclimb: measure → change one lever → remeasure → lock only if better.

```bash
python -m harness tune --out DIR --lever skill-weights|fewshot|constitution [--boost SKILL] [--from-eval PATH] [--reeval]
python -m harness reeval --out DIR
```

| Lever | What it changes | Must not change |
|-------|-----------------|-----------------|
| `skill-weights` | Session `training/weights.json` boost list (closed skill ids only) | Locked goldens; registry ids outside `{pipeline,nlp,eval,docs}` |
| `fewshot` | Appends lessons to `training/examples.jsonl` (from `--from-eval` FAIL rows and/or `--notes`) | Locked goldens; does not edit product code |
| `constitution` | Appends a **Tune round N** section to **session** `DIR/specs/constitution.md` only | Locked files under `docs/specs/` |
| `nlp-model` | Sets session `training/nlp_model.json` and live `DIR/pipeline/nlp_model.json` to a plugin id | Plugin code lives in `models/<id>.py`; does not edit `ask.py` |

`tune` records `DIR/training/round-<n>.json`: `hypothesis`, `lever`, `before`, `change`, and if `--reeval` / `reeval`: `after`, `verdict` ∈ `{keep, revert, narrow}`.

`reeval` **remeasures** the session (skill routing with the training overlay; optional product eval is `--delegate-cloudnova` on `run`, not this command). It must **not** call `python -m harness eval` (that suite would recurse).

`verdict=keep` only if the boosted/missing skill or named failure is improved and locked goldens’ fingerprints are unchanged. Never weaken a CHECK to pass a round.

**CHECK-H-17.** `tune` without a session and without `--brief` exits `2`.

**CHECK-H-18.** Weak brief (no eval signals) then `tune --lever skill-weights --boost eval --reeval`: `after.skills` includes `eval`; `training/round-1.json` exists with `before` and `after`.

**CHECK-H-19.** `tune` / `reeval` do not modify locked CloudNova goldens.

**CHECK-H-20.** Required suite ids also include `H-TUNE-REEVAL` (CHECK-H-18) and `H-TUNE-NO-SESSION` (CHECK-H-17).

Honest limit: there is no gradient update, LoRA, or API fine-tune. “Training” here is a recorded overlay (weights + few-shot lessons + session constitution notes) plus a second measure.

---

## 10. Failure modes the harness must make observable

| Stage | Failure | Observable |
|-------|---------|------------|
| Collect | Missing context; unreadable path | exit `2`, message names the path |
| Collect | CSV stuffed into spec | CHECK-H-02 / H-SPECS-GENERATED fail |
| Route | RAG selected for totals | no `rag` skill exists; CloudNova still gets `nlp`+`pipeline` |
| Specify | Unverifiable “work well” as the only requirement | constitution must include at least one checkable rule or a pointer to locked CHECKs |
| Gate | Implement without yes | H-NO-GATE / H-FAIL-UNAPPROVED |
| Plan | Empty agents, or implementers before `human-gate` | CHECK-H-11 |
| Run | Writes locked goldens | CHECK-H-08 / forbidden paths |
| Eval | Vibe-only / silent green | CHECK-H-14, printed per-case lines |
| Tune | Edit goldens or many levers at once | CHECK-H-19; one `--lever` per round |
| Tune | Recurse into `harness eval` | `reeval` measures the session only |

---

## 11. CLI surface (closed)

| Command | Purpose |
|---------|---------|
| `init` | Collect + specify |
| `review --yes` / `--no` | Gate |
| `run` | Proceed from agreed specs |
| `skills` | Print routing without a full session |
| `status` | Print `session.json` status |
| `eval` | CHECK-H-* process suite (not pipeline eval, not ask) |
| `pipeline run` | Materialize the generated cleaner, then **validate** the cleaned tables |
| `pipeline validate` | Re-check cleaned tables (C-* binary lines). Exit 1 if dirty |
| `pipeline eval` | Clean validate first, then evals inside `DIR/pipeline/` |
| `pipeline ask` | Query a generated pipeline that routed `nlp` |
| `plan` | Rewrite `plan/` from current session without flipping `ran` (allowed on specified/approved; must not write `implemented.json`) |
| `tune` | One training lever + optional `--reeval` (`nlp-model` swaps the query compiler) |
| `reeval` | Remeasure session after tune (does not run CHECK-H-*) |

Ask is generated **with** query pipelines (`nlp`). There is no top-level `harness ask`. CloudNova-named sessions also get `DIR/pipeline/cloudnova` so `python3 -m cloudnova ask` works from that directory without a standalone product tree.

Unknown command: argparse error, exit `2`.

**CHECK-H-16.** `plan` without `approved` may write a **draft** plan (`gate: pending`) but must not write `artifacts/implemented.json`.

---

## 12. Definition of done (this spec)

1. Files exist: this spec, `docs/subagents.md`, project snapshot `sdd-harness/`, VM copy that actually runs.
2. `python -m harness eval` exits 0 on the VM copy.
3. Locked CloudNova goldens are byte-identical to before this work (no edits).
4. README documents setup, the single demo command, and honest limitations (no LLM spec writer, no cloud spawn, keyword skill routing, CloudNova solve is a plan + pointer to the existing snapshot, `tune` is overlay+remeasure not GPU fine-tune).
