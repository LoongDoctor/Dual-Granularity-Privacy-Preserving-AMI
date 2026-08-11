# Dual-Granularity Privacy-Preserving AMI Access

[中文说明](README_CN.md)

Prototype and evaluation code for:

> **Dual-Granularity Privacy-Preserving AMI Access for Aggregate Verification and Bounded Record Inspection**

The repository contains the protocol implementation, experiment scripts,
archived measurements, and the figures and tables used in the manuscript. New
runs are written to `outputs/`; the archived results are left unchanged.

## Setup

Python 3.12 or later is recommended.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Run the tests and check the archived results:

```bash
make test
make verify-reference
```

## Dataset

The experiments use the UCI
[`ElectricityLoadDiagrams20112014`](https://doi.org/10.24432/C58C86) dataset
(CC BY 4.0).

- Expected file: `electricityloaddiagrams20112014.zip`
- SHA-256: `f6c4d0e0df12ecdb9ea008dd6eef3518adb52c559d04a9bac2e1b81dcfc8d4e1`

The UCI archive is not included. Download it from UCI, verify the checksum, and
place it at `data/electricityloaddiagrams20112014.zip`, or pass its absolute
path to the experiment command.

## Reproduce the paper figures

Six figures can be rebuilt directly from the archived CSV files:

```bash
make paper-figures
```

The observational UCI case also requires the source dataset:

```bash
make paper-figures-with-data \
  DATASET=/absolute/path/electricityloaddiagrams20112014.zip
```

Generated files are written to `outputs/paper_artifacts/`. The exact files used
in the manuscript are kept under `paper_artifacts/`; their data sources are
listed in [docs/RESULTS_PROVENANCE.md](docs/RESULTS_PROVENANCE.md).

## Run the experiments

Quick functional check:

```bash
make quick
```

Full experiment suite:

```bash
make full \
  DATASET=/absolute/path/electricityloaddiagrams20112014.zip \
  OUTPUT=outputs/full_run
```

The full suite evaluates 2048- and 3072-bit Paillier configurations, meter
populations from 50 to 10,000, ad-hoc and periodic release paths, lifecycle
operations, and eight direct misuse cases. Runtime depends on the host.

## Repository layout

```text
src/                    protocol and AMI evaluation modules
scripts/                experiment, plotting, and verification entry points
tests/                  correctness, security, lifecycle, and plotting tests
data/                   dataset instructions and checksum
results/reference_run/  archived measurements and derived results
paper_artifacts/         figures and tables used in the manuscript
docs/                   experiment and provenance notes
```

## Interpretation limits

- The UCI data do not contain demand-response dispatch, intervention, contract,
  feeder-topology, or fault labels. The baseline-to-event result is an
  observational verification case, not a causal response estimate.
- The first 361 active clients are observed. Larger populations are
  deterministic trace-based extensions recorded in
  `trace_population_map.csv`.
- Timing results describe a local prototype. WAN, database durability, HSM,
  queueing, and field service-level delays are outside the measurement.
- The system comparison is serialized-payload accounting, not a runtime
  benchmark of four independent implementations.

## Citation and license

Citation metadata are provided in `CITATION.cff`.

The repository is publicly accessible for scholarly review and reproducibility
inspection, but it is not released under an open-source license. The authors'
code and artifacts remain **All Rights Reserved**. UCI data and third-party
software retain their own licenses; see `THIRD_PARTY_NOTICES.md`.
