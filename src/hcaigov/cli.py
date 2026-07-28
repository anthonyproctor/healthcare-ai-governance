"""Command line entry point.

    python -m hcaigov assess cases/epic_sepsis_model.yaml
    python -m hcaigov attributes
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from .assess import UseCase, assess
from .dossier import render
from .frameworks import load_frameworks, known_attributes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="hcaigov", description="Healthcare AI governance triage")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("assess", help="Assess a use case file and print its dossier")
    a.add_argument("path", type=Path)
    a.add_argument("-o", "--out", type=Path, help="Write the dossier to a file")

    sub.add_parser("attributes", help="List every attribute the rules can test")
    sub.add_parser("frameworks", help="List loaded frameworks and rule counts")

    args = ap.parse_args(argv)
    fws = load_frameworks()

    if args.cmd == "attributes":
        for name in sorted(known_attributes(fws)):
            print(name)
        return 0

    if args.cmd == "frameworks":
        for fw in fws.values():
            print(f"{fw.id:16s} {len(fw.rules):3d} rules  {fw.name}")
        return 0

    if args.cmd == "assess":
        raw = yaml.safe_load(args.path.read_text())
        result = assess(UseCase.from_dict(raw), fws)
        out = render(result, fws)
        if args.out:
            args.out.write_text(out)
            print(f"wrote {args.out}")
        else:
            print(out)
        # Non-zero exit when a prohibited-practice rule fired, so this can gate CI.
        return 2 if result.blocking else 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
