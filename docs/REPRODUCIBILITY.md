# Reproducibility Levels

## Level 1: Verify frozen evidence

This level does not re-run cryptography. It verifies the immutable archived files and manuscript assets:

```bash
make verify-reference
```

## Level 2: Regenerate figures from archived measurements

This level reads the archived CSV files and regenerates six manuscript figures:

```bash
make paper-figures
```

Add the verified UCI archive to regenerate the seventh figure:

```bash
make paper-figures-with-data DATASET=/absolute/path/electricityloaddiagrams20112014.zip
```

## Level 3: Quick cryptographic regression

```bash
make quick
```

The quick run uses reduced parameters and writes to `outputs/quick_demo/`. It is a functional check and must not replace the archived 2048/3072-bit results in the manuscript.

## Level 4: Full re-execution

```bash
make full DATASET=/absolute/path/electricityloaddiagrams20112014.zip OUTPUT=outputs/full_run
```

The full run can be lengthy. Preserve host information, Python version, dependency versions, command line, random seed, and raw outputs before comparing absolute timings. Hardware-dependent timings are not expected to be byte-identical; correctness, configuration structure, serialized sizes, and trend interpretation should remain consistent.

## macOS notes

If the `gmpy2` wheel is unavailable for the active platform:

```bash
brew install gmp mpfr libmpc
pip install gmpy2==2.3.1
pip install -r requirements.txt
```

Docker provides the most comparable Linux environment:

```bash
docker build -t tsg-ami-artifact .
docker run --rm tsg-ami-artifact
```
