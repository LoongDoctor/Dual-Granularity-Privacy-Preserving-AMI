from pathlib import Path

import pytest

from scripts.verify_reference_results import VerificationError, verify_reference_run


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def test_verify_reference_run_accepts_packaged_evidence() -> None:
    report = verify_reference_run(REPOSITORY_ROOT)

    assert report["complete_issuance_rows"] == 720
    assert report["complete_issuance_configurations"] == 24
    assert report["base_correctness_batches"] == 36
    assert report["attack_regressions"] == 8
    assert report["paper_figure_files"] == 14
    assert report["archived_batch_files"] == 90
    assert report["online_latency_rows"] == 1440
    assert report["ingestion_latency_rows"] == 180
    assert report["lifecycle_rows"] == 720
    assert report["trace_population_rows"] == 16650


def test_verify_reference_run_rejects_missing_repository(tmp_path: Path) -> None:
    with pytest.raises(VerificationError, match="missing required file"):
        verify_reference_run(tmp_path)


def test_shell_entrypoints_preserve_existing_pythonpath() -> None:
    for name in ("run_quick_demo.sh", "run_full_experiments.sh"):
        script = (REPOSITORY_ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert 'export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"' in script


def test_quick_demo_uses_packaged_reference_summary() -> None:
    script = (REPOSITORY_ROOT / "scripts" / "run_quick_demo.sh").read_text(
        encoding="utf-8"
    )
    assert "results/reference_run/online_latency_summary.csv" in script


def test_experiment_entrypoints_use_packaged_artifact_sizes() -> None:
    for name in (
        "run_ami_publication_batched.py",
        "finalize_ami_publication_batched.py",
        "run_ami_trace_experiments.py",
    ):
        script = (REPOSITORY_ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert "reference_results" not in script
        assert "reference_run" in script


def test_trace_development_fixture_is_packaged() -> None:
    fixture = REPOSITORY_ROOT / "data" / "fixture" / "synthetic_uci_format_fixture.txt"
    assert fixture.is_file()
    script = (REPOSITORY_ROOT / "scripts" / "run_ami_trace_experiments.py").read_text(
        encoding="utf-8"
    )
    assert '"data" / "fixture" / "synthetic_uci_format_fixture.txt"' in script
