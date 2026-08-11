# TSG AMI Dataset Acquisition

## Selected dataset

- Dataset: **UCI ElectricityLoadDiagrams20112014**
- DOI: **10.24432/C58C86**
- License: **CC BY 4.0**
- Official page: `https://archive.ics.uci.edu/dataset/321/electricityloaddiagrams20112014`
- Official archive: `https://archive.ics.uci.edu/static/public/321/electricityloaddiagrams20112014.zip`
- Expected archive member: `LD2011_2014.txt`

The official metadata reports 370 clients and 15-minute measurements. The
compressed archive is large, so it is intentionally not bundled into the
artifact. Download it from UCI, verify that the archive contains
`LD2011_2014.txt`, and run:

```bash
PYTHONPATH=src python scripts/run_ami_trace_experiments.py \
  --dataset /path/to/electricityloaddiagrams20112014.zip \
  --output results/uci_full \
  --start 2014-01-01 --end 2014-01-31 \
  --populations 50 100 500 1000 5000 10000 \
  --bits 2048 3072 --repetitions 30
```

## Disclosure rule for scale-up

Only up to 370 columns are independently observed customers. Population targets
above that count use deterministic trace-driven virtual meters. Each virtual
meter's source profile, day shift, scaling factor and seed are written to
`trace_population_map.csv`. Such targets must be described as *trace-driven
scaling workloads*, not as deployments containing 5,000 or 10,000 observed
smart meters.

## Development fixture

`data/fixture/synthetic_uci_format_fixture.txt` exists only to validate parsers,
cryptographic correctness and the artifact pipeline. Results generated with
`--development-fixture` carry
`publication_eligible=false` and must never appear as real-data results.
