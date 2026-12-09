"""Run the generated data pipeline, its evals, and ask when the pipeline has query."""

from __future__ import annotations

import json
import sys

from harness.session import require_session


def _load_generated(out: str, *, need_ask: bool = False):
    try:
        _, ps = require_session(out)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return None, 2
    root = ps["pipeline"]
    if not (root / "generated" / "clean.py").is_file():
        print(
            f"error: no generated pipeline at {root}. Run `python3 -m harness run --out {out}` after --yes.",
            file=sys.stderr,
        )
        return None, 2
    if need_ask and not (root / "generated" / "ask.py").is_file():
        print(
            f"error: this pipeline has no query/ask (skill `nlp` was not routed). "
            f"Ask is generated only for query pipelines. Re-run init if the briefing is Q&A.",
            file=sys.stderr,
        )
        return None, 2
    root_s = str(root.resolve())
    if root_s not in sys.path:
        sys.path.insert(0, root_s)
    for name in list(sys.modules):
        if name == "generated" or name.startswith("generated.") or name == "cloudnova" or name.startswith("cloudnova."):
            del sys.modules[name]
    import generated.clean as clean  # noqa: WPS433
    import generated.eval_cases as eval_cases  # noqa: WPS433

    ask_mod = None
    if (root / "generated" / "ask.py").is_file():
        import generated.ask as ask_mod  # noqa: WPS433

    return (root, clean, eval_cases, ask_mod), 0


def pipeline_run(out: str) -> int:
    loaded, code = _load_generated(out)
    if loaded is None:
        return code
    root, clean, _eval, ask_mod = loaded
    db = clean.materialize()
    print(f"pipeline run: materialized {db}")
    from generated.validate_clean import run_validate

    vcode = run_validate(rematerialize=False)
    if vcode != 0:
        print("pipeline validate: FAIL — cleaned tables did not pass C-* checks", file=sys.stderr)
        return vcode
    print("pipeline validate: PASS")
    print("next: python3 -m harness pipeline validate --out", out)
    print("next: python3 -m harness pipeline eval --out", out)
    if ask_mod is not None:
        print(f'next: python3 -m harness pipeline ask --out {out} "…"')
        if (root / "cloudnova" / "__main__.py").is_file():
            print(f'also: cd {root} && python3 -m cloudnova ask "…"')
    return 0


def pipeline_validate(out: str) -> int:
    loaded, code = _load_generated(out)
    if loaded is None:
        return code
    root, clean, _eval, _ask = loaded
    if not (root / "generated" / "validate_clean.py").is_file():
        print(f"error: no validate_clean.py in {root}. Re-run `python3 -m harness run --out {out}`.", file=sys.stderr)
        return 2
    from generated.validate_clean import run_validate

    if not (root / "data" / "clean.db").is_file():
        clean.materialize()
    print(f"pipeline validate: {root}")
    return run_validate(rematerialize=False)


def pipeline_eval(out: str) -> int:
    loaded, code = _load_generated(out)
    if loaded is None:
        return code
    _root, _clean, eval_cases, _ask = loaded
    print(f"pipeline eval: {_root}")
    return eval_cases.run_eval()


def pipeline_ask(out: str, question: str) -> int:
    loaded, code = _load_generated(out, need_ask=True)
    if loaded is None:
        return code
    _root, _clean, _eval, ask_mod = loaded
    q = (question or "").strip()
    err_invalid = getattr(ask_mod, "ERR_INVALID_SQL", "invalid_sql")
    err_empty = getattr(ask_mod, "ERR_EMPTY_QUESTION", "empty_question")
    exit_empty = getattr(ask_mod, "EXIT_EMPTY_QUESTION", 2)
    try:
        payload = ask_mod.ask(q)
    except Exception as exc:
        payload = {
            "answer": None,
            "query": None,
            "assumptions": [],
            "provenance": {},
            "warnings": [],
            "error": {"code": err_invalid, "message": str(exc)},
        }
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
    code = (payload.get("error") or {}).get("code") if isinstance(payload.get("error"), dict) else None
    if code == err_empty:
        return exit_empty
    return 0 if payload.get("error") is None else 1
