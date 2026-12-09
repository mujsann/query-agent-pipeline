# Specs

Contracts I coded the CloudNova pipeline against. If a check fails I fix the pipeline, not the expected answers.

| File | Contents |
|------|----------|
| [../docs/specs/cleaning-and-model.md](../docs/specs/cleaning-and-model.md) | Cleaned schema, maps, dates, FX, MRR, CHECK-C-* |
| [../docs/specs/nl-to-query.md](../docs/specs/nl-to-query.md) | NL → SQL → typed answer, CHECK-Q-* |
| [../docs/specs/eval-harness.md](../docs/specs/eval-harness.md) | G1–G6, expected-fail, CHECK-E-* |
| [../docs/specs/api-and-run.md](../docs/specs/api-and-run.md) | How to run it, CHECK-R-* |
| [../docs/specs/process-harness.md](../docs/specs/process-harness.md) | The harness itself, CHECK-H-* |

The specs I reviewed at `init` are in `sdd-harness/runs/cloudnova/specs/`. That's what `--yes` approved.
