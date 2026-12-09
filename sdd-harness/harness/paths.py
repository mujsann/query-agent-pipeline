"""Project and session paths."""

from __future__ import annotations

from pathlib import Path

from harness import INLINE_LIMIT_BYTES

ROOT = Path(__file__).resolve().parent.parent
HARNESS_ROOT = ROOT
EVALS_DIR = ROOT / "evals"
FIXTURES_DIR = EVALS_DIR / "fixtures"
EVAL_RESULTS = ROOT / "eval" / "results.json"
DEFAULT_OUT = Path(".sdd-run")
SKILLS_DIR = ROOT / "skills"
AGENT_DIR = ROOT / "agent"
TOOLS_DIR = ROOT / "tools"
REGISTRY_PATH = SKILLS_DIR / "registry.json"

REPO_ROOT = HARNESS_ROOT.parent
UPLOADS_DIRNAME = "uploads"
BRIEFING_FILENAME = "BUSINESS_CONTEXT (1).md"
LEDGER_FILENAMES = ("cloudnova_invoices (1).csv", "cloudnova_invoices.csv")
TEXT_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml", ".rst"}
STORE_BRIEFING = REPO_ROOT / UPLOADS_DIRNAME / BRIEFING_FILENAME
STORE_CSV = REPO_ROOT / UPLOADS_DIRNAME / LEDGER_FILENAMES[0]


def session_dir(out: str | Path) -> Path:
    return Path(out).expanduser().resolve()


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def is_small_text(path: Path) -> bool:
    try:
        if path.stat().st_size >= INLINE_LIMIT_BYTES:
            return False
    except OSError:
        return False
    suffix = path.suffix.lower()
    return suffix in TEXT_SUFFIXES
