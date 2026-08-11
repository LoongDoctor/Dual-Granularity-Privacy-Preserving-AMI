# Code Manifest

## Protocol prototype

- `src/rdhpre/paillier.py`: Paillier key generation, encryption, aggregation, and opening.
- `src/rdhpre/context.py`: canonical authorization context encoding.
- `src/rdhpre/conditioned_umbral.py`: context-derived Umbral wrapper.
- `src/rdhpre/scheme.py`: item and aggregate-capability prototype.
- `src/rdhpre/benchmark.py`: lower-layer cryptographic benchmarks.

## AMI experiment modules

- `src/ami/dataset.py`: UCI ZIP/TXT parser and validation.
- `src/ami/workloads.py`: observed and deterministic trace-driven workloads.
- `src/ami/encoding.py`: fixed-point encoding and wraparound checks.
- `src/ami/contexts.py`: AMI labels and authorization contexts.
- `src/ami/security_regression.py`: executable direct context-misuse cases.
- `src/ami/lifecycle.py`: join, offline, set-update, and epoch operations.
- `src/ami/publication_suite.py`: experiment orchestration utilities.
- `src/ami/publication_plotting.py`: evaluation figures and figure-data validation.

## Main entry points

- `scripts/run_quick_demo.sh`: dependencies, tests, reduced cryptographic run, and plots.
- `scripts/run_full_experiments.sh`: full 2048/3072-bit experiment orchestration.
- `scripts/run_ami_publication_batched.py`: isolated batch runner.
- `scripts/run_complete_issuance.py`: ad-hoc and periodic complete release paths.
- `scripts/compute_bootstrap_ci.py`: deterministic bootstrap intervals.
- `scripts/generate_figures.py`: complete-path scaling, ECDF, and path comparison figures.
- `scripts/reproduce_paper_artifacts.py`: seven manuscript figures and three tables.
- `scripts/verify_reference_results.py`: frozen-evidence and figure-byte verification.

## Evidence directories

- `results/reference_run/`: complete archived run, including raw batches and all generated figures.
- `paper_artifacts/`: exact assets included in the current manuscript.
- `outputs/`: untracked local output from new executions.
