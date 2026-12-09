# Track B — Run contract and definition of done

How a reviewer runs the system **after setup**, and what “done” means. No implementation in this file — only a testable contract. CHECK-R-* items fail the submission if unmet.

This track is **specs + a later implementation**. The implementation (when it exists) must satisfy this file and `cleaning-and-model.md`, `nl-to-query.md`, `eval-harness.md`.

---

## 1. Setup (not the single command)

Documented in README, bounded, no hidden GUI steps.

Required setup may include:

1. Python 3.11+ (or a pinned version in README).
2. `python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`
3. Point at the dirty CSV, defaulting to `data/cloudnova_invoices.csv` **or** the env var `CLOUDNOVA_CSV`.
4. Optional: `OPENAI_API_KEY` / equivalent **only** for the NL parser. The cleaner and the eval’s C-* cases **must work with the key unset**.

Forbidden as setup:

- Pasting the 5k-row CSV into a chat or notebook cell as the way to “load data”
- Manual Excel cleaning
- A cloud DB the reviewer cannot recreate from the repo + CSV
- Network calls inside the cleaner

**CHECK-R-01.** README lists setup commands that exit 0 on a clean machine with Python and pip. Missing CSV path is an error message, not a hang.

---

## 2. Single-command run (after setup)

After setup, **one** command must (a) materialize the cleaned store if missing, (b) run the required eval suite, (c) print a pass/fail summary, (d) exit `0` iff CHECK-E required cases pass.

```bash
python -m cloudnova eval
```

Accepted aliases (pick one, document it, do not require both): `make eval`, `./scripts/eval.sh`.

That command is the reviewer’s “did you do the work?” switch.

A second command is required for interactive ask (CLI **or** HTTP; **both** if time allows; **at least one** is mandatory):

### 2.1 CLI

```bash
python -m cloudnova ask "What was our total recognized revenue in USD for paid invoices in 2024?"
```

- Writes the JSON object in `nl-to-query.md` §2 to stdout (pretty JSON).
- Non-zero exit iff `error` is non-null **or** the cleaner failed.
- Must not print a bare number without `query` and `provenance`.

### 2.2 HTTP

```bash
python -m cloudnova serve --port 8000
```

```http
POST /ask HTTP/1.1
Content-Type: application/json

{"question": "How much have we given back in refunds?"}
```

**200** + JSON body on success (`error=null`).  
**400** + JSON body with `error.code` in the closed set when the question is unsupported/ambiguous.  
**500** only for unexpected crashes; must still be JSON, not an HTML traceback.

`GET /health` → `200` `{"ok": true, "invoices": 5000, "accounts": 3815}` after a successful clean.

**CHECK-R-02.** `python -m cloudnova eval` is documented as the single post-setup command and is implemented when Track B is built. Until then, this spec is the acceptance bar.

**CHECK-R-03.** `POST /ask` and/or `cloudnova ask` request/response schemas match §3. A response without `query.sql` on success fails.

---

## 3. HTTP/CLI JSON schema (normative)

Request:

```json
{ "question": "string, required, 1..2000 chars" }
```

Success: `nl-to-query.md` §2.  
Failure: `nl-to-query.md` §6.

**CHECK-R-04.** Empty `question`, missing body, or non-JSON → HTTP 400 / CLI exit 2, no model call required.

---

## 4. Artifacts the run must produce

On first eval or ask, persist (paths may be under `data/clean/`):

| Artifact | Role |
|----------|------|
| `invoices` table | 5000 rows, schema in cleaning spec §7.1 |
| `accounts` table | 3815 rows |
| `invoices_rejected` table | 0 rows on current CSV, file/table still exists |
| `eval/results.json` | Per-case id, pass, failed graders, response snapshot |

SQLite file `data/clean/cloudnova.db` is the default store so `query.sql` is literally executable:

```bash
sqlite3 data/clean/cloudnova.db "SELECT COUNT(*) FROM invoices;"
```

**CHECK-R-05.** After eval, that COUNT is 5000. `SELECT COUNT(*) FROM accounts` is 3815.

Do not commit the dirty 5k CSV if the license/brief says not to; do commit a **pointer** to the provided path and a checksum in README when implementing:

- Source used for goldens: `/cursor/stores/self/uploads/cloudnova_invoices (1).csv`
- Expected SHA-256 of that file must be recorded at implement time (CHECK-R-06: eval refuses to grade G1–G6 if the checksum mismatches, unless `--allow-dirty-csv`).

---

## 5. What “done” means (Track B)

Track B is **done** when all of the following are true. This is the acceptance checklist a later implementer (or reviewer) ticks. **Specs-only phase:** items 1–3 are done by the existence of these files; items 4–8 apply to the implementation phase.

### Specs-only (this delivery)

1. `docs/specs/cleaning-and-model.md` exists and contains maps, date rule, FX rule, dup rule, MRR, recognized revenue, and CHECK-C-*.
2. `docs/specs/nl-to-query.md` exists and requires `answer` + shown `query` + provenance.
3. `docs/specs/eval-harness.md` exists with G1–G6 locked numbers, at least one `expected_fail` case, and pass/fail graders.
4. `docs/specs/api-and-run.md` (this file) exists.

### Implementation phase (not this delivery)

5. `python -m cloudnova eval` exits 0 on the workspace CSV.
6. All CHECK-C, CHECK-Q, CHECK-E, CHECK-R that are automatable pass.
7. G-FAIL-SCHEMA refuses; G1 returns `29565429.39` with SQL that filters `status='paid'` and 2024.
8. README “Definition of done” quotes this section.

**CHECK-R-07.** A submission that implements code **before** these four spec files exist, or that ignores CHECK-C-09 (FX multiply), is not done even if the demo looks fluent.

---

## 6. Latency and offline

- C-* eval: no LLM, target < 30 s on 5k rows.
- G1–G6: one model call per question is allowed; timeout 60 s per case.
- If the API key is missing: C-* still pass; G1–G6 may skip **only** when `--offline` is passed, and the suite then exits `2` (not `0`) unless `--offline` was explicit. Default eval without a key **fails** G1–G6 rather than silently skipping (CHECK-R-08).

---

## 7. Decisions and failure modes

| Decision | Chosen | Why |
|----------|--------|-----|
| Eval is the single command | Reviewer does not have to guess which notebook cell | IEEE-style verifiable “done” |
| SQL shown on every ask | Stakeholder can see paid-vs-refunded | Briefing: cite how |
| Health reports 5000/3815 | Catches “forgot to dedup” | CHECK-C-11 |
| No LLM in cleaner | Reproducible goldens | CHECK-C-02 |

**Failure modes**

- Serve starts before clean → `/ask` 500. Required: lazy-clean on first request or refuse with `empty_schema`.
- Pandas prints `29565429.386307962` without 2-dp half-up → G1 fail.
- Docker-only run without a documented non-Docker path → CHECK-R-01 fail unless Docker is the documented single setup.
- Binding the NL model to raw CSV paths in the prompt (5k rows) → violates this spec and `nl-to-query.md` §1.

---

## 8. Out of scope for Track B run

- Auth, multi-tenant, streaming tokens.
- Writing back to the finance systems.
- Auto-fixing quarantined rows.
- Pushing to a remote git host as part of `eval`.
