"""Generated CloudNova CLI: python3 -m cloudnova ask | eval | clean."""

from __future__ import annotations

import argparse
import json
import sys

from cloudnova.ask import ask, validate_question
from generated.clean import materialize
from generated.eval_cases import run_eval


def _print_json(payload: dict) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cloudnova",
        description="Generated CloudNova product (from the harness, not a standalone tree).",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_ask = sub.add_parser("ask", help="Answer a stakeholder question as JSON.")
    p_ask.add_argument("question", nargs="*")
    sub.add_parser("eval", help="Run evals shipped in this generated pipeline.")
    sub.add_parser("clean", help="Materialize cleaned tables.")
    args = parser.parse_args(argv)
    if args.cmd == "clean":
        db = materialize()
        print(f"wrote {db}")
        return 0
    if args.cmd == "eval":
        return run_eval()
    if args.cmd == "ask":
        question = " ".join(args.question).strip()
        q, err, code = validate_question(question)
        if err:
            _print_json(err)
            return code
        payload = ask(q)
        _print_json(payload)
        return 0 if payload.get("error") is None else 1
    print("error: unknown command", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
