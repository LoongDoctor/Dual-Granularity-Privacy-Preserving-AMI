from ami.security_regression import run_ami_attack_regressions


def test_all_eight_ami_attack_regressions_reject_misuse():
    results = run_ami_attack_regressions(paillier_bits=1024)
    assert len(results) == 8
    assert all(result.rejected for result in results)
    assert {result.attack_id for result in results} == {
        "cross-meter",
        "cross-feeder",
        "cross-window",
        "cross-purpose",
        "item-to-aggregate",
        "aggregate-to-item",
        "aggregate-set-substitution",
        "stale-epoch-replay",
    }
