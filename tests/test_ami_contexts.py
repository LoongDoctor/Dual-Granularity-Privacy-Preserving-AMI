from ami.contexts import AMIAggregateScope, AMIItemScope


def test_item_scope_canonical_label_changes_for_each_operational_field():
    base = AMIItemScope(
        region="R1",
        feeder="F1",
        meter="M1",
        window_start="2014-01-01T00:00:00Z",
        window_end="2014-01-01T00:15:00Z",
        purpose="maintenance",
    )
    variants = [
        base.__class__(**{**base.as_dict(), "region": "R2"}),
        base.__class__(**{**base.as_dict(), "feeder": "F2"}),
        base.__class__(**{**base.as_dict(), "meter": "M2"}),
        base.__class__(**{**base.as_dict(), "window_end": "2014-01-01T00:30:00Z"}),
        base.__class__(**{**base.as_dict(), "purpose": "billing-audit"}),
    ]

    labels = {base.canonical_label(), *(variant.canonical_label() for variant in variants)}
    assert len(labels) == 6


def test_aggregate_scope_is_order_independent_but_membership_sensitive():
    first = AMIAggregateScope(
        region="R1",
        feeder="F1",
        meters=("M3", "M1", "M2"),
        window_start="2014-01-01T00:00:00Z",
        window_end="2014-01-01T01:00:00Z",
        purpose="dr-verification",
    )
    reordered = AMIAggregateScope(
        region="R1",
        feeder="F1",
        meters=("M2", "M3", "M1"),
        window_start=first.window_start,
        window_end=first.window_end,
        purpose=first.purpose,
    )
    changed = AMIAggregateScope(
        region="R1",
        feeder="F1",
        meters=("M1", "M2"),
        window_start=first.window_start,
        window_end=first.window_end,
        purpose=first.purpose,
    )

    assert first.canonical_label() == reordered.canonical_label()
    assert first.canonical_label() != changed.canonical_label()
