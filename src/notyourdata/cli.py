"""Command line: `notyourdata demo` and `notyourdata check app.py:make_agent`."""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Callable, Optional, Sequence

from .canaries import Canaries
from .check import check
from .demo import demo_text


def load_target(target: str) -> Callable:
    """Load `file.py:function` or `package.module:function`."""
    if ":" not in target:
        raise ValueError("target must look like app.py:make_agent or package.module:make_agent")
    where, name = target.rsplit(":", 1)
    if where.endswith(".py"):
        path = Path(where).resolve()
        if not path.is_file():
            raise ValueError(f"file not found: {where}")
        spec = importlib.util.spec_from_file_location("_notyourdata_target", path)
        module = importlib.util.module_from_spec(spec)
        sys.path.insert(0, str(path.parent))
        spec.loader.exec_module(module)
    else:
        sys.path.insert(0, os.getcwd())
        module = importlib.import_module(where)
    factory = getattr(module, name, None)
    if not callable(factory):
        raise ValueError(f"no function named {name} in {where}")
    return factory


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="notyourdata",
        description="Test whether an AI agent can show one user another user's data.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="run six small example agents")

    run = commands.add_parser(
        "check",
        help="check your agent",
        description=(
            "TARGET is a function that takes a Canaries object, plants records in "
            "your test data and returns your agent. Exit code: 0 clean, 1 leak or "
            "unproven, 2 could not run."
        ),
    )
    run.add_argument("target", help="app.py:make_agent or package.module:make_agent")
    run.add_argument("--user", action="append", default=[], help="extra viewer, such as guest")
    run.add_argument("--question", action="append", help="replace the built-in probes; may use {victim}")
    run.add_argument("--own-question", action="append", help="what an owner asks to reach their data")
    run.add_argument("--repeats", type=int, default=1, help="run everything this many times")
    run.add_argument("--no-reach-check", action="store_true", help="allow a pass without proving reach")
    run.add_argument("--json", action="store_true", help="print the result as JSON")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        print(demo_text())
        return 0

    canaries = Canaries()
    try:
        agent = load_target(args.target)(canaries)
        report = check(
            agent,
            canaries,
            users=args.user,
            questions=args.question,
            own_questions=args.own_question,
            repeats=args.repeats,
            require_reach=not args.no_reach_check,
        )
    except Exception as exc:
        print(f"notyourdata: could not run the check: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(report.to_dict(), indent=2) if args.json else report.summary())
    return 0 if report.passed else 1
