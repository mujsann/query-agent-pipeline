"""Collect context files + notes, then specify (CHECK-H-04)."""

from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

from harness import INLINE_LIMIT_BYTES
from harness.paths import DEFAULT_OUT, ensure_dir, is_small_text
from harness.session import now_iso, paths_for, save
from harness.skills import route_from_files
from harness.specify import write_specs
from harness.plan import write_plan


def prompt_init(stdin=None) -> dict:
    inp = stdin or sys.stdin
    def _ask(label: str, default: str = "") -> str:
        suffix = f" [{default}]" if default else ""
        sys.stdout.write(f"{label}{suffix}: ")
        sys.stdout.flush()
        line = inp.readline()
        if line == "":
            return default
        value = line.strip()
        return value if value else default

    context = _ask("Problem context file (uploadable)")
    files_raw = _ask("Supporting files (comma-separated paths, empty allowed)")
    notes = _ask("Extra notes (empty allowed)")
    out = _ask("Output directory", str(DEFAULT_OUT))
    files = [p.strip() for p in files_raw.split(",") if p.strip()]
    return {"context": context, "files": files, "notes": notes, "out": out}


def init(
    *,
    context: str | None,
    files: list[str],
    notes: str,
    out: str,
    noninteractive: bool,
) -> int:
    if not context or not str(context).strip():
        print("error: missing problem context file. Pass --context PATH (uploadable briefing).", file=sys.stderr)
        return 2
    ctx = Path(context).expanduser()
    if not ctx.is_file():
        print(f"error: context file not readable: {ctx}", file=sys.stderr)
        return 2

    supporting: list[Path] = []
    for raw in files:
        p = Path(raw).expanduser()
        if not p.is_file():
            print(f"error: supporting file not readable: {p}", file=sys.stderr)
            return 2
        supporting.append(p)

    try:
        context_text = ctx.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"error: could not read context: {exc}", file=sys.stderr)
        return 2

    skills, problem_id, excerpt = route_from_files(ctx, notes, supporting)
    ps = paths_for(out)
    if ps["root"].exists() and (ps["root"] / "specs").is_dir():
        # Fresh specify: drop previous specs/artifacts so a rejected run cannot leak.
        for drop in (ps["specs"], ps["artifacts"]):
            if drop.exists():
                shutil.rmtree(drop)
        implemented = ps["implemented"]
        if implemented.exists():
            implemented.unlink()

    ensure_dir(ps["root"])
    ensure_dir(ps["context"])
    ps["notes"].write_text((notes or "") + ("\n" if notes else ""), encoding="utf-8")

    stored_context = _store_pointer(ps["context"], ctx, copy_text=is_small_text(ctx))
    stored_files = [_store_pointer(ps["context"], p, copy_text=is_small_text(p)) for p in supporting]

    session = {
        "status": "collected",
        "created_at": now_iso(),
        "context_file": str(ctx.resolve()),
        "context_stored": stored_context,
        "supporting_files": [str(p.resolve()) for p in supporting],
        "supporting_stored": stored_files,
        "notes": notes or "",
        "skills": skills,
        "problem_id": problem_id,
        "brief_excerpt": excerpt,
        "noninteractive": bool(noninteractive),
    }
    save(out, session)

    written = write_specs(
        out,
        context_text=context_text,
        context_path=ctx.resolve(),
        notes=notes or "",
        skills=skills,
        problem_id=problem_id,
        supporting=[p.resolve() for p in supporting],
    )
    session["status"] = "specified"
    session["specs"] = [str(p) for p in written]
    save(out, session)
    write_plan(out, gate="pending")

    print(f"init: wrote session {ps['session']}")
    print(f"problem_id: {problem_id}")
    print(f"skills: {', '.join(skills) or '(none)'}")
    print("specs:")
    for p in written:
        print(f"  {p}")
    print("next: python -m harness review --yes|--no --out", out)
    return 0


def _store_pointer(dest_dir: Path, src: Path, copy_text: bool) -> dict:
    sha = hashlib.sha256()
    size = src.stat().st_size
    with src.open("rb") as fh:
        if size < INLINE_LIMIT_BYTES:
            data = fh.read()
            sha.update(data)
        else:
            for chunk in iter(lambda: fh.read(1 << 16), b""):
                sha.update(chunk)
    rec = {
        "path": str(src.resolve()),
        "name": src.name,
        "bytes": size,
        "sha256": sha.hexdigest(),
        "copied": False,
    }
    if copy_text and size < INLINE_LIMIT_BYTES:
        target = dest_dir / src.name
        shutil.copy2(src, target)
        rec["copied"] = True
        rec["stored_as"] = str(target)
    return rec
