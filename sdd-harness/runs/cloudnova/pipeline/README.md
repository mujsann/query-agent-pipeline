# Generated CloudNova pipeline

This folder is what `python3 -m harness run` wrote after I `--yes`'d the specs. Cleaner, ask, eval, and the `nl2sql` plugin all live here.

```bash
python3 -m harness pipeline run --out ./runs/cloudnova
python3 -m harness pipeline eval --out ./runs/cloudnova
python3 -m harness pipeline ask --out ./runs/cloudnova "…"
cd pipeline && python3 -m cloudnova ask "…"
```

CSV: `../../../uploads/cloudnova_invoices (1).csv` (or `CLOUDNOVA_CSV`). Code reads the file. Don't paste it.

Ask is here because skill `nlp` was routed.
