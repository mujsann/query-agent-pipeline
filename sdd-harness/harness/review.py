"""Yes/no gate (CHECK-H-09, CHECK-H-10)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from harness.session import now_iso, require_session, save
from harness.plan import write_plan


def review(out: str, *, yes: bool, no: bool, interactive: bool) -> int:
    if yes and no:
        print("error: pass exactly one of --yes / --no", file=sys.stderr)
        return 2
    if not yes and not no:
        if not interactive:
            print("error: pass --yes or --no (noninteractive review)", file=sys.stderr)
            return 2
        sys.stdout.write("Approve specs and proceed to implement? [yes/no]: ")
        sys.stdout.flush()
        line = sys.stdin.readline().strip().casefold()
        if line in {"y", "yes"}:
            yes = True
        elif line in {"n", "no"}:
            no = True
        else:
            print("error: expected yes or no", file=sys.stderr)
            return 2

    try:
        session, ps = require_session(out)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    specs = ps["specs"]
    if not specs.is_dir() or not any(specs.glob("*.md")):
        print(f"error: no specs in {specs}. Run `harness init` first.", file=sys.stderr)
        return 2

    decision = "yes" if yes else "no"
    session["status"] = "approved" if yes else "rejected"
    session["reviewed_at"] = now_iso()
    session["review"] = decision
    save(out, session)

    rec = {"decision": decision, "at": session["reviewed_at"]}
    ps["review"].write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")

    # Draft plan only — never write artifacts/implemented.json (CHECK-H-03).
    write_plan(out, gate="approved" if yes else "rejected")

    implemented = ps["implemented"]
    if implemented.exists() and no:
        implemented.unlink()

    if yes:
        print(f"review: yes — specs at {specs} are the agreed source of truth")
        print("next: python -m harness run --out", out)
    else:
        print("review: no — implementation is forbidden until --yes")
        print("edit specs or re-run init, then review again")
    return 0
