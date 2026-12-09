"""Path + schema + ≤3 dirt-exhibiting rows. Never the whole CSV (CHECK-H-02)."""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

from harness import MAX_SAMPLE_ROWS

HASH_CHUNK_BYTES = 1 << 16
DIRT_NEEDLES = (
    "$",
    "_at_",
    "Complete",
    "completed",
    "REFUND",
    "Professional",
    "Tier 2",
    "Tier 3",
    "annually",
    "yearly",
    ",",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(HASH_CHUNK_BYTES), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_dirty(row: list[str]) -> bool:
    blob = " ".join(row)
    return any(n in blob for n in DIRT_NEEDLES)


def sample_csv(path: Path) -> dict:
    """Read header + up to 3 curated rows. Does not load the file into specs wholesale."""
    info: dict = {
        "path": str(path.resolve()) if path.exists() else str(path),
        "exists": path.is_file(),
        "bytes": 0,
        "sha256": "",
        "header": [],
        "row_count_scanned": 0,
        "samples": [],
        "sample_strategy": "dirt-heuristics-then-head",
    }
    if not path.is_file():
        return info
    info["bytes"] = path.stat().st_size
    info["sha256"] = sha256_file(path)
    dirt: list[list[str]] = []
    head: list[list[str]] = []
    with path.open(newline="", encoding="utf-8", errors="replace") as fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            return info
        info["header"] = header
        for row in reader:
            if not row or all(not c.strip() for c in row):
                continue
            info["row_count_scanned"] += 1
            if len(head) < MAX_SAMPLE_ROWS:
                head.append(row)
            if _is_dirty(row) and len(dirt) < MAX_SAMPLE_ROWS:
                dirt.append(row)
            if len(dirt) >= MAX_SAMPLE_ROWS and info["row_count_scanned"] >= 200:
                # Enough dirt; stop early so we never buffer the ledger.
                break
    info["samples"] = dirt if dirt else head
    return info


def render_samples_md(info: dict) -> str:
    header = info.get("header") or []
    rows = info.get("samples") or []
    cols = ", ".join(f"`{c}`" for c in header) if header else "(unreadable)"
    lines = [
        "# Sample rows (bounded)",
        "",
        "The supporting CSV is **not** inlined. Code reads it from disk.",
        "",
        f"- Path: `{info.get('path')}`",
        f"- Bytes: {info.get('bytes')}",
        f"- SHA-256: `{info.get('sha256') or 'n/a'}`",
        f"- Rows scanned (capped): {info.get('row_count_scanned')}",
        f"- Header: {cols}",
        "",
        f"At most {MAX_SAMPLE_ROWS} dirt-exhibiting rows (fallback: first rows):",
        "",
    ]
    if header:
        lines.append("| " + " | ".join(header) + " |")
        lines.append("| " + " | ".join("---" for _ in header) + " |")
        for row in rows:
            padded = list(row) + [""] * max(0, len(header) - len(row))
            lines.append("| " + " | ".join(padded[: len(header)]) + " |")
    else:
        lines.append("_No rows._")
    lines.append("")
    return "\n".join(lines)
