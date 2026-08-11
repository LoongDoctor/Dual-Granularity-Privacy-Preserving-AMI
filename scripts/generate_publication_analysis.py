#!/usr/bin/env python3
"""Generate publication tables and key metrics from archived experiment CSVs."""
from __future__ import annotations
import argparse
from pathlib import Path
import json
import numpy as np
import pandas as pd


def main() -> int:
    p=argparse.ArgumentParser()
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args=p.parse_args()
    root=args.input; out=args.output; out.mkdir(parents=True,exist_ok=True)
    online=pd.read_csv(root/'online_latency_summary.csv')
    ingestion=pd.read_csv(root/'ingestion_latency_summary.csv')
    lifecycle=pd.read_csv(root/'lifecycle_summary.csv')
    mode=pd.read_csv(root/'release_mode_comparison.csv')
    correctness=pd.read_csv(root/'correctness.csv')
    attacks=pd.read_csv(root/'attack_regressions.csv')

    q=online[online.operation=='online_aggregate_query'].copy()
    fits=[]
    for bits,g in q.groupby('paillier_bits'):
        g=g.sort_values('population')
        x=g.population.to_numpy(float); y=g.p50_ms.to_numpy(float)
        slope,intercept=np.polyfit(x,y,1)
        pred=intercept+slope*x
        denom=((y-y.mean())**2).sum()
        r2=1-float(((y-pred)**2).sum()/denom) if denom else 1.0
        maxrow=g.iloc[-1]
        fits.append({'paillier_bits':int(bits),'intercept_ms':float(intercept),'slope_ms_per_meter':float(slope),'r_squared':r2,'p50_max_ms':float(maxrow.p50_ms),'p95_max_ms':float(maxrow.p95_ms),'p99_max_ms':float(maxrow.p99_ms),'max_population':int(maxrow.population)})
    pd.DataFrame(fits).to_csv(out/'online_scaling_fit.csv',index=False)

    selected=q[q.population.isin([50,1000,10000])][['paillier_bits','population','p50_ms','p95_ms','p99_ms']]
    selected.to_csv(out/'selected_online_latency.csv',index=False)
    rel=mode[(mode.population==mode.population.max()) & (mode.threshold.isin(['1/1','3/5']))].copy()
    rel.to_csv(out/'selected_release_communication.csv',index=False)
    max_life=lifecycle.loc[lifecycle.p95_ms.idxmax()]
    metrics={'all_correct':bool(correctness.matches_plaintext.all()),'correctness_batches':int(len(correctness)),'all_attacks_rejected':bool(attacks.rejected.astype(bool).all()),'attack_count':int(len(attacks)),'max_lifecycle_p95_ms':float(max_life.p95_ms),'max_lifecycle_operation':str(max_life.operation),'max_lifecycle_population':int(max_life.population),'fits':fits}
    (out/'key_metrics.json').write_text(json.dumps(metrics,indent=2),encoding='utf-8')
    print(json.dumps(metrics,indent=2))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
