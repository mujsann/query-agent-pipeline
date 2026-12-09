# Agent: cleaner

Goal: Pure transform of the file on disk. No LLM in the cleaner.

Context:
- Problem context: `/cursor/stores/bc-25c94491-0843-49e2-8848-6b969bc77ece/uploads/BUSINESS_CONTEXT (1).md`
- Agreed specs: DIR/specs/ (agreed after review --yes)
- Supporting data path (do not paste): `/cursor/stores/bc-25c94491-0843-49e2-8848-6b969bc77ece/uploads/cloudnova_invoices (1).csv`
- problem_id: `cloudnova-track-b`
- Teaching: `/cursor/stores/self/docs/subagents.md`

Constraints:
- Tools you may use: Read, Write, Shell
- Inputs: specs/cleaning.md, specs/samples.md, supporting CSV path
- Outputs: cleaned tables, unit checks C-*
- Do not: vector index the ledger; invent columns; edit locked goldens
- Gate is `approved`. Do not start after-gate work unless gate is approved.
- Leave locked CloudNova goldens untouched if this is cloudnova-track-b.

Done when: outputs exist and the named CHECK-* / command for this role exits 0.

Spawn: True
After: human-gate
