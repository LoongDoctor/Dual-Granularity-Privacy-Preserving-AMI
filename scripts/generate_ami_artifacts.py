#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

from ami.plotting import generate_ami_figures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    for path in generate_ami_figures(args.input, args.output):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
