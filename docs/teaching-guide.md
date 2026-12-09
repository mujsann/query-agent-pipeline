# CloudNova Track B — How to use AI on this take-home

You are a strong engineer. The job is not “chat until revenue looks plausible.” The job is to make a dirty ~5k-row invoice ledger answerable, with rules you can test.

This guide is the first-pass method. It does **not** implement the pipeline and it does **not** replace the Track B specs (those belong under `docs/specs/` when you write them). Each lesson is a cited practice. Then you apply it to CloudNova.

**Files you already have**

- Briefing (rules + dictionary + stakeholder questions): `uploads/BUSINESS_CONTEXT (1).md` — treat this as `BUSINESS_CONTEXT.md`.
- Ledger: `uploads/cloudnova_invoices (1).csv` (~5k rows). Point at the path. Do not paste it.

---

## 1. Upload and frame context: paths, sample, dictionary — not the CSV

### Lesson

Give the model **pointers**, not a dump.

Cursor: tag the file you know; let the agent read it. Tagging extra files “can confuse the agent about what’s important.” Do not copy-paste whole prior chats. ([Cursor agent best practices](https://cursor.com/blog/agent-best-practices))

Cursor rules: a mention like `@migration-template.sql` tells the agent where to look; contents are **not** inlined. “Reference files instead of copying their contents. This keeps rules short and prevents them from becoming stale.” Put only always-on facts in the rule body. ([Cursor rules](https://cursor.com/docs/context/rules))

Anthropic: write down what is **not** in the repo (decisions, “never read this”). CLAUDE.md “works best when it only holds what Claude couldn’t work out from the code itself.” Keep it short. ([Claude Code best practices](https://code.claude.com/docs/en/best-practices), [memory](https://code.claude.com/docs/en/memory))

OpenAI: include only necessary context; put extra data near the end of the prompt; strip repeated instructions; check for contradictions. ([Prompt engineering](https://developers.openai.com/api/docs/guides/prompt-engineering), [GPT-5.6 guidance](https://developers.openai.com/api/docs/guides/prompt-guidance-gpt-5p6))

Google: an effective prompt names **Goal, Scope and inputs (files/modules/logs), Constraints, Verification**. Vague prompts force the agent to guess paths and edge cases. ([Antigravity prompting](https://antigravity.google/docs/learn/prompting/))

Context engineering is “filling the context window with just the right information for the next step” (Karpathy, via Willison) — RAG, tools, state — not a paste of everything. Osmani: “selectively include just the portions of code relevant to the task.” ([Willison](https://simonwillison.net/2025/Jun/27/context-engineering/), [Osmani](https://addyosmani.com/blog/ai-coding-workflow/))

**Do not paste thousands of CSV rows.** LangChain, following Rajkumar et al. (2022): `CREATE TABLE` plus example rows in a `SELECT` helps; **3 rows was optimal**; more database content can **decrease** accuracy. Analysts do not read thousands of rows at once — they take top-K or summary stats. ([LangChain LLMs and SQL](https://www.langchain.com/blog/llms-and-sql), [Rajkumar et al.](https://arxiv.org/html/2204.00498))

OpenAI’s SQL cookbook: put the **schema / column dictionary** in instructions; **execute SQL against the database**; use the result to answer. Do not stuff table rows into the model. ([SQL GPT actions](https://developers.openai.com/cookbook/examples/chatgpt/gpt_actions_library/gpt_action_sql_database.md))

LangChain’s `sql_db_schema` tool returns `CREATE TABLE` plus **3 rows**, not the table. ([SQL agent](https://docs.langchain.com/oss/python/langchain/sql-agent))

If the first rows are uninformative, **manually pick samples that show the dirt** (`custom_table_info`). For sensitive data, mock it. LlamaIndex: retrieve *relevant* rows, not “just the first k rows.” ([LangChain](https://www.langchain.com/blog/llms-and-sql), [LlamaIndex text-to-SQL](https://developers.llamaindex.ai/python/examples/workflow/advanced_text_to_sql/))

Stuffing more retrieved text is not more accuracy. Excess context adds noise; models “tend to only focus on the beginning and end of long texts” (lost-in-the-middle). ([Gao et al. RAG survey](https://arxiv.org/html/2312.10997v4))

**Keep one source of truth per concern.** OpenAPI: “always keep a single source of truth, i.e., information should not be duplicated in different places.” If a generated spec and a hand-edited spec both exist, newcomers will not know which is in use. ([OpenAPI best practices](https://learn.openapis.org/best-practices.html)) Durable rules live in a short project file (Cursor rules / CLAUDE.md / AGENTS.md / Spec Kit constitution). Sample rows are a bounded illustration. The dirty file stays on disk for **code** to parse.

### What you do on CloudNova

1. **Point, don’t paste.** In the first prompt, tag:
   - `@uploads/BUSINESS_CONTEXT (1).md`
   - `@uploads/cloudnova_invoices (1).csv` as a **path** (“read schema + a few rows; do not load the whole file into the prompt”).
2. **Split four artifacts** (do not soup them into one blob):
   - **Durable rules** — paid-only revenue, FX, annual = 10 months, MRR formula, refunds net. These go in a spec / constitution / short agent-instructions file the model re-reads by path. ([Cursor rules](https://cursor.com/docs/context/rules), [Spec Kit constitution](https://github.github.io/spec-kit/quickstart.html))
   - **Data dictionary** — one line per column: name, type, dirty variants, description. Copy the briefing’s column table; add types and “counts as revenue?” for `status`. ([OpenAI SQL cookbook](https://developers.openai.com/cookbook/examples/chatgpt/gpt_actions_library/gpt_action_sql_database.md))
   - **Curated sample (~3 rows)** that *exhibits* dirt named in the briefing, not a clean `head()`. LangChain’s default top-3 missed slash-separated dirt at row 111. ([LangChain](https://www.langchain.com/blog/llms-and-sql))
   - **Full CSV on disk** — the transform code reads this. Chat never should.
3. **Pick samples that show the briefing’s dirt**, for example (illustrative — inspect the file yourself and replace if better rows exist):
   - amount as `"$4,900.00"` + status `completed`
   - refund as `"$-4,900.00"` / `REFUND`
   - email `_at_`, currency suffix in amount, `05-01-2024`-style ambiguous date if present
4. **Do not** paste `BUSINESS_CONTEXT.md` into every later prompt. Tag it. Extract hard rules into the spec so they are testable (next section). Soft narrative (“stitched from three systems”) stays labeled as context, not as a requirement.

---

## 2. Write testable specs — then plan — then tasks — then code

### Lesson

**A spec says what the software must do, before you can judge correctness.** Informal natural language is “subject to interpretation and affected by the ambiguities, noise, and contradiction inherent in natural language.” ([Eiffel Design by Contract](https://www.eiffel.org/doc/eiffel/Design_by_Contract_and_Assertions))

IEEE Std 830-1998, as quoted by NRC RG 1.172: an SRS should be **correct, unambiguous, complete, consistent, ranked for importance and/or stability, verifiable, modifiable, and traceable.** Unambiguous = one interpretation. Verifiable = a finite, cost-effective check that the product meets the requirement. ([NRC quoting IEEE 830-1998 clause 4.3](https://www.nrc.gov/docs/ml1300/ml13007a173.pdf))

Note: 830-1998 is widely reported as superseded by ISO/IEC/IEEE 29148; use the NRC quote as public text, not as a claim that 830 is the current IEEE standard.

**Non-verifiable:** “shall work well,” “good human interface,” “usually” meeting a latency bound. Rewrite with measurable quantities (e.g. output within 20 s 60% of the time and within 30 s 100% of the time). ([IEEE-830 teaching notes](https://web.njit.edu/~joelsd/capstone/Standards%20for%20Writing%20Requirements.pdf)) Completeness includes specifying responses to **invalid** as well as valid inputs. ([NRC / IEEE 830](https://www.nrc.gov/docs/ml1300/ml13007a173.pdf))

**Spec as source of truth.** Design by Contract puts the specification in the software so it is checkable at runtime and “eliminates the document synchronization problem.” “If we don't state what a module should do, there is little likelihood that it will do it.” The spec is “a good basis for systematic testing and debugging.” ([Eiffel DbC](https://www.eiffel.org/doc/eiffel/Design_by_Contract_and_Assertions), [Meyer](https://archive.eiffel.com/doc/manuals/technology/contract/))

OpenAPI: **design-first**, then keep a **single source of truth**. The description is a first-class source file that can drive boilerplate, unit tests, and docs — “among the first files to be committed.” CI should catch drift. ([OpenAPI best practices](https://learn.openapis.org/best-practices.html), [What is OpenAPI](https://openapis.org/what-is-openapi/))

Cucumber: Gherkin is “unambiguous executable specification.” “In addition to being a specification and documentation, an example is also a test.” Feature files live in source control; step definitions “hard-wire the specification to the implementation.” Scenarios without an observable `Then` are not executable. ([Cucumber](https://cucumber.io/docs/), [Gherkin reference](https://cucumber.io/docs/gherkin/reference/))

**Spec Kit (GitHub):** specifications become executable and generate implementations rather than discarded scaffolding. Process: **Specify → Plan → Tasks → Implement → Converge.** Each phase writes a Markdown artifact for the next. `/speckit.specify` is **what and why**, not the tech stack. `/speckit.checklist` is “unit tests for your requirements” (complete, clear, unambiguous, consistent). `/speckit.implement` runs `tasks.md`. `/speckit.converge` checks the codebase against spec, plan, and tasks. `/speckit.clarify` asks up to five questions about underspecified areas. `/speckit.analyze` is read-only conflict/gap reporting. Do not implement from an underspecified spec. ([SDD](https://github.github.io/spec-kit/how-to/sdd.html), [home](https://github.github.io/spec-kit/), [quickstart](https://github.github.io/spec-kit/quickstart.html), [agentic SDD](https://github.github.io/spec-kit/reference/agentic-sdd.html)) Spec Kit labels parts of this experimental; classical DbC / OpenAPI-first / Cucumber remain the stronger backbone for “spec as source of truth.”

**Plan before code.** Osmani: “One common mistake is diving straight into code generation with a vague prompt.” Brainstorm a detailed spec, then a step-by-step plan, **before any actual code**; compile `spec.md` with requirements, architecture, data models, testing strategy. Break work to “one function, one bug, one feature.” ([Osmani](https://addyosmani.com/blog/ai-coding-workflow/)) Google Cloud: iterate a requirements doc, write tests that determine if generated code works, then an execution plan; **require approval before new plan milestones.** ([Google Cloud](https://cloud.google.com/blog/topics/developers-practitioners/five-best-practices-for-using-ai-coding-assistants)) Cursor: “The most impactful change you can make is planning before coding.” Plan Mode researches, asks questions, writes a plan with file paths, and waits for approval. ([Cursor](https://cursor.com/blog/agent-best-practices))

### What you do on CloudNova

Write specs under `docs/specs/` (this guide does not write them for you). Four contracts, each IEEE-830-verifiable. Rank them: revenue correctness > transform completeness > NL-to-query coverage > nice-to-have narrative.

**A. Cleaning schema (transform spec)** — observable outputs, including invalid inputs:

- `status` → canonical `{paid, pending, failed, refunded, void}` using the briefing table (`Complete`/`success` → `paid`, etc.). Unmapped values: **reject or quarantine** (state which), never silently treat as paid.
- `plan` → `{starter, pro, enterprise}` including `Professional` / `Tier 2` / `Tier 3`. Unmapped: explicit rule.
- `billing_cycle` → `{monthly, annual}` including `yearly` / `annually`.
- `amount` parse: `$4,900.00`, `31432`, `1,200.00 EUR`, negatives. Output: numeric **in invoice currency**, then USD via fixed FX `EUR→USD 1.08`, `GBP→USD 1.27`.
- Dates: list accepted formats; **document the `05-01-2024` rule** (day-first vs month-first vs “ambiguous → drop from dated aggregates”). Completeness = you specified the invalid path. ([IEEE 830 completeness](https://www.nrc.gov/docs/ml1300/ml13007a173.pdf))
- Near-dupes on `invoice_id`: **which row wins** (e.g. paid > refunded > pending; or latest parsed date). Full duplicates: drop.
- `churned` boolean map: `true/TRUE/Yes/1/Y` vs `false/FALSE/No/0/N`.

A requirement like “clean the CSV well” is not verifiable. “Given status `Complete`, canonical is `paid`” is.

**B. Revenue / MRR rules (business contract)** — put these in the spec so they are checkable, not in chat folklore ([Meyer](https://archive.eiffel.com/doc/manuals/technology/contract/)):

- Recognized revenue: status normalizes to **`paid` only**. `pending`/`failed`/`void` = 0. `refunded` = **negative, nets**.
- Invoice amount: local currency → USD with the FX above.
- Annual invoices bill **10 months, not 12**.
- MRR for an active subscription: `list_price[plan] × seats × (1 − discount_pct/100)` in USD. List: Starter `$49`, Pro `$99`, Enterprise `$299`. **Do not fold the annual lump into MRR.**
- Every metric names grain (invoice vs account), filters, and FX.

**C. NL-to-query** — what the system must do, not which library:

- Ground generation on the dictionary + 3 dirt samples, then **execute** against cleaned tables. ([OpenAI SQL cookbook](https://developers.openai.com/cookbook/examples/chatgpt/gpt_actions_library/gpt_action_sql_database.md), [LangChain](https://www.langchain.com/blog/llms-and-sql))
- Aggregations, joins, sums, sorts → **SQL (or equivalent structured compute), not vector RAG.** ([LlamaIndex](https://www.llamaindex.ai/blog/combining-text-to-sql-with-semantic-search-for-retrieval-augmented-generation-c60af30ec3b))
- Schema hallucination is a spec failure: unknown columns must not execute. ([LangChain](https://www.langchain.com/blog/llms-and-sql))
- Ambiguous questions: refuse or ask, with a recorded behavior. That is an eval case, not a vibe.

**D. Evals as acceptance** — each stakeholder question becomes an example that is also a test ([Cucumber](https://cucumber.io/docs/)). “The Q&A should work well” is IEEE-non-verifiable. “Question 1: paid-only, USD, 2024 invoice_date per documented parse, refunds netted; query logic and number both pass” is.

**Workflow with the agent (do this order):**

1. `/specify` (or paste a `spec.md`): what/why for A–D. Not pandas vs DuckDB yet. ([Spec Kit](https://github.github.io/spec-kit/how-to/sdd.html))
2. Clarify underspecified bits (ambiguous dates, dupe winner) — max a handful of decisions, write them **into the spec**. ([`/speckit.clarify`](https://github.github.io/spec-kit/reference/agentic-sdd.html))
3. Checklist: every requirement has one interpretation and a check. ([Spec Kit checklist](https://github.github.io/spec-kit/reference/agentic-sdd.html))
4. **Plan** with file paths. Approve before code. ([Cursor](https://cursor.com/blog/agent-best-practices), [Osmani](https://addyosmani.com/blog/ai-coding-workflow/), [Google Cloud](https://cloud.google.com/blog/topics/developers-practitioners/five-best-practices-for-using-ai-coding-assistants))
5. `tasks.md` then implement one slice (e.g. status normalize + tests) — not the whole app in one shot. ([Osmani](https://addyosmani.com/blog/ai-coding-workflow/))
6. Converge: codebase vs spec/plan/tasks, not “the agent said it looks good.”

---

## 3. Prompt, set context, and override the model

### Lesson — how to prompt

Treat the model as a brilliant new hire who lacks your context. If a colleague with no extra context cannot follow the prompt, the model cannot either. Add **why**. Number steps when order matters. Explicitly ask for extra work (tests, edge cases) if you want it. ([Anthropic prompting](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices))

Default prompt shape: **Goal · Context (files, folders, docs, examples, errors) · Constraints · Done when** (e.g. tests passing). Plan first on complex work. Treat prompts as versioned application code. ([OpenAI prompting](https://developers.openai.com/api/docs/guides/prompting), [ChatGPT Learn](https://learn.chatgpt.com/guides/best-practices), [prompt engineering](https://developers.openai.com/api/docs/guides/prompt-engineering))

Google: state **negative** constraints (“leave X untouched”). End with a **runnable check** (`pytest`, a SQL assertion). Stop a drifting turn early. ([Antigravity prompting](https://antigravity.google/docs/learn/prompting/))

**Project instruction files** (pick one stack; keep it short):

- `AGENTS.md`: README for agents — overview, build/test, style, security. Closest file wins; **explicit user chat overrides everything.** ([agents.md](https://agents.md/))
- `CLAUDE.md`: persistent memory, **not** enforced config. Commands, conventions, anything you corrected twice. Hooks/deny rules/tests are deterministic; markdown is not. ([Claude Code](https://code.claude.com/docs/en/best-practices))
- Cursor `.cursor/rules` (`.mdc`) or `AGENTS.md`. Add a rule only when the agent repeats a mistake. Do not paste style guides (use a linter). ([Cursor rules](https://cursor.com/docs/context/rules))

Put stable domain rules in those files; put task-specific data in the user turn. ([OpenAI](https://developers.openai.com/api/docs/guides/prompt-engineering))

### Lesson — when you override

You are accountable. Osmani: never blindly trust LLM output; treat it as a junior — read, run, test. “I am the senior dev; the LLM is there to accelerate me, not replace my judgment.” ([Osmani](https://addyosmani.com/blog/ai-coding-workflow/))

**Willison’s golden rule:** do not commit code you could not **explain exactly** to someone else. Do not file PRs you have not reviewed; review the agent’s PR description too — agents write convincing ones. ([Vibe coding](https://simonwillison.net/2025/Mar/19/vibe-coding/), [anti-patterns](https://simonwillison.net/guides/agentic-engineering-patterns/anti-patterns/))

Cursor: Stop a wrong-direction run. “AI-generated code can look right while being subtly wrong. Read the diffs.” Ask for plans and explanations; push back. Typed languages, linters, tests = verifiable goals. ([Cursor](https://cursor.com/blog/agent-best-practices))

Anthropic: the person who approves the merge has the last word. Prompts cannot guarantee invariants. If you keep shouting in CLAUDE.md and it still misses, that line belongs in a **hook or test**. ([Claude Code](https://code.claude.com/docs/en/best-practices))

Google: you stay in control of plan milestones. ([Google Cloud](https://cloud.google.com/blog/topics/developers-practitioners/five-best-practices-for-using-ai-coding-assistants)) OpenAI: define what the request authorizes; stop before destructive or scope-expanding actions. ([GPT-5.6](https://developers.openai.com/api/docs/guides/prompt-guidance-gpt-5p6))

### Lesson — RAG vs SQL for this domain

SQL is “extremely expressive” for aggregations, joins, sorts. Vector stores “are less suited for queries that involve aggregations, joins, sums, etc.” RAG-shaped: “Tell me about the historical museums in Berlin.” SQL-shaped: “What is the average population of cities in North America?” ([LlamaIndex](https://www.llamaindex.ai/blog/combining-text-to-sql-with-semantic-search-for-retrieval-augmented-generation-c60af30ec3b))

Retrieval is not attribution. Answers **and** citations can be hallucinated. ([Li et al.](https://arxiv.org/html/2311.03731v2)) RAGAS faithfulness only asks whether claims are supported by *retrieved* context — not whether you should have run SQL. A RAG answer that cites three invoice chunks as “total revenue” can be locally faithful and globally wrong. ([RAGAS faithfulness](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/faithfulness/))

### What you do on CloudNova

**Prompt skeleton (copy and fill):**

```text
Goal: Specify (not implement) paid-revenue USD for 2024 from the CloudNova ledger.

Context: @uploads/BUSINESS_CONTEXT (1).md (hard rules only).
Column dictionary: [path or inline table].
Sample rows: the 3 dirt rows, not the CSV.
Do not read the full CSV into this prompt.

Constraints:
- Recognized revenue = normalized status paid; refunds net; FX as in the briefing.
- Annual = 10 months; MRR must not double-count the lump.
- Aggregations via SQL/structured compute after a documented clean — not vector RAG.
- Leave docs/specs/ as the source of truth; do not invent columns.

Done when: a spec paragraph I can turn into a binary eval (filters, FX, date rule, grain)
plus 3 example SQL predicates, no pipeline code yet.
```

**Override immediately when the agent:**

- Starts embedding or chunking invoices to “answer revenue.” Stop. Point at LlamaIndex’s aggregation split. You need cleaned tables + SQL.
- Invents columns (`rev_usd`, `is_paid`) that are not in the dictionary. Ground with schema; execute only against real/cleaned names. ([LangChain](https://www.langchain.com/blog/llms-and-sql))
- Writes a transform without a dupe-winner or ambiguous-date rule. Incomplete spec — send it back to `spec.md`. ([IEEE 830](https://www.nrc.gov/docs/ml1300/ml13007a173.pdf))
- Opens a PR you cannot walk through. Willison: you cannot commit it. ([Willison](https://simonwillison.net/2025/Mar/19/vibe-coding/))
- Contradicts your chat (“paid includes Complete”) vs a stale rule file. Chat overrides project files — then **write the decision into the spec** so the next session does not regress. ([AGENTS.md](https://agents.md/))

---

## 4. Build an eval harness before you trust a number

### Lesson

OpenAI: evals are structured tests for model performance despite nondeterminism. Workflow: success criteria → dataset → metrics → run/compare → keep evaluating. Adopt **eval-driven development**. Anti-pattern: “Vibe-based evals: Using ‘it seems like it’s working’.” ([Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices))

Anthropic: an eval is input + grading logic. **Task** = inputs and success criteria; **trial** = one attempt; **grader** scores an aspect; **transcript** is the full record; **outcome** is the environment state, not just what the model said. A **harness** runs tasks, records steps, grades, aggregates. Prefer deterministic graders; LLM graders when needed; humans to calibrate. Grade **what was produced**, not the path. Isolate trials from shared state. An eval suite is how two engineers stop disagreeing on edge cases. ([Demystifying evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents))

Hamel: failed LLM products “almost always” lack robust evals. Vibe checks are not enough. Level 1 = fast assertions; Level 2 = model + human; Level 3 = A/B. Prefer **binary pass/fail** tied to real failure modes, not 1–5 “helpfulness.” “Good scores on [generic metrics] don’t mean your system works.” A judge that always predicts Pass on a 5% error rate has 95% agreement and detects nothing. ([Your AI product needs evals](https://hamel.dev/blog/posts/evals/index.html), [LLM-as-judge](https://hamel.dev/blog/posts/llm-judge/index.html), [generic metrics](https://hamel.dev/blog/posts/evals-faq/should-i-use-ready-to-use-evaluation-metrics.html))

**Golden cases.** OpenAI Evals: each line has `"input"`; matchers also need `"ideal"` (string or list of reference answers). A good suite is thematically consistent, **challenging** (if GPT-4 aces every prompt, it is “not as interesting”), and directionally clear. Collect **over-refusals** and **hallucinations** — cases where the desired behavior is *not* a fluent answer. ([build-eval](https://raw.githubusercontent.com/openai/evals/main/docs/build-eval.md))

RAGAS: collect `user_input`, `retrieved_contexts`, `response`, optional golden `reference`. Faithfulness = supported claims / total claims **against retrieved context**. Context recall needs a reference. Synthetic tests are a bootstrap: generate, then **select** what you keep. ([RAG eval](https://docs.ragas.io/en/latest/getstarted/rag_eval/), [faithfulness](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/faithfulness/), [testset generation](https://docs.ragas.io/en/stable/concepts/test_data_generation/))

**Score NL-to-SQL logic, not only the number.** A NeurIPS abstract (50-query set: lookups, aggregations, comparisons, 10 deliberately ambiguous): **three cases returned a factually correct answer from logically incorrect SQL.** “Final-answer accuracy alone can overestimate reliability.” ([NeurIPS abstract](https://neurips.cc/virtual/2026/loc/atlanta/157927) — abstract page, not the full PDF.) Florackis et al.: syntactically valid SQL can still be wrong; DISTINCT vs ALL; engines that silently accept invalid GROUP BY. ([Florackis et al.](https://arxiv.org/html/2501.18197))

### What you do on CloudNova

Seed the suite from the six stakeholder questions in `BUSINESS_CONTEXT.md`. Compute `ideal` yourself from the **cleaned** table and the **written** revenue rules — not from a model guess. Binary graders. Include **at least one expected-fail**.

| id | input (from the briefing) | `ideal` you must pin | pass only if query logic also… |
| --- | --- | --- | --- |
| Q1 | Total recognized revenue USD, **paid**, 2024 | one USD number + documented date/FX/dedup | `status` → canonical `paid`; FX applied; `invoice_date` in 2024 per your parse spec; refunds not counted as paid revenue |
| Q2 | Region with highest **average MRR per account** | region id | MRR formula, not annual lump; grain = account; active-sub definition as spec’d |
| Q3 | How much given back in **refunds** | USD magnitude + sign convention | canonical `refunded` only; negatives netted; not “paid with negative amount” unless spec says so |
| Q4 | **Churn rate** Enterprise vs Starter | two rates + definition (accounts vs invoices) | plan normalize; `churned` boolean map; same denominator rule both sides |
| Q5 | Top 5 accounts by revenue, flag **CSAT ≤ 2** | five `account_id`s + flags | paid revenue grain; CSAT null handling as spec’d |
| Q6 | Count **pending/failed** and exposed $ | count + USD | those statuses **excluded** from recognized revenue; amount in USD |

**Expected-fail / must-not-ace (required).** OpenAI wants cases strong models do not all pass. ([build-eval](https://raw.githubusercontent.com/openai/evals/main/docs/build-eval.md)) Examples that fit this ledger:

- **Ambiguous date:** “Revenue for 1 May 2024 vs 5 January 2024” on rows like `05-01-2024`. Correct behavior: refuse, or apply the documented rule and **label remaining ambiguity**. A fluent number with no rule is a **fail**.
- **Unanswerable:** “Revenue from the Salesforce opportunity stage” (column does not exist). Correct: refusal. Fluent SQL on a hallucinated column is a fail. ([LangChain schema hallucination](https://www.langchain.com/blog/llms-and-sql))
- **Near-dupe `invoice_id`:** two statuses disagree. Correct: documented winner, or “cannot uniquely identify.” Wrong: sum both (double count).

**Harness shape (you write this; do not skip it):**

```text
for each case:
  run NL → query → execute on cleaned tables
  grade_number: output == ideal (or within documented rounding)
  grade_logic:  binary checks on the query AST / SQL text
                (paid predicate, FX, grain, year filter, no annual-in-MRR)
  pass = grade_number AND grade_logic
record transcript; isolate cases (no leaked prior answers)
```

If the number matches and the SQL is `WHERE status = 'Paid'` (misses `Complete`/`success`) or skips FX, **fail**. That is the whole point of the NeurIPS finding. ([NeurIPS abstract](https://neurips.cc/virtual/2026/loc/atlanta/157927))

Do not use a 1–5 “helpfulness” judge as your quality bar. ([Hamel](https://hamel.dev/blog/posts/llm-judge/index.html)) RAGAS faithfulness is useful **if** you retrieve chunks for narrative questions; it does not certify Q1–Q6.

---

## 5. Failure modes at every stage

### Context

Natural-language specs are ambiguous. ([Eiffel](https://www.eiffel.org/doc/eiffel/Design_by_Contract_and_Assertions), [IEEE 830 unambiguous](https://www.nrc.gov/docs/ml1300/ml13007a173.pdf)) A prompt a colleague cannot follow, the model cannot follow. ([Anthropic](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)) Irrelevant files and long noisy threads degrade agents. ([Cursor](https://cursor.com/blog/agent-best-practices)) Vague prompts force guessed architecture and paths. ([Google](https://antigravity.google/docs/learn/prompting/)) Planning on an underspecified `spec.md` is a known fail — that is why `/speckit.clarify` exists. ([Spec Kit](https://github.github.io/spec-kit/reference/agentic-sdd.html)) Contradictory rules are worse than missing detail. ([GPT-5.6](https://developers.openai.com/api/docs/guides/prompt-guidance-gpt-5p6))

**On CloudNova:** pasting the briefing *and* a paraphrased “paid means paid” in the same prompt creates two sources of truth. Tag one spec. If `Complete` counts as paid, that lives in one table, once.

### Specs that are not testable

“The product shall work well” is not verifiable — rewrite or delete. ([IEEE-830 notes](https://web.njit.edu/~joelsd/capstone/Standards%20for%20Writing%20Requirements.pdf)) Spec Kit cannot converge a spec you cannot check. Cucumber needs an observable `Then`. Anthropic: two engineers, same spec, different edge cases — the eval suite is the resolver. Agents need “a clear target to iterate against”; missing tests will not catch “sure, all good.” ([Osmani](https://addyosmani.com/blog/ai-coding-workflow/), [Cursor](https://cursor.com/blog/agent-best-practices), [Anthropic evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents))

**On CloudNova:** “Handle dirty dates reasonably” is junk. “`05-01-2024` is treated as ambiguous and excluded from Q1” is a spec.

### Dirty transforms

Default top-N samples **hide** dirt that appears later (LangChain: informative dirt at row 111). ([LangChain](https://www.langchain.com/blog/llms-and-sql)) BEAVER: user language (“virtual”) vs stored (`online`/`webinar`/`remote`) — same class as `Paid`/`Complete`/`success` if the model only saw clean samples. ([BEAVER](https://arxiv.org/html/2409.02038v1)) A transform spec that only describes the happy path is incomplete. ([IEEE 830](https://www.nrc.gov/docs/ml1300/ml13007a173.pdf))

**On CloudNova:** `head()` of the CSV will not guarantee `$4,900.00`, `_at_` emails, or near-dupes. Curate samples from the known-issues list. Code reads the full file; the prompt does not.

### RAG on aggregations and citations

Wrong tool for totals, MRR, refunds, top-N. ([LlamaIndex](https://www.llamaindex.ai/blog/combining-text-to-sql-with-semantic-search-for-retrieval-augmented-generation-c60af30ec3b)) Retrieval ≠ attribution. ([Li et al.](https://arxiv.org/html/2311.03731v2)) Faithful-looking quotes of a few rows as “total revenue” are still wrong compute. Lost-in-the-middle if you dump chunks. ([Gao et al.](https://arxiv.org/html/2312.10997v4))

**On CloudNova:** Q1–Q6 in the briefing are mostly aggregations. Do not build “Q&A over invoices” as naive vector RAG for those.

### NL-to-SQL

Headline failure: **made-up tables and fields**. Ground with schema + samples; dumping the DB is not the fix. ([LangChain](https://www.langchain.com/blog/llms-and-sql))

BEAVER (GPT-4o observations on that corpus — not a universal law): unawareness of DB-specific rules (41.5%); wrong tables/columns (39.0%); wrong literals (14.6%); misread complex questions (12.2%); hallucinated/omitted columns including GROUP BY (22.0%). Example: `'2024F'` vs `'2024FA'`; `ORDER BY … LIMIT 1` vs “smallest floors *or* smallest rooms.” ([BEAVER](https://arxiv.org/html/2409.02038v1))

NL2SQL survey: syntax repair often misses **semantic** errors (wrong joins, conditions, aggregations). Dirty data makes it worse. ([NL2SQL survey](https://arxiv.org/html/2408.05109v4)) Execution success or a lucky number ≠ correct SQL. ([Florackis et al.](https://arxiv.org/html/2501.18197), [NeurIPS abstract](https://neurips.cc/virtual/2026/loc/atlanta/157927))

**On CloudNova:** `WHERE plan = 'Enterprise'` misses `enterprise` / `Tier 3`. `SUM(amount)` without FX and paid-normalize will still produce a confident number. Grade predicates.

### Evals that lie

Vibe evals; generic BLEU/perplexity; datasets that are not this product. ([OpenAI](https://developers.openai.com/api/docs/guides/evaluation-best-practices)) Generic helpfulness scores; unvalidated judges; skipped error analysis. ([Hamel](https://hamel.dev/blog/posts/evals-faq/)) Shared state across trials inflates scores; grading the path punishes valid SQL; uncalibrated LLM judges diverge from humans. ([Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)) Faithfulness without the business reference does not prove Q1. A suite the model always passes is “not as interesting” and, here, a false green. ([OpenAI Evals](https://raw.githubusercontent.com/openai/evals/main/docs/build-eval.md)) Scoring only the final number hides wrong SQL. ([NeurIPS abstract](https://neurips.cc/virtual/2026/loc/atlanta/157927))

**On CloudNova:** six questions all “close enough” with no expected-fail and no SQL-logic checks is not an eval harness.

---

## 6. First 30 minutes — do this / not that

A 30-minute window is for **spec + dictionary + dirt samples + eval skeleton + transform rules**. It is not for unsupervised agent sprawl. ([Osmani](https://addyosmani.com/blog/ai-coding-workflow/), [Willison](https://simonwillison.net/2025/Mar/19/vibe-coding/), [Cursor](https://cursor.com/blog/agent-best-practices), [Anthropic](https://code.claude.com/docs/en/best-practices))

| Do this | Not that |
| --- | --- |
| **Specify what/why** for cleaning, paid-revenue, MRR, NL-to-query, evals. Write `docs/specs/` (or `spec.md`). Plan with file paths. Wait for your own approval before codegen. ([Osmani](https://addyosmani.com/blog/ai-coding-workflow/), [Spec Kit](https://github.github.io/spec-kit/how-to/sdd.html), [Google Cloud](https://cloud.google.com/blog/topics/developers-practitioners/five-best-practices-for-using-ai-coding-assistants), [Cursor](https://cursor.com/blog/agent-best-practices)) | Skip the spec and prompt “build a RAG app over the invoices.” |
| Tag `@uploads/BUSINESS_CONTEXT (1).md`. Extract **hard** rules into one spec. Label the rest as soft. IEEE: only verifiable rules are requirements. ([Cursor](https://cursor.com/docs/context/rules), [IEEE 830](https://www.nrc.gov/docs/ml1300/ml13007a173.pdf)) | Treat the briefing as flavor text, **or** paste it into every prompt as a blob and never extract testable rules. |
| Give the CSV **path**. Schema + **~3 dirt-exhibiting rows** + column dictionary. Code reads the 5k rows. ([Rajkumar](https://arxiv.org/html/2204.00498), [LangChain](https://www.langchain.com/blog/llms-and-sql), [OpenAI SQL cookbook](https://developers.openai.com/cookbook/examples/chatgpt/gpt_actions_library/gpt_action_sql_database.md)) | Paste `cloudnova_invoices` into chat. Accuracy peaked at 3 sample rows and fell as more were added. |
| Hand-pick samples for `$` amounts, status aliases, `_at_` emails, ambiguous dates, a refund. ([LangChain custom samples](https://www.langchain.com/blog/llms-and-sql)) | Only `head()` / first three clean-looking rows. |
| Keep four layers: domain rules, dictionary, curated samples, CSV on disk. ([OpenAPI SSoT](https://learn.openapis.org/best-practices.html)) | One prompt soup of rules + golden answers + dirty rows. |
| Route Q1–Q6 through **clean → SQL/structured aggregations**. RAG is for prose, not totals. ([LlamaIndex](https://www.llamaindex.ai/blog/combining-text-to-sql-with-semantic-search-for-retrieval-augmented-generation-c60af30ec3b)) | Embed invoices and retrieve “total 2024 revenue.” |
| Ground NL-to-query on the dictionary; execute; reject unknown columns. ([LangChain](https://www.langchain.com/blog/llms-and-sql), [BEAVER](https://arxiv.org/html/2409.02038v1)) | Trust a fluent `SELECT` with invented predicates (`status = 'Paid'` only). |
| Seed evals from the six questions: `input` + `ideal` + **binary** pass/fail. Add **one expected-fail** (ambiguous date, missing column, or near-dupe). ([OpenAI Evals](https://raw.githubusercontent.com/openai/evals/main/docs/build-eval.md), [Hamel](https://hamel.dev/blog/posts/llm-judge/index.html)) | “It seems like it’s working.” ([OpenAI](https://developers.openai.com/api/docs/guides/evaluation-best-practices)) |
| Pass = **number ∧ query logic** (paid-normalize, USD FX, no annual lump in MRR, documented dates/dedup). ([NeurIPS abstract](https://neurips.cc/virtual/2026/loc/atlanta/157927)) | Score only “the number looks right.” |
| Read every diff. Stop drift. Do not commit what you cannot explain. Tests are the done check. ([Willison](https://simonwillison.net/2025/Mar/19/vibe-coding/), [Cursor](https://cursor.com/blog/agent-best-practices), [Anthropic](https://code.claude.com/docs/en/best-practices)) | Accept the first architecture or the agent’s PR description. |

**Concrete 30-minute sequence**

1. Open the briefing. List hard rules vs soft story (two headings in `docs/specs/` — you write them).
2. Tag the CSV path. Pull 3 rows that match the known-issues list. Write the column dictionary beside the spec, not inside the CSV.
3. Write Q1–Q6 as eval stubs with empty `ideal` and a logic checklist. Add one refusal/ambiguous case.
4. Decide in writing: ambiguous dates, dupe winner, unmapped `plan`. If you cannot decide in one sentence, it is not a requirement yet — clarify before implement. ([Spec Kit clarify](https://github.github.io/spec-kit/reference/agentic-sdd.html))
5. Only then ask the agent for a **plan** with file paths. Do not implement in this window if the spec still has “TBD” on paid, FX, or MRR.

You now have a source of truth the model can be graded against. That is the Track B first pass.
