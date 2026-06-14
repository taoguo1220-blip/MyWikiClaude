"""CLI entry point: dispatch to REPL / demo / eval."""
from __future__ import annotations

import argparse

from wikiqa.repl import run_repl


def run_demo():
    from wikiqa.demo import run_demo as _run_demo

    return _run_demo()


def run_eval():
    from wikiqa.eval.runner import run_eval as _run_eval

    return _run_eval()


def main(argv=None):
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:  # pragma: no cover
        pass

    parser = argparse.ArgumentParser(prog="wikiqa", description="Wikipedia QA CLI")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--demo", action="store_true", help="run the demo showcase")
    group.add_argument("--eval", action="store_true", help="run the eval suite")
    args = parser.parse_args(argv)

    if args.demo:
        run_demo()
    elif args.eval:
        run_eval()
    else:
        run_repl()


if __name__ == "__main__":
    main()
