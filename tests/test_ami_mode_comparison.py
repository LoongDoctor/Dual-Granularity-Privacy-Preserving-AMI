import pandas as pd

from ami.mode_comparison import build_mode_comparison


def test_aggregate_only_uses_one_release_and_exposes_no_item_openings():
    sizes = pd.DataFrame(
        [
            {"scheme": "RD-HPRE-2048", "artifact": "paillier_ciphertext", "bytes": 512},
            {"scheme": "RD-HPRE-2048", "artifact": "capsule_bytes", "bytes": 98},
            {"scheme": "RD-HPRE-2048", "artifact": "dem_ciphertext_bytes", "bytes": 296},
            {"scheme": "RD-HPRE-2048", "artifact": "condition_public_key_bytes", "bytes": 33},
            {"scheme": "RD-HPRE-2048", "artifact": "context_tag_bytes", "bytes": 32},
            {"scheme": "RD-HPRE-2048", "artifact": "cfrags_2of3", "bytes": 718},
        ]
    )
    table = build_mode_comparison(sizes, populations=[100], bits=[2048], thresholds=["2/3"])
    item = table[table["mode"] == "item-level-all-records"].iloc[0]
    aggregate = table[table["mode"] == "aggregate-only"].iloc[0]

    assert item["release_objects"] == 100
    assert aggregate["release_objects"] == 1
    assert item["exposed_item_openings"] == 100
    assert aggregate["exposed_item_openings"] == 0
    assert aggregate["release_bytes"] * 50 < item["release_bytes"]
