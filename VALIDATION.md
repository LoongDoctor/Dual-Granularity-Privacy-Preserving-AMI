# Validation

Last checked: 2026-08-11

Environment:

- Linux, Python 3.12.13
- Dependencies installed from `requirements.txt`
- Matplotlib 3.10.8 and SciencePlots 2.2.2

Commands and results:

```text
make test
45 passed

make verify-reference
status: PASS

make paper-figures
6 PDF/PNG figure pairs generated
```

The reference verifier checks the 720 complete-issuance records, 36 correctness
batches, eight misuse cases, archived batch counts, dataset metadata, and the
14 PDF/PNG files mirrored under `paper_artifacts/`.

Generated PDFs use embedded TrueType fonts. Python compilation, shell syntax,
TOML/YAML parsing, Markdown links, and the repository credential scan are also
checked before release.

The full 2048/3072-bit benchmark and UCI trace run were not repeated during
this repository update. Their original measurements remain under
`results/reference_run/`; this update changes figure presentation and
repository documentation only.
