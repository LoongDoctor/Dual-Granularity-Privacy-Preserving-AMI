# Experiment Protocol

1. Use the official UCI load diagrams archive and retain its CC BY 4.0 attribution.
2. Select a fixed calendar slice before examining performance results.
3. Preserve the 15-minute series and derive 1-hour and 24-hour windows by exact summation.
4. Use observed clients directly up to the available count; disclose every virtual client above that count.
5. Evaluate populations 50, 100, 500, 1,000, 5,000 and 10,000.
6. Run 2048- and 3072-bit Paillier configurations with 5 warmups and 30 recorded repetitions in the submission run.
7. Preserve every raw repetition and report P50/P95/P99; do not infer application latency from CPU-frequency conversion.
8. Assert encrypted aggregate equality against the fixed-point plaintext aggregate for every trial.
9. Execute the eight AMI context attacks and require all of them to be rejected.
10. Keep bottom-layer PRE and Paillier evidence separate from trace-driven application measurements.
