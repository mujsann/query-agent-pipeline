# How I split the work

I split CloudNova across a few roles (spec writer, cleaner, NL→SQL, eval) instead of dumping the whole job into one prompt. The harness still writes a plan I can run later.

This sits next to `docs/teaching-guide.md`. It does not replace the Track B goldens. Citations below already live in `internal/research-ai-engineering.md`.

---

## 1. Why split at all

A spec is what the software must do before you can judge correctness. Informal natural language is “subject to interpretation and affected by the ambiguities, noise, and contradiction inherent in natural language.” ([Eiffel Design by Contract](https://www.eiffel.org/doc/eiffel/Design_by_Contract_and_Assertions)) IEEE 830 (via NRC) wants requirements **unambiguous** and **verifiable**. ([NRC quoting IEEE 830-1998](https://www.nrc.gov/docs/ml1300/ml13007a173.pdf))

Coding agents fail when you skip that and dump the whole job into one prompt. Osmani: “One common mistake is diving straight into code generation with a vague prompt.” Break work to “one function, one bug, one feature”; large one-shot generation produces “a jumbled mess.” ([Osmani](https://addyosmani.com/blog/ai-coding-workflow/)) Google Cloud: iterate a requirements doc, write tests that determine if generated code works, then an execution plan; **require approval before new plan milestones.** ([Google Cloud](https://cloud.google.com/blog/topics/developers-practitioners/five-best-practices-for-using-ai-coding-assistants)) Cursor: “The most impactful change you can make is planning before coding.” Plan Mode writes a plan with file paths and waits for approval. ([Cursor agent best practices](https://cursor.com/blog/agent-best-practices)) Google Antigravity: “Break complex problems into multiple requests”; vague prompts force guessed architecture and paths. ([Antigravity prompting](https://antigravity.google/docs/learn/prompting/))

GitHub Spec Kit makes the split a **phase sequence**, not a personality quiz: **Specify → Plan → Tasks → Implement → Converge.** Each phase writes a Markdown artifact for the next. `/speckit.specify` is what and why, not the tech stack. `/speckit.implement` runs `tasks.md`. `/speckit.converge` checks the codebase against spec, plan, and tasks. Do not implement from an underspecified spec (`/speckit.clarify`, `/speckit.analyze`). ([SDD](https://github.github.io/spec-kit/how-to/sdd.html), [home](https://github.github.io/spec-kit/), [quickstart](https://github.github.io/spec-kit/quickstart.html), [agentic SDD](https://github.github.io/spec-kit/reference/agentic-sdd.html))

OpenAPI: keep a **single source of truth**; do not duplicate the same contract in two generated files. ([OpenAPI best practices](https://learn.openapis.org/best-practices.html)) That is the coordination rule for sub-agents: **one owner per artifact**.

Anthropic’s eval vocabulary is the other coordination rule: isolate **trials** from shared state; grade **what was produced**, not the path. ([Demystifying evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)) Two cleaner agents sharing one mutable SQLite file are not “parallelism”; they are leaked state.

---

## 2. Four roles (skill → agent → tools)

The harness registry is closed: `pipeline`, `nlp` / nl-to-query, `eval`, `docs`. Pick skills from the **problem text** (briefing + notes + filenames), then assign **one** agent per skill. Tools are the agentic-development way: the parent names files and done-checks; the child uses tools to read those files. Do not paste the ledger. ([Cursor](https://cursor.com/blog/agent-best-practices), [Cursor rules](https://cursor.com/docs/context/rules), [Claude Code memory](https://code.claude.com/docs/en/memory))

### Spec writer (`docs`)

**Job.** Write IEEE-830-verifiable specs (what/why). Rank requirements. Encode invalid inputs. Stop before code.

**Tools.** `Read`, `Write`, `Grep`. Tag the briefing by path. Extract hard rules into `specs/`. Label soft story as soft.

**Not this agent.** Pipeline code, SQL against a live DB, “it seems like it’s working.”

**Done when.** Every ranked requirement has one interpretation and a check (`/speckit.checklist` as “unit tests for your requirements”). ([Spec Kit](https://github.github.io/spec-kit/reference/agentic-sdd.html)) Cucumber: an example without an observable `Then` is not an executable spec. ([Cucumber](https://cucumber.io/docs/), [Gherkin](https://cucumber.io/docs/gherkin/reference/))

**CloudNova.** Four contracts: cleaning schema, revenue/MRR, NL-to-query, evals — already locked under `docs/specs/`. The spec writer **cites** them; it does not rewrite goldens.

### Cleaner (`pipeline`)

**Job.** Pure function: dirty file on disk → cleaned tables. No LLM in the transform. Specify responses to **invalid** inputs (quarantine), not only the happy path. ([IEEE 830 completeness](https://www.nrc.gov/docs/ml1300/ml13007a173.pdf))

**Tools.** `Read` (path + schema + ≤3 dirt samples), `Write` (code + tests), `Shell` (`pytest` / `python -m … eval --unit`). Code reads the 5k rows. Chat does not. ([Rajkumar et al.](https://arxiv.org/html/2204.00498), [LangChain LLMs and SQL](https://www.langchain.com/blog/llms-and-sql), [OpenAI SQL cookbook](https://developers.openai.com/cookbook/examples/chatgpt/gpt_actions_library/gpt_action_sql_database.md))

**Not this agent.** Vector index over invoices. Invented columns. Pasting `head()` and calling it a dictionary. Default top-N samples hide dirt that appears later (LangChain: informative dirt at row 111). ([LangChain](https://www.langchain.com/blog/llms-and-sql)) BEAVER: user language vs stored variants — the same class as `Paid` / `Complete` / `success`. ([BEAVER](https://arxiv.org/html/2409.02038v1))

**Done when.** CHECK-C-* (or the generated `cleaning.md`) pass in an isolated process. Same CSV bytes → same tables. ([Anthropic isolate trials](https://www.anthropic.com/research/demystifying-evals-for-ai-agents))

### NL-to-query (`nlp`)

**Job.** Stakeholder English → **structured query** → **execute** on cleaned tables. Aggregations, joins, sums, sorts are SQL (or equivalent), not vector RAG. ([LlamaIndex SQL vs RAG](https://www.llamaindex.ai/blog/combining-text-to-sql-with-semantic-search-for-retrieval-augmented-generation-c60af30ec3b)) Ground on schema + few samples; schema hallucination is a spec failure. ([LangChain](https://www.langchain.com/blog/llms-and-sql))

**Tools.** `Read` (closed schema, dictionary, dirt samples), `Write` (compiler or prompt+guard), `Shell` (execute SQL, not “looks right”). OpenAI’s SQL cookbook: put the **schema** in instructions; **execute** SQL; answer from the result. ([SQL GPT actions](https://developers.openai.com/cookbook/examples/chatgpt/gpt_actions_library/gpt_action_sql_database.md)) LangChain’s `sql_db_schema` returns `CREATE TABLE` plus **3 rows**, not the table. ([SQL agent](https://docs.langchain.com/oss/python/langchain/sql-agent))

**Not this agent.** Embeddings for “total 2024 revenue.” Fluent SQL on a made-up column. Scoring only the number: three NeurIPS cases returned a factually correct answer from logically incorrect SQL. ([NeurIPS abstract](https://neurips.cc/virtual/2026/loc/atlanta/157927)) Florackis et al.: syntactically valid SQL can still be wrong. ([Florackis et al.](https://arxiv.org/html/2501.18197)) NL2SQL survey: syntax repair often misses **semantic** errors. ([NL2SQL survey](https://arxiv.org/html/2408.05109v4))

**Done when.** CHECK-Q-* : shown SQL re-executes to the answer; unknown columns refuse.

### Eval (`eval`)

**Job.** Binary pass/fail on real failure modes. OpenAI: evals despite nondeterminism; anti-pattern “Vibe-based evals: Using ‘it seems like it’s working’.” ([Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices)) Anthropic: a **harness** runs tasks, records steps, grades, aggregates; prefer deterministic graders. ([Demystifying evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)) Hamel: prefer **binary** pass/fail tied to failures, not 1–5 “helpfulness.” ([Your AI product needs evals](https://hamel.dev/blog/posts/evals/index.html), [LLM-as-judge](https://hamel.dev/blog/posts/llm-judge/index.html), [generic metrics](https://hamel.dev/blog/posts/evals-faq/should-i-use-ready-to-use-evaluation-metrics.html))

**Tools.** `Read` (suite file), `Shell` (runner). Grade number **and** query logic. Include **expected-fail** / over-refusal / hallucination cases. ([OpenAI Evals build-eval](https://raw.githubusercontent.com/openai/evals/main/docs/build-eval.md))

**Not this agent.** A judge that always predicts Pass. RAGAS faithfulness as a certificate of Q1 (faithfulness is vs *retrieved* context, not vs the revenue contract). ([RAGAS faithfulness](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/faithfulness/)) Shared state across trials. ([Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents))

**Done when.** Suite prints per-case `id status graders_failed`; exit `0` iff required cases pass; at least one expected-fail is in the suite.

**Tune then re-eval (same agent, not a fifth spawn).** If a case fails, do **not** spawn a “training agent.” The parent changes **one** lever (`python -m harness tune --lever skill-weights|fewshot|constitution`) and **remeasures the same fixtures** (`python -m harness reeval`). Keep only if the target improves and locked goldens are untouched. That is eval-driven development, not GPU/LoRA fine-tuning. ([OpenAI evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices), [Hamel](https://hamel.dev/blog/posts/evals/index.html), [Anthropic isolate trials](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)) Never weaken a CHECK to pass a round.

---

## 3. Execution order (including the human)

```text
spec-writer  →  human-gate  →  cleaner  →  nl-to-query  →  eval  →  (tune one lever → reeval)*
```

`human-gate` is **not** a spawned agent. Google: you stay in control of plan milestones. ([Google Cloud](https://cloud.google.com/blog/topics/developers-practitioners/five-best-practices-for-using-ai-coding-assistants)) Cursor Plan Mode waits for approval. ([Cursor](https://cursor.com/blog/agent-best-practices)) OpenAI GPT-5.6: define what the request authorizes; stop before destructive or scope-expanding actions. ([GPT-5.6 guidance](https://developers.openai.com/api/docs/guides/prompt-guidance-gpt-5p6)) Spec Kit: custom checklist `[x]` means a reviewer approved *requirements quality*, “not completed implementation work.” ([agentic SDD](https://github.github.io/spec-kit/reference/agentic-sdd.html))

The process harness records this as `review --yes` / `--no`. Implementer agents list `"after": ["human-gate"]`.

Willison’s golden rule still applies **after** spawn: do not commit code you could not explain; do not file PRs you have not reviewed (including the agent’s PR description). ([Vibe coding](https://simonwillison.net/2025/Mar/19/vibe-coding/), [anti-patterns](https://simonwillison.net/guides/agentic-engineering-patterns/anti-patterns/)) Osmani: the LLM is a junior; you are the senior. ([Osmani](https://addyosmani.com/blog/ai-coding-workflow/)) Anthropic: the person who approves the merge has the last word; if a CLAUDE.md line keeps failing, it belongs in a **hook or test**. ([Claude Code best practices](https://code.claude.com/docs/en/best-practices)) Cursor: Stop a wrong-direction run; read the diffs. ([Cursor](https://cursor.com/blog/agent-best-practices))

User chat overrides project files — then write the decision into the spec so the next session does not regress. ([AGENTS.md](https://agents.md/))

---

## 4. When NOT to spawn

Spawn is a cost: extra context windows, extra chances to fork the source of truth, extra unreviewed diffs.

**Do not spawn when:**

1. **The work is one edit the parent already understands.** Osmani’s unit of work is “one function, one bug, one feature” — not “one agent per line.” ([Osmani](https://addyosmani.com/blog/ai-coding-workflow/))
2. **The spec is still underspecified** (TBD on paid, FX, MRR, ambiguous dates). Spec Kit: clarify *into* `spec.md`; do not implement. ([agentic SDD](https://github.github.io/spec-kit/reference/agentic-sdd.html))
3. **Two agents would own the same artifact.** OpenAPI: newcomers will not know which spec is in use if you duplicate. ([OpenAPI](https://learn.openapis.org/best-practices.html)) One cleaner. One eval suite. One constitution.
4. **Trials would share mutable state.** Anthropic: isolate trials; leaked git history or a shared DB inflates scores. ([Demystifying evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents))
5. **You would only add noise.** Cursor: including irrelevant files “can confuse the agent about what’s important.” Long threads accumulate noise. ([Cursor](https://cursor.com/blog/agent-best-practices)) A sub-agent that receives the briefing *and* a paraphrased “paid means paid” *and* the full CSV has two sources of truth and a lost-in-the-middle dump. ([Gao et al. RAG survey](https://arxiv.org/html/2312.10997v4), [Willison / Karpathy on context engineering](https://simonwillison.net/2025/Jun/27/context-engineering/))
6. **The parent can run a deterministic tool.** Anthropic: markdown instructions are non-deterministic; hooks, deny rules, and tests are deterministic. ([Claude Code](https://code.claude.com/docs/en/best-practices)) Do not spawn an “eval agent” to eyeball JSON when `python -m harness eval` exists.
7. **You cannot review the output.** Willison: unreviewed agent PRs. If you will not read the cleaner diff, do not spawn the cleaner. ([anti-patterns](https://simonwillison.net/guides/agentic-engineering-patterns/anti-patterns/))

The harness encodes this as `"spawn": false` plus a `"reason"` on that agent in `plan/subagents.json`.

---

## 5. Failure modes (sub-agent edition)

| Mode | What it looks like | Source | Mitigation |
|------|--------------------|--------|------------|
| One-shot sprawl | Single agent writes cleaner + SQL + README + “evals” in one turn | Osmani; Cursor plan-first; Spec Kit phases | Phase artifacts; gate before implementers |
| Duplicate SSoT | Spec writer and cleaner both invent `status` maps | OpenAPI SSoT; Eiffel document sync problem | One constitution; cleaner implements maps, does not author them |
| Context dump | Sub-agent prompt contains 5k CSV rows | Rajkumar (3 rows peak); LangChain; Cursor tag-don’t-paste | Path + dictionary + ≤3 dirt rows |
| Hidden dirt | Samples are a clean `head()` | LangChain row 111; BEAVER instance linking | Curate samples from known issues |
| RAG for totals | “Q&A over invoices” embeddings for Q1 | LlamaIndex aggregation split; Li et al. retrieval ≠ attribution | No `rag` skill for aggregations; NL agent must emit SQL |
| Schema hallucination | `WHERE sales_owner = …` | LangChain; BEAVER 39% wrong tables/columns | Closed schema; eval expected-fail |
| Lucky number | Correct USD, wrong SQL | NeurIPS abstract; Florackis | `grade_number ∧ grade_logic` |
| Vibe eval | “Looks good”; 1–5 helpfulness | OpenAI eval anti-patterns; Hamel | Binary suite; expected-fail |
| Shared state | Eval agent reads the previous trial’s answer | Anthropic isolate trials | Fresh process per case |
| Unreviewed merge | Convincing PR text, wrong FX | Willison; Osmani; Anthropic last word | Human gate; you explain the diff |
| Contradictory instructions | Briefing vs stale rule vs chat | GPT-5.6 contradictions; AGENTS.md override | Chat wins *then* write into spec |
| Lost in the middle | Constitution + CSV + six goldens + logs in one prompt | Gao et al. | Each agent gets *its* slice |

Retrieval is not attribution: answers **and** citations can be hallucinated. ([Li et al.](https://arxiv.org/html/2311.03731v2)) A RAG answer that cites three invoice chunks as “total revenue” can be locally faithful and globally wrong. ([RAGAS faithfulness](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/faithfulness/), [LlamaIndex](https://www.llamaindex.ai/blog/combining-text-to-sql-with-semantic-search-for-retrieval-augmented-generation-c60af30ec3b))

---

## 6. What the harness emits (even without spawn)

This VM may not spawn Cursor cloud agents. That is not an excuse to skip the split. The process harness writes:

- `plan/subagents.json` — `execution_order`, per-agent `tools` / `inputs` / `outputs` / `spawn`
- `plan/agents/<id>.md` — a prompt a later coordinator can dispatch unchanged
- `plan/tasks.md` — Spec Kit–shaped tasks after the gate
- `workspace/AGENTS.md` — short durable rules + paths ([AGENTS.md](https://agents.md/), [Cursor rules](https://cursor.com/docs/context/rules), [CLAUDE.md as memory not config](https://code.claude.com/docs/en/best-practices))

Those files **are** the executable plan. A later parent runs them in order, with `human-gate` in the middle (`harness review --yes`).

Prompt shape for each agent (Goal · Context paths · Constraints · Done when): ([OpenAI prompting](https://developers.openai.com/api/docs/guides/prompt-engineering), [ChatGPT Learn](https://learn.chatgpt.com/guides/best-practices), [Antigravity](https://antigravity.google/docs/learn/prompting/), [Anthropic prompting](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices))

```text
Goal: <one role>
Context: @<paths this role needs>  (not the full CSV)
Constraints: leave locked goldens untouched; do not spawn the next role
Done when: <named CHECK-* or a command that exits 0>
```

Negative constraints belong in the prompt (“leave `docs/specs/cleaning-and-model.md` untouched”). End with a runnable check. Stop a drifting turn. ([Antigravity](https://antigravity.google/docs/learn/prompting/), [Cursor](https://cursor.com/blog/agent-best-practices))

---

## 7. CloudNova mapping (first problem)

| Skill | Agent | After gate? | Tools | Points at |
|-------|-------|-------------|-------|-----------|
| `docs` | spec-writer | no (before gate) | Read, Write, Grep | `uploads/BUSINESS_CONTEXT (1).md`; emit run `specs/` that **cite** locked goldens |
| `pipeline` | cleaner | **yes** | Read, Write, Shell | CSV **path**; `cleaning-and-model.md` |
| `nlp` | nl-to-query | yes, after cleaner | Read, Write, Shell | `nl-to-query.md`; cleaned schema only |
| `eval` | eval | yes, last | Read, Shell | `eval-harness.md`; `python -m cloudnova eval` |

If a snapshot already satisfies the goldens (`/cursor/stores/self/cloudnova-track-b`), do **not** spawn a second cleaner to “improve” G1. Converge against the spec; do not fork the number. That is OpenAPI SSoT plus Willison’s “do not commit what you cannot explain” applied to a finished tree.

---

## 8. First 30 minutes (sub-agent version)

Still not unsupervised sprawl. ([Osmani](https://addyosmani.com/blog/ai-coding-workflow/), [Willison](https://simonwillison.net/2025/Mar/19/vibe-coding/), [Cursor](https://cursor.com/blog/agent-best-practices), [Anthropic](https://code.claude.com/docs/en/best-practices))

1. Collect paths (briefing, CSV path, notes). Do not paste the CSV.
2. Route skills from the text. CloudNova-like must get `pipeline` + `nlp` + `eval`.
3. Spec writer only — or the harness `init` templates — until `review --yes`.
4. Then cleaner, then NL, then eval, each with its own prompt file and done-check.
5. If you cannot name the CHECK an agent will fail, you are not ready to spawn it.
