# Agent: spec-writer

Goal: IEEE-830-verifiable specs; no implementation

Context:
- Problem context: `/cursor/stores/bc-25c94491-0843-49e2-8848-6b969bc77ece/uploads/BUSINESS_CONTEXT (1).md`
- Agreed specs: DIR/specs/ (agreed after review --yes)
- Supporting data path (do not paste): `/cursor/stores/bc-25c94491-0843-49e2-8848-6b969bc77ece/uploads/cloudnova_invoices (1).csv`
- problem_id: `cloudnova-track-b`
- Teaching: `/cursor/stores/self/docs/subagents.md`

Constraints:
- Tools you may use: Read, Write, Grep
- Inputs: context/, notes.md
- Outputs: specs/
- Do not: write pipeline code; paste the full CSV; spawn implementers before the gate
- Gate is `approved`. Do not start after-gate work unless gate is approved.
- Leave locked CloudNova goldens untouched if this is cloudnova-track-b.

Done when: outputs exist and the named CHECK-* / command for this role exits 0.

Spawn: False
After: (none)
