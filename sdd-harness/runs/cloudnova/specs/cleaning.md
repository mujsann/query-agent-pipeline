# Cleaning / pipeline spec (what/why)

Skill: `pipeline`. Agent: `cleaner`. No LLM in the transform.

Context path: `/cursor/stores/bc-25c94491-0843-49e2-8848-6b969bc77ece/uploads/BUSINESS_CONTEXT (1).md`

The cleaner is a **pure function** of the file on disk: same bytes in → same
tables out. Specify valid **and** invalid inputs (IEEE 830 completeness).


Problem-specific maps (status, FX, MRR, dates) come from the **uploaded**
briefing in this session. Universal process rules stay in docs/specs/process-harness.md.

Invalid path: unmapped tokens → quarantine, never silently paid.


## Checkable obligations

- Closed column world from the briefing dictionary (or locked schema).
- Canonical maps for dirty categoricals; unmapped → explicit reject/quarantine.
- Amounts parsed to numeric in invoice currency, then USD via documented FX.
- Dates: list accepted formats; document the ambiguous-date rule.
- Near-dupes: which row wins; full duplicates drop.
- Pipeline order is fixed and documented.

A requirement like “clean the CSV well” is not verifiable. “Given status
`Complete`, canonical is `paid`” is.
