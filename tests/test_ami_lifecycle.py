from ami.lifecycle import benchmark_lifecycle_operations


def test_lifecycle_benchmark_reports_join_offline_set_update_and_revoke():
    rows = benchmark_lifecycle_operations([50, 100], repetitions=3)
    assert set(rows["operation"]) == {
        "meter_join",
        "meter_offline",
        "canonical_set_update",
        "epoch_revocation",
    }
    assert set(rows["population"]) == {50, 100}
    assert len(rows) == 2 * 4 * 3
    assert (rows["latency_ms"] >= 0).all()
