"""One-lever tune + session remeasure. Not GPU/LLM weight fine-tuning."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from harness import LOCKED_GOLDENS, SKILL_IDS
from harness.paths import ensure_dir
from harness.session import load, now_iso, paths_for, require_session, save
from harness.skills import SKILL_IDS as _SKILL_IDS, detect_problem_id, route_skills, route_from_files

LEVERS = ("skill-weights", "fewshot", "constitution", "nlp-model")


def _fingerprint_locked() -> dict[str, list[int]]:
    fp = {}
    for raw in LOCKED_GOLDENS:
        p = Path(raw)
        if p.is_file():
            st = p.stat()
            fp[raw] = [st.st_mtime_ns, st.st_size]
    return fp


def _round_index(training_dir: Path) -> int:
    n = 0
    if training_dir.is_dir():
        for p in training_dir.glob("round-*.json"):
            try:
                n = max(n, int(p.stem.split("-", 1)[1]))
            except (IndexError, ValueError):
                continue
    return n + 1


def load_overlay(out: str | Path) -> tuple[str, list[str]]:
    """Return (extra routing text, boost skill ids) from session training/."""
    ps = paths_for(out)
    extra_parts: list[str] = []
    boost: list[str] = []
    if ps["examples"].is_file():
        for line in ps["examples"].read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                extra_parts.append(line)
                continue
            extra_parts.append(str(rec.get("lesson") or rec.get("text") or ""))
    if ps["weights"].is_file():
        try:
            data = json.loads(ps["weights"].read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
        for sid in data.get("boost") or []:
            if sid in SKILL_IDS:
                boost.append(sid)
    return "\n".join(x for x in extra_parts if x), list(dict.fromkeys(boost))


def measure_session(
    out: str | Path,
    *,
    brief: str | None = None,
    context_path: Path | None = None,
    notes: str = "",
    filenames: list[str] | None = None,
) -> dict[str, Any]:
    """Remeasure skill routing with training overlay. Does not run CHECK-H-*."""
    extra, boost = load_overlay(out)
    session = load(out)
    if session is not None:
        notes = (session.get("notes") or "") + (("\n" + notes) if notes else "")
        ctx = Path(session["context_file"]) if session.get("context_file") else None
        supporting = [Path(p) for p in (session.get("supporting_files") or [])]
        if ctx is not None:
            skills, problem_id, excerpt = route_from_files(
                ctx, notes + "\n" + extra, supporting
            )
        else:
            skills, problem_id, excerpt = [], session.get("problem_id") or "generic", ""
        names = [str(p) for p in supporting]
    else:
        text = brief or ""
        if context_path is not None:
            skills, problem_id, excerpt = route_from_files(
                context_path, notes + "\n" + extra, [Path(n) for n in (filenames or [])]
            )
        else:
            names = filenames or []
            skills = route_skills(text, notes + "\n" + extra, names)
            problem_id = detect_problem_id(text, notes + "\n" + extra, names)
            excerpt = text[:200]
            ctx = None
            names = names

    for sid in boost:
        if sid not in skills and sid in SKILL_IDS:
            skills.append(sid)
    skills = sorted(set(skills), key=list(_SKILL_IDS).index)
    return {
        "skills": skills,
        "problem_id": problem_id,
        "boost": boost,
        "excerpt": excerpt if session is not None else (brief or "")[:200],
    }


def _append_examples(path: Path, rows: list[dict]) -> int:
    ensure_dir(path.parent)
    added = 0
    with path.open("a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            added += 1
    return added


def _lessons_from_eval(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("results") or data.get("cases") or []
    out = []
    for rec in rows:
        status = str(rec.get("status") or rec.get("expect", {}).get("outcome") or "")
        failed = rec.get("graders_failed") or []
        if status.upper() == "FAIL" or (failed and status.upper() != "PASS"):
            out.append(
                {
                    "id": rec.get("id"),
                    "lesson": f"failed {rec.get('id')}: {failed or status}",
                    "skill": "eval",
                }
            )
    return out


def tune(
    out: str,
    *,
    lever: str,
    boost: list[str],
    notes: str,
    from_eval: str | None,
    reeval: bool,
    brief: str | None = None,
    nlp_model: str | None = None,
) -> int:
    if lever not in LEVERS:
        print(f"error: unknown lever {lever!r}; use {', '.join(LEVERS)}", file=sys.stderr)
        return 2

    session = load(out)
    if session is None and not (brief or "").strip():
        print("error: no session. Run `harness init` first, or pass --brief TEXT.", file=sys.stderr)
        return 2

    ps = paths_for(out)
    ensure_dir(ps["training"])
    before = measure_session(out, brief=brief)
    goldens_before = _fingerprint_locked()
    n = _round_index(ps["training"])
    change: dict[str, Any] = {"lever": lever}

    if lever == "skill-weights":
        boost_ids = [s for s in boost if s in SKILL_IDS]
        if not boost_ids:
            print("error: --lever skill-weights requires --boost SKILL (closed set)", file=sys.stderr)
            return 2
        existing = []
        if ps["weights"].is_file():
            try:
                existing = json.loads(ps["weights"].read_text(encoding="utf-8")).get("boost") or []
            except json.JSONDecodeError:
                existing = []
        merged = list(dict.fromkeys([*existing, *boost_ids]))
        ps["weights"].write_text(
            json.dumps({"boost": merged, "updated_at": now_iso()}, indent=2) + "\n",
            encoding="utf-8",
        )
        change["boost"] = merged
        hypothesis = f"If we boost {boost_ids}, routing should include those skills."

    elif lever == "fewshot":
        rows: list[dict] = []
        if from_eval:
            src = Path(from_eval)
            if not src.is_file():
                print(f"error: --from-eval not readable: {src}", file=sys.stderr)
                return 2
            rows.extend(_lessons_from_eval(src))
        if notes.strip():
            rows.append({"id": f"note-{n}", "lesson": notes.strip(), "skill": "eval"})
        if not rows:
            print("error: --lever fewshot needs --from-eval PATH and/or --notes", file=sys.stderr)
            return 2
        added = _append_examples(ps["examples"], rows)
        change["examples_added"] = added
        change["ids"] = [r.get("id") for r in rows]
        hypothesis = "If we add failed cases as few-shot lessons, routing/specs see those failure modes."

    elif lever == "nlp-model":
        mid = (nlp_model or notes or "").strip()
        if not mid:
            print("error: --lever nlp-model requires --model ID (plugin file models/<id>.py)", file=sys.stderr)
            return 2
        rec_model = {"id": mid, "updated_at": now_iso()}
        (ps["training"] / "nlp_model.json").write_text(
            json.dumps(rec_model, indent=2) + "\n",
            encoding="utf-8",
        )
        pipe_cfg = ps["pipeline"] / "nlp_model.json"
        if ps["pipeline"].is_dir():
            pipe_cfg.write_text(json.dumps({"id": mid, "via": "tune nlp-model"}, indent=2) + "\n", encoding="utf-8")
        change["nlp_model"] = mid
        hypothesis = f"If we select NLP plugin {mid}, ask uses models/{mid}.py without editing ask.py."

    else:  # constitution
        spec = ps["specs"] / "constitution.md"
        if not spec.is_file():
            print("error: no session specs/constitution.md to annotate", file=sys.stderr)
            return 2
        lesson = notes.strip() or f"Round {n}: one-lever tune; remeasure before changing another lever."
        with spec.open("a", encoding="utf-8") as fh:
            fh.write(f"\n\n## Tune round {n}\n\n{lesson}\n")
        change["appended_to"] = str(spec)
        hypothesis = "If we write the failure into the session constitution, the next run uses it."

    if session is not None:
        session["tune_round"] = n
        session["status"] = session.get("status") or "specified"
        save(out, session)

    rec: dict[str, Any] = {
        "round": n,
        "at": now_iso(),
        "lever": lever,
        "hypothesis": hypothesis,
        "change": change,
        "before": before,
        "goldens_fingerprint": goldens_before,
        "limitation": "No gradient update, LoRA, or API fine-tune. Overlay + remeasure only.",
    }

    if reeval:
        after = measure_session(out, brief=brief)
        rec["after"] = after
        goldens_after = _fingerprint_locked()
        rec["goldens_untouched"] = goldens_before == goldens_after
        rec["verdict"] = _verdict(lever, before, after, rec["goldens_untouched"], boost)
        rec["verdict_rule"] = "keep only if target improved and locked goldens unchanged"

    dest = ps["training"] / f"round-{n}.json"
    dest.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    print(f"tune: lever={lever} round={n} wrote {dest}")
    if reeval:
        print(f"reeval: verdict={rec.get('verdict')} skills {before.get('skills')} → {rec['after'].get('skills')}")
    else:
        print("next: python -m harness reeval --out", out)
    return 0


def _verdict(
    lever: str,
    before: dict,
    after: dict,
    goldens_ok: bool,
    boost: list[str],
) -> str:
    if not goldens_ok:
        return "revert"
    if lever == "skill-weights":
        need = [s for s in boost if s in SKILL_IDS] or []
        improved = all(s in (after.get("skills") or []) for s in need) and any(
            s not in (before.get("skills") or []) for s in need
        )
        if improved:
            return "keep"
        if all(s in (after.get("skills") or []) for s in need):
            return "narrow"
        return "revert"
    # fewshot / constitution: keep if after ran and goldens ok (overlay recorded)
    if after.get("skills") is not None:
        return "keep"
    return "narrow"


def reeval_cmd(out: str, *, brief: str | None = None) -> int:
    ps = paths_for(out)
    if load(out) is None and not (brief or "").strip():
        print("error: no session. Run `harness init` first.", file=sys.stderr)
        return 2
    ensure_dir(ps["training"])
    after = measure_session(out, brief=brief)
    rounds = sorted(ps["training"].glob("round-*.json"))
    payload: dict[str, Any] = {"at": now_iso(), "after": after, "goldens_untouched": True}
    if rounds:
        last = json.loads(rounds[-1].read_text(encoding="utf-8"))
        last["after"] = after
        stored_fp = last.get("goldens_fingerprint") or {}
        last["goldens_untouched"] = stored_fp == _fingerprint_locked() if stored_fp else True
        before = last.get("before") or {}
        last["verdict"] = _verdict(
            last.get("lever") or "fewshot",
            before,
            after,
            last["goldens_untouched"],
            (last.get("change") or {}).get("boost") or [],
        )
        rounds[-1].write_text(json.dumps(last, indent=2) + "\n", encoding="utf-8")
        payload = last
        print(f"reeval: verdict={last.get('verdict')} wrote {rounds[-1]}")
    else:
        baseline = ps["training"] / "baseline.json"
        baseline.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"reeval: baseline wrote {baseline}")
    print(json.dumps({"skills": after.get("skills"), "problem_id": after.get("problem_id")}, indent=2))
    return 0
