"""python -m generated clean | eval | ask."""

from __future__ import annotations

import argparse

from generated.clean import materialize
from generated.eval_cases import run_eval
from generated.ask import ask


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="generated")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("clean")
    sub.add_parser("eval")
    p_ask = sub.add_parser("ask")
    p_ask.add_argument("question", nargs="*")
    args = p.parse_args(argv)
    if args.cmd == "clean":
        db = materialize()
        print(f"wrote {db}")
        return 0
    if args.cmd == "ask":
        import json
        q = " ".join(args.question).strip()
        print(json.dumps(ask(q), indent=2, ensure_ascii=False, default=str))
        return 0
    return run_eval()


if __name__ == "__main__":
    raise SystemExit(main())
