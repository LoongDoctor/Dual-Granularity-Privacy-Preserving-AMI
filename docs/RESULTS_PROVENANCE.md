# Results and Figure Provenance

The repository distinguishes immutable archived evidence from newly generated outputs. `results/reference_run/` and `paper_artifacts/` are release evidence; `outputs/` is disposable local output.

| Manuscript artifact | Evidence type | Primary input | Reproduction entry point |
|---|---|---|---|
| `fig_dr_verification_case` | Observational UCI workload | UCI source archive plus `paper_artifacts/data/dr_case_spec.json` | `scripts/reproduce_paper_artifacts.py --dataset ...` |
| `fig_complete_issuance_scaling` | Measured local prototype timing | `results/reference_run/expert_stage/complete_issuance_summary.csv` | `scripts/reproduce_paper_artifacts.py` |
| `fig_complete_issuance_ecdf` | Measured local prototype timing | `results/reference_run/expert_stage/complete_issuance_raw.csv` | `scripts/reproduce_paper_artifacts.py` |
| `fig_release_path_ablation` | Measured core/full-path timing | complete-issuance summary plus `results/reference_run/online_latency_summary.csv` | `scripts/reproduce_paper_artifacts.py` |
| `fig_system_baseline_tradeoff` | Analytical storage and release accounting | `paper_artifacts/data/system_baseline_10k.csv` and lower-layer serialized sizes | `scripts/reproduce_paper_artifacts.py` |
| `fig_lifecycle_heatmap` | Measured metadata-operation timing | `results/reference_run/lifecycle_summary.csv` | `scripts/reproduce_paper_artifacts.py` |
| `fig_attack_regression` | Executable direct-misuse outcomes and first rejecting guard | `results/reference_run/attack_regressions.csv` | `scripts/reproduce_paper_artifacts.py` |

## Reference-run contents

- `results/reference_run/batches/`: isolated raw online and ingestion batches and correctness records.
- `results/reference_run/online_latency.csv`: every base online latency observation.
- `results/reference_run/ingestion_latency.csv`: every base ingestion observation.
- `results/reference_run/correctness.csv`: 36 aggregate-correctness batch results.
- `results/reference_run/attack_regressions.csv`: eight direct context-misuse outcomes.
- `results/reference_run/lifecycle_raw.csv`: lifecycle timing repetitions.
- `results/reference_run/trace_population_map.csv`: provenance of every observed or virtual meter at each scale.
- `results/reference_run/expert_stage/complete_issuance_raw.csv`: 720 full-path observations.
- `results/reference_run/expert_stage/complete_issuance_bootstrap_ci.csv`: deterministic 2,000-resample intervals.

## Verification

Run:

```bash
make verify-reference
```

The verifier checks row counts, grouping, correctness, selected manuscript metrics, dataset metadata, and exact equality between the 14 paper figure files and their archived counterparts.

## Interpretation

The UCI case is observational. The architecture plot is analytical. The guard
matrix shows which validation layer first rejects each constructed misuse case;
it is not a statistical success-rate plot. The remaining figures are generated
from measured experiment records.
