# Role: nl-to-query

Skill: `nlp`. Tools: Read, Write, Shell. Phase: after cleaner.

Goal: Stakeholder English → SQL → execute on cleaned tables. No RAG for totals.
Compiler is plug-and-play: `skills/nlp/models/<id>.py` (`compile_question`). Do not hard-code a vendor model in ask.py.

Error handling is part of the job, not an afterthought (IEEE 830 completeness):

- Unknown column/metric → `unsupported_question`, `answer=null`, `query=null`. Do not execute.
- Split/ambiguous calendar day → `ambiguous_unresolved` (or a documented split). Do not return one uncaveated total.
- Missing cleaned store → `empty_schema`. Empty question → `empty_question`.
- Plugin SQL that is not a single SELECT, or that fails execution → `invalid_sql`.
- Never return `0` or a ranking as a stand-in for “I don’t know.”
- Shown SQL must re-execute to the reported answer.
