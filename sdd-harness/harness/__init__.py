"""Local CLI process harness for spec-driven agentic development."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_REPO = _ROOT.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

__version__ = "0.1.0"

LOCKED_GOLDENS = (
    str(_REPO / "docs" / "specs" / "cleaning-and-model.md"),
    str(_REPO / "docs" / "specs" / "nl-to-query.md"),
    str(_REPO / "docs" / "specs" / "eval-harness.md"),
    str(_REPO / "docs" / "specs" / "api-and-run.md"),
    str(_REPO / "docs" / "teaching-guide.md"),
)

LOCKED_CLOUDNOVA_SNAPSHOT = str(_REPO / "cloudnova-track-b")
LOCKED_TEACHING_SUBAGENTS = str(_REPO / "docs" / "subagents.md")
LOCKED_HARNESS_SPEC = str(_REPO / "docs" / "specs" / "process-harness.md")

INLINE_LIMIT_BYTES = 64 * 1024
MAX_SAMPLE_ROWS = 3

STATUSES = ("collected", "specified", "approved", "rejected", "ran")
SKILL_IDS = ("pipeline", "nlp", "eval", "docs")
