#!/usr/bin/env python3
"""Merge completed isolated AMI benchmark batches and generate publication artifacts."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys

import pandas as pd

from ami.dataset import DatasetSpec, load_electricity_load_diagrams
from ami.lifecycle import benchmark_lifecycle_operations
from ami.mode_comparison import build_mode_comparison
from ami.publication_plotting import generate_publication_figures
from ami.security_regression import run_ami_attack_regressions
from run_ami_publication_batched import latency_summary


def parse_args() -> argparse.Namespace:
    p=argparse.ArgumentParser()
    p.add_argument('--dataset', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--start', default='2014-01-01')
    p.add_argument('--end', default='2014-01-31')
    p.add_argument('--populations', type=int, nargs='+', default=[50,100,500,1000,5000,10000])
    p.add_argument('--bits', type=int, nargs='+', default=[2048,3072])
    p.add_argument('--batches', type=int, default=3)
    p.add_argument('--repetitions-per-batch', type=int, default=10)
    p.add_argument('--warmups', type=int, default=5)
    p.add_argument('--pool-size', type=int, default=16)
    p.add_argument('--scale', type=int, default=1000)
    p.add_argument('--seed', type=int, default=2026)
    p.add_argument(
        '--artifact-sizes',
        type=Path,
        default=Path(__file__).resolve().parents[1] / 'results' / 'reference_run' / 'lower_layer' / 'artifact_sizes.csv',
    )
    return p.parse_args()


def file_sha256(path: Path) -> str:
    d=sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024), b''):
            d.update(chunk)
    return d.hexdigest()


def required_batches(root: Path, bits: list[int], populations: list[int], batches: int):
    ingestion=[]; online=[]; correctness=[]
    for bsize in bits:
        for window in ('15min','1h','24h'):
            for batch in range(batches):
                ingestion.append(root/f'ingestion_{bsize}_{window}_b{batch}.csv')
        for pop in populations:
            for batch in range(batches):
                target=root/f'online_{bsize}_{pop}_b{batch}.csv'
                online.append(target)
                correctness.append(target.with_suffix('.correctness.json'))
    all_paths=ingestion+online+correctness
    missing=[p for p in all_paths if not p.exists() or p.stat().st_size==0]
    if missing:
        raise FileNotFoundError('missing/empty batch artifacts:\n'+'\n'.join(map(str,missing)))
    return ingestion,online,correctness


def main()->int:
    args=parse_args()
    output=args.output
    batch_dir=output/'batches'
    ingestion_files, online_files, correctness_files=required_batches(batch_dir,args.bits,args.populations,args.batches)

    ingestion=pd.concat([pd.read_csv(p) for p in ingestion_files], ignore_index=True)
    online=pd.concat([pd.read_csv(p) for p in online_files], ignore_index=True)
    correctness=pd.DataFrame([json.loads(p.read_text(encoding='utf-8')) for p in correctness_files])
    ingestion.to_csv(output/'ingestion_latency.csv', index=False)
    online.to_csv(output/'online_latency.csv', index=False)
    correctness.to_csv(output/'correctness.csv', index=False)
    latency_summary(ingestion).to_csv(output/'ingestion_latency_summary.csv', index=False)
    latency_summary(online).to_csv(output/'online_latency_summary.csv', index=False)

    total_repetitions=args.batches*args.repetitions_per_batch
    lifecycle_raw=benchmark_lifecycle_operations(args.populations,repetitions=total_repetitions)
    lifecycle_raw.to_csv(output/'lifecycle_raw.csv', index=False)
    latency_summary(lifecycle_raw).to_csv(output/'lifecycle_summary.csv', index=False)

    attacks=[row.__dict__ for row in run_ami_attack_regressions(min(args.bits))]
    attack_df=pd.DataFrame(attacks).rename(columns={'attack_id':'attack'})
    attack_df.to_csv(output/'attack_regressions.csv', index=False)
    (output/'attack_regressions.json').write_text(json.dumps(attacks, indent=2),encoding='utf-8')

    if not args.artifact_sizes.exists():
        raise FileNotFoundError(f'artifact-size reference not found: {args.artifact_sizes}')
    sizes=pd.read_csv(args.artifact_sizes)
    release_mode=build_mode_comparison(sizes,populations=args.populations,bits=args.bits,thresholds=['1/1','2/3','3/5']).rename(columns={'exposed_item_openings':'disclosed_item_openings'})
    release_mode.to_csv(output/'release_mode_comparison.csv', index=False)

    figures=generate_publication_figures(output, output/'figures')
    frame=load_electricity_load_diagrams(args.dataset,start=args.start,end=args.end)
    try:
        import gmpy2
        gmp_version=gmpy2.version()
    except Exception:
        gmp_version=None
    try:
        import scienceplots
        scienceplots_version=getattr(scienceplots,'__version__','installed')
    except Exception:
        scienceplots_version=None
    manifest={
      'dataset':DatasetSpec.uci_electricity_load_diagrams().to_dict(),
      'dataset_sha256':file_sha256(args.dataset),
      'selected_start':str(frame.index.min()),
      'selected_end':str(frame.index.max()),
      'intervals':int(frame.shape[0]),
      'active_observed_clients':int(frame.shape[1]),
      'populations':args.populations,
      'bits':args.bits,
      'windows':['15min','1h','24h'],
      'batches':args.batches,
      'repetitions_per_batch':args.repetitions_per_batch,
      'total_repetitions':total_repetitions,
      'warmups_per_batch':args.warmups,
      'pool_size':args.pool_size,
      'fixed_point_scale':args.scale,
      'seed':args.seed,
      'process_isolation':'Each 10-repetition batch ran in a fresh process; raw batch files are retained.',
      'online_workload_disclosure':'Online aggregation cycles a real-trace-derived pool of valid Paillier ciphertexts; offline ProtectReading is measured separately.',
      'virtual_population_disclosure':'Populations above the observed client count are deterministic trace-driven virtual meters; trace_population_map.csv records every source, scale and day shift.',
      'all_correct':bool(correctness['matches_plaintext'].all()),
      'all_attacks_rejected':bool(attack_df['rejected'].astype(bool).all()),
      'ingestion_batch_count':len(ingestion_files),
      'online_batch_count':len(online_files),
      'figure_files':[str(p.relative_to(output)) for p in figures],
      'python':sys.version,
      'platform':platform.platform(),
      'gmpy2':gmp_version,
      'scienceplots':scienceplots_version,
      'publication_eligible':True,
    }
    (output/'experiment_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps(manifest,indent=2))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
