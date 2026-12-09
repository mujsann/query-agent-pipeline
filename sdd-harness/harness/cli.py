"""CLI: python -m harness init | review | run | pipeline | eval | tune | reeval."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from harness import __version__
from harness.collect import init, prompt_init
from harness.paths import DEFAULT_OUT
from harness.plan import write_plan
from harness.review import review
from harness.run import run
from harness.session import paths_for, require_session
from harness.skills import route_from_files, route_skills, skills_payload, detect_problem_id


def _tty() -> bool:
    return sys.stdin.isatty()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="harness",
        description="Spec-driven development process harness (collect → specify → gate → run → eval → tune/reeval).",
    )
    parser.add_argument("--version", action="version", version=f"harness {__version__}")
    sub = parser.add_subparsers(dest="cmd")

    p_init = sub.add_parser("init", help="Collect context + emit specs/ for review.")
    p_init.add_argument("--context", help="Uploadable problem context file (required).")
    p_init.add_argument("--file", action="append", default=[], dest="files", help="Supporting file (repeatable).")
    p_init.add_argument("--notes", default="", help="Extra notes.")
    p_init.add_argument("--out", default=str(DEFAULT_OUT), help="Run directory (default .sdd-run).")
    p_init.add_argument(
        "--noninteractive",
        action="store_true",
        help="Never prompt; missing --context is an error.",
    )

    p_review = sub.add_parser("review", help="Yes/no gate on generated specs.")
    g = p_review.add_mutually_exclusive_group()
    g.add_argument("--yes", action="store_true", help="Approve agreed specs.")
    g.add_argument("--no", action="store_true", dest="no", help="Reject; do not implement.")
    p_review.add_argument("--out", default=str(DEFAULT_OUT))

    p_run = sub.add_parser("run", help="Proceed from agreed specs (requires --yes).")
    p_run.add_argument("--out", default=str(DEFAULT_OUT))
    p_run.add_argument(
        "--delegate-cloudnova",
        action="store_true",
        help="Optional: invoke python -m cloudnova eval in the existing snapshot.",
    )

    p_skills = sub.add_parser("skills", help="Print skill routing without a session.")
    p_skills.add_argument("--context", help="Briefing path.")
    p_skills.add_argument("--brief", default="", help="Inline problem text.")
    p_skills.add_argument("--file", action="append", default=[], dest="files")
    p_skills.add_argument("--notes", default="")

    p_status = sub.add_parser("status", help="Print session.json status.")
    p_status.add_argument("--out", default=str(DEFAULT_OUT))

    p_plan = sub.add_parser("plan", help="Rewrite plan/ without implementing.")
    p_plan.add_argument("--out", default=str(DEFAULT_OUT))

    p_pipe = sub.add_parser("pipeline", help="Run the generated data pipeline (run / eval / ask).")
    pipe_sub = p_pipe.add_subparsers(dest="pipe_cmd")
    p_pipe_run = pipe_sub.add_parser("run", help="Materialize cleaned tables from the session CSV path.")
    p_pipe_run.add_argument("--out", default=str(DEFAULT_OUT))
    p_pipe_eval = pipe_sub.add_parser("eval", help="Run evals shipped in the generated pipeline.")
    p_pipe_eval.add_argument("--out", default=str(DEFAULT_OUT))
    p_pipe_val = pipe_sub.add_parser("validate", help="Check that materialized tables are actually clean.")
    p_pipe_val.add_argument("--out", default=str(DEFAULT_OUT))
    p_pipe_ask = pipe_sub.add_parser(
        "ask",
        help="Ask the generated query layer (only if skill nlp was routed).",
    )
    p_pipe_ask.add_argument("question", nargs="*", help="Question text")
    p_pipe_ask.add_argument("--out", default=str(DEFAULT_OUT))

    sub.add_parser("eval", help="Run CHECK-H-* process suite (not the pipeline eval).")

    p_tune = sub.add_parser("tune", help="One training lever (not GPU fine-tune). Optional --reeval.")
    p_tune.add_argument("--out", default=str(DEFAULT_OUT))
    p_tune.add_argument(
        "--lever",
        choices=["skill-weights", "fewshot", "constitution", "nlp-model"],
        default="skill-weights",
        help="Change exactly one lever this round.",
    )
    p_tune.add_argument(
        "--boost",
        action="append",
        default=[],
        help="Skill id to boost (repeatable). Closed set: pipeline, nlp, eval, docs.",
    )
    p_tune.add_argument("--model", dest="nlp_model", help="Plugin id for --lever nlp-model (file models/<id>.py).")
    p_tune.add_argument("--notes", default="", help="Lesson text for fewshot/constitution.")
    p_tune.add_argument("--from-eval", dest="from_eval", help="Prior eval/results.json to mine FAIL rows.")
    p_tune.add_argument("--brief", default="", help="Inline brief when no session (skill-weights demo).")
    p_tune.add_argument("--reeval", action="store_true", help="Remeasure this session after the lever.")

    p_reeval = sub.add_parser("reeval", help="Remeasure session routing (does not run CHECK-H-*).")
    p_reeval.add_argument("--out", default=str(DEFAULT_OUT))
    p_reeval.add_argument("--brief", default="")

    args = parser.parse_args(argv)
    if not args.cmd:
        parser.print_help()
        return 2

    if args.cmd == "init":
        context = args.context
        files = list(args.files)
        notes = args.notes
        out = args.out
        noninteractive = bool(args.noninteractive or args.context)
        if not context and not noninteractive and _tty():
            prompted = prompt_init()
            context = prompted["context"]
            files = prompted["files"] or files
            notes = prompted["notes"] or notes
            out = prompted["out"] or out
        elif not context:
            # Missing context fails (CHECK-H-04).
            return init(context=None, files=files, notes=notes, out=out, noninteractive=True)
        return init(context=context, files=files, notes=notes, out=out, noninteractive=noninteractive)

    if args.cmd == "review":
        interactive = _tty() and not (args.yes or args.no)
        return review(args.out, yes=args.yes, no=args.no, interactive=interactive)

    if args.cmd == "run":
        return run(args.out, delegate_cloudnova=args.delegate_cloudnova)

    if args.cmd == "skills":
        return cmd_skills(args.context, args.brief, args.files, args.notes)

    if args.cmd == "status":
        try:
            session, ps = require_session(args.out)
        except FileNotFoundError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print(json.dumps({"status": session.get("status"), "path": str(ps["session"]), "session": session}, indent=2))
        return 0

    if args.cmd == "plan":
        try:
            dest = write_plan(args.out)
        except FileNotFoundError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        implemented = paths_for(args.out)["implemented"]
        if implemented.exists():
            # CHECK-H-16: plan must not *write* implemented.json. Leave an existing
            # one from a prior run, but never create it here.
            pass
        print(f"plan: wrote {dest} (did not implement)")
        return 0

    if args.cmd == "pipeline":
        from harness.pipeline_cmd import pipeline_ask, pipeline_eval, pipeline_run, pipeline_validate

        if args.pipe_cmd == "eval":
            return pipeline_eval(args.out)
        if args.pipe_cmd == "run":
            return pipeline_run(args.out)
        if args.pipe_cmd == "validate":
            return pipeline_validate(args.out)
        if args.pipe_cmd == "ask":
            return pipeline_ask(args.out, " ".join(args.question))
        print("error: python3 -m harness pipeline {run|eval|validate|ask} --out DIR", file=sys.stderr)
        return 2

    if args.cmd == "eval":
        from harness.eval_runner import run_eval

        return run_eval()

    if args.cmd == "tune":
        from harness.training import tune

        return tune(
            args.out,
            lever=args.lever,
            boost=list(args.boost),
            notes=args.notes,
            from_eval=args.from_eval,
            reeval=args.reeval,
            brief=args.brief or None,
            nlp_model=args.nlp_model,
        )

    if args.cmd == "reeval":
        from harness.training import reeval_cmd

        return reeval_cmd(args.out, brief=args.brief or None)

    print(f"error: unknown command {args.cmd}", file=sys.stderr)
    return 2


def cmd_skills(context: str | None, brief: str, files: list[str], notes: str) -> int:
    supporting = [Path(f) for f in files]
    if context:
        ctx = Path(context)
        if not ctx.is_file():
            print(f"error: context file not readable: {ctx}", file=sys.stderr)
            return 2
        skills, problem_id, _ = route_from_files(ctx, notes, supporting)
    else:
        names = [str(p) for p in supporting]
        text = brief or ""
        is_md = True if not text else False
        skills = route_skills(text, notes, names, context_is_markdown=bool(context))
        problem_id = detect_problem_id(text, notes, names)
        if not text and not names:
            print("error: pass --context PATH or --brief TEXT", file=sys.stderr)
            return 2
        # silence unused
        del is_md
    print(skills_payload(skills, problem_id))
    return 0
