# AMI Publication Experiment Key Results

- Real trace: UCI ElectricityLoadDiagrams20112014, January 2014, 2,976 intervals and 361 active observed clients.
- Populations above 361 are deterministic trace-driven extensions and are never described as independent observed customers.
- 3 fresh processes × 10 measured repetitions = 30 measurements per configuration, after 5 warm-ups per process.
- All 36 online correctness batches matched the fixed-point plaintext aggregate; all 8 executable context attacks were rejected.

- 2048-bit online P50 fits 9.48 + 0.05543×meters ms (R²=0.999991); at 10,000 meters P50/P95/P99=563.13/572.09/572.89 ms.
- 3072-bit online P50 fits 29.95 + 0.11285×meters ms (R²=0.999992); at 10,000 meters P50/P95/P99=1158.54/1241.20/1252.89 ms.

- Largest lifecycle P95 is 0.544 ms for canonical_set_update at 10,000 meters.
- At 10,000 meters, aggregate-only release uses one release object rather than 10,000 and reduces release communication by 99.99% for every tested modulus/threshold configuration while disclosing no item opening.

## Interpretation

- The near-unity linear-fit R² separates a fixed Paillier opening cost from a population-dependent public multiplication cost.
- 3072-bit protection costs about three times 2048-bit protection, while online aggregation has roughly twice the per-meter slope.
- Tail inflation remains modest at the largest population in the isolated-process benchmark; raw batches are retained for audit.
- Aggregate-only release changes disclosure semantics, not only performance: the recipient receives one aggregate value and no individual opening values.