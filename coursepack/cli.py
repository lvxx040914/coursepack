"""CLI entry point for coursepack: `coursepack check` and `coursepack build`."""

from __future__ import annotations

import argparse
import json
import os
import sys

from .bundler import build_coursepack
from .qc import run_qc


def _cmd_check(args: argparse.Namespace) -> int:
    with open(args.input, "r", encoding="utf-8") as fh:
        text = fh.read()
    base_dir = os.path.dirname(os.path.abspath(args.input))
    rep = run_qc(text, base_dir=base_dir, source_path=os.path.basename(args.input))
    if args.json:
        print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(rep.format_text())
    if args.strict and not rep.passed_strict:
        return 1
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    try:
        stats = build_coursepack(
            args.input,
            args.output,
            strict=args.strict,
            katex_dir=args.katex_dir,
            max_image_width=args.max_image_width,
            image_quality=args.image_quality,
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.qc_report:
        rdir = os.path.dirname(os.path.abspath(args.qc_report))
        if rdir:
            os.makedirs(rdir, exist_ok=True)
        with open(args.qc_report, "w", encoding="utf-8") as fh:
            json.dump(stats.to_dict(), fh, ensure_ascii=False, indent=2)

    print(json.dumps(stats.to_dict(), ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="coursepack", description="Single-file offline interactive lecture compiler")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pc = sub.add_parser("check", help="Run pre-compile academic quality checks")
    pc.add_argument("input", help="Input Markdown file")
    pc.add_argument("--json", action="store_true")
    pc.add_argument("--strict", action="store_true")
    pc.set_defaults(func=_cmd_check)

    pb = sub.add_parser("build", help="Compile Markdown or PDF into a zero-external-link single-file HTML lecture")
    pb.add_argument("input", help="Input Markdown (.md) or PDF (.pdf) file")
    pb.add_argument("-o", "--output", required=True, help="Output single-file .html path")
    pb.add_argument("--qc-report", default=None, help="Optional path to write JSON QC & build stats")
    pb.add_argument("--katex-dir", default=None, help="Path to local offline KaTeX directory (optional)")
    pb.add_argument("--max-image-width", type=int, default=1200)
    pb.add_argument("--image-quality", type=int, default=82)
    pb.add_argument("--strict", action="store_true", help="Abort build if QC reports any error")
    pb.set_defaults(func=_cmd_build)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
