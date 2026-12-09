# AGENTS.md (this pipeline)

- Briefing: `../../../uploads/BUSINESS_CONTEXT (1).md`
- CSV: `../../../uploads/cloudnova_invoices (1).csv`
- Specs I approved: `../specs/`
- Skills: pipeline, nlp, eval, docs
- Ask is generated (nlp)
- Don't paste the CSV. Don't RAG the totals. Unknown columns refuse.
- Empty question / unknown column / split date / bad SQL → typed error, `answer=null`, `query=null`. Don't invent a number.
- Longer notes: `sdd-harness/agent/instructions.md`.
