# Tasks (after the human gate)

Gate: `approved`. Implementer tasks are blocked until `approved`.

Execution order: `spec-writer` → `human-gate` → `cleaner` → `nl-to-query` → `eval`

1. **spec-writer** (do not spawn) — IEEE-830-verifiable specs; no implementation
   Tools: Read, Write, Grep.
   Reason: specs already emitted by harness init; parent edits or re-init instead of spawning

2. **cleaner** (spawn) — Pure transform of the file on disk. No LLM in the cleaner.
   Tools: Read, Write, Shell.
   Reason: implement against locked cleaning-and-model.md; do not fork goldens

3. **nl-to-query** (spawn) — NL → structured query → execute against the cleaned closed schema.
   Tools: Read, Write, Shell.

4. **eval** (spawn) — Binary graders; isolate trials; include expected-fail.
   Tools: Read, Shell.
