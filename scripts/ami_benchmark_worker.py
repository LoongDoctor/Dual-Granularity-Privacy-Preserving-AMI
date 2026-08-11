#!/usr/bin/env python3
"""Short-lived worker for one independent AMI benchmark batch."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from ami.batched_benchmark import run_ingestion_batch, run_online_batch
from rdhpre.paillier import PaillierPublicKey


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", choices=["ingestion", "online"], required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--keys", type=Path, required=True)
    parser.add_argument("--bits", type=int, required=True)
    parser.add_argument("--batch-index", type=int, required=True)
    parser.add_argument("--repetitions", type=int, default=10)
    parser.add_argument("--warmups", type=int, default=5)
    parser.add_argument("--window")
    parser.add_argument("--population", type=int)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = json.loads(args.inputs.read_text(encoding="utf-8"))
    keys = json.loads(args.keys.read_text(encoding="utf-8"))
    key = keys[str(args.bits)]
    public = PaillierPublicKey(n=int(key["n"]), g=int(key["g"]))
    args.output.parent.mkdir(parents=True, exist_ok=True)

    if args.task == "ingestion":
        if args.window is None:
            raise SystemExit("--window is required for ingestion")
        values = [int(value) for value in payload["encoded_values"][args.window]]
        rows = run_ingestion_batch(
            public,
            values=values,
            bit_size=args.bits,
            window=args.window,
            batch_index=args.batch_index,
            repetitions=args.repetitions,
            warmups=args.warmups,
        )
        pd.DataFrame(rows).to_csv(args.output, index=False)
    else:
        if args.population is None:
            raise SystemExit("--population is required for online")
        values = [int(value) for value in payload["encoded_values"]["15min"]]
        rows, correctness = run_online_batch(
            public,
            encoded_pool=values,
            population=args.population,
            bit_size=args.bits,
            batch_index=args.batch_index,
            repetitions=args.repetitions,
            warmups=args.warmups,
        )
        pd.DataFrame(rows).to_csv(args.output, index=False)
        args.output.with_suffix(".correctness.json").write_text(
            json.dumps(correctness, indent=2), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
