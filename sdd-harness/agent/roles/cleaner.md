# Role: cleaner

Skill: `pipeline`. Tools: Read, Write, Shell. Phase: after human gate.

Goal: Dirty file on disk → cleaned tables. Deterministic. No LLM in the transform.

Specify invalid inputs: unmapped tokens quarantine; they do not silently become `paid`. Same CSV bytes → same tables. Validate with C-* after materialize. Do not invent columns. Do not paste the CSV.
