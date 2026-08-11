#!/usr/bin/env python3
from __future__ import annotations
import argparse
from pathlib import Path
import numpy as np
import pandas as pd


def main() -> int:
    p=argparse.ArgumentParser()
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--resamples', type=int, default=2000)
    p.add_argument('--seed', type=int, default=20260722)
    args=p.parse_args()
    raw=pd.read_csv(args.input)
    required={'strategy','population','paillier_bits','total_ms'}
    missing=required-set(raw.columns)
    if missing:
        raise SystemExit(f'missing columns: {sorted(missing)}')
    rng=np.random.default_rng(args.seed)
    rows=[]
    quantiles=[.5,.95,.99]
    for keys,g in raw.groupby(['strategy','population','paillier_bits']):
        vals=g['total_ms'].to_numpy(float)
        boot=np.empty((args.resamples,3),dtype=float)
        for i in range(args.resamples):
            sample=rng.choice(vals,size=len(vals),replace=True)
            boot[i,:]=np.quantile(sample,quantiles)
        row={'strategy':keys[0],'population':int(keys[1]),'paillier_bits':int(keys[2]),'repetitions':len(vals)}
        for j,name in enumerate(['p50','p95','p99']):
            row[f'{name}_ms']=float(np.quantile(vals,quantiles[j]))
            row[f'{name}_ci_low_ms']=float(np.quantile(boot[:,j],.025))
            row[f'{name}_ci_high_ms']=float(np.quantile(boot[:,j],.975))
        rows.append(row)
    out=pd.DataFrame(rows).sort_values(['strategy','paillier_bits','population'])
    args.output.parent.mkdir(parents=True,exist_ok=True)
    out.to_csv(args.output,index=False)
    print(out.to_string(index=False))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
