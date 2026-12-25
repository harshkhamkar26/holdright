"""Anti-leakage, causal rolling feature, and scorer unit tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np

from holdright.domain import DatasetSource, ReplayEvent, TransactionEvent
from holdright.features import ALL_FEATURES, CausalFeatureExtractor
from holdright.replay import EventTimeReplayEngine
from holdright.scoring import (
    LightGBMScorer,
    LogisticScorer,
    compute_metrics,
    score_rules_v1_one,
)

T0 = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)


def _tx(tx_id: str, minutes: int, src: str, dst: str, amount_minor: int, ch: str = "ACH"):
    ts = T0 + timedelta(minutes=minutes)
    return TransactionEvent(
        tx_id=tx_id,
        event_time=ts,
        visible_time=ts,
        from_account_id=src,
        to_account_id=dst,
        amount_paid_minor=amount_minor,
        payment_currency="INR",
        amount_received_minor=amount_minor,
        receiving_currency="INR",
        channel=ch,
        source=DatasetSource.HOLDRIGHT_SCENARIO,
    )


def test_causal_features_pre_tx_ordering_and_reverse_edge() -> None:
    ext = CausalFeatureExtractor()
    f1 = ext.extract_and_update(_tx("T1", 0, "B1:A", "B2:B", 500000))
    assert f1["src_out_count_prior"] == 0.0
    assert f1["pair_seen_prior"] == 0.0
    assert f1["reverse_edge_seen_prior"] == 0.0
    assert f1["is_cross_bank"] == 1.0

    # Return hop B -> A sees reverse edge + sender's recent inflow (pass-through dwell = 300s).
    f2 = ext.extract_and_update(_tx("T2", 5, "B2:B", "B1:A", 400000))
    assert f2["reverse_edge_seen_prior"] == 1.0
    assert f2["pair_seen_prior"] == 0.0
    assert f2["src_secs_since_last_in"] == 300.0
    assert f2["src_in_count_prior"] == 1.0

    # Repeat A -> B sees pair_seen_prior == 1.
    f3 = ext.extract_and_update(_tx("T3", 10, "B1:A", "B2:B", 100000))
    assert f3["pair_seen_prior"] == 1.0
    assert f3["src_out_count_prior"] == 1.0


def test_future_transactions_never_leak_into_features_or_rules() -> None:
    cutoff = T0 + timedelta(minutes=10)
    past = [
        _tx("T1", 0, "B1:V", "B2:M1", 1000000),
        _tx("T2", 4, "B2:M1", "B3:M2", 900000),
        _tx("T3", 10, "B3:M2", "B4:M3", 800000),
    ]
    future_a = [_tx("T4", 11, "B4:M3", "B1:V", 700000)]
    future_b = [
        _tx("T4X", 11, "B4:M3", "B2:M1", 99999999),
        _tx("T5X", 20, "B2:M1", "B1:V", 88888888),
    ]

    def run_prefix(txs: list[TransactionEvent]) -> list[tuple[dict[str, float], float, tuple[str, ...]]]:
        ext = CausalFeatureExtractor()
        out = []
        engine = EventTimeReplayEngine([ReplayEvent.from_transaction(t) for t in txs])
        for ev, _ in engine.stream(until_time=cutoff):
            assert isinstance(ev.payload, TransactionEvent)
            feats = ext.extract_and_update(ev.payload)
            sc, reasons = score_rules_v1_one(feats)
            out.append((feats, sc, reasons))
        return out

    res_a = run_prefix(past + future_a)
    res_b = run_prefix(past + future_b)
    res_base = run_prefix(past)
    assert res_a == res_b == res_base


def test_logreg_and_lightgbm_scorers_and_metrics_contract() -> None:
    rng = np.random.default_rng(7)
    n = 600
    X = rng.normal(size=(n, len(ALL_FEATURES))).astype(np.float32)
    y = ((X[:, 0] + X[:, 9]) > 2.0).astype(np.int32)
    # Ensure both classes exist in all splits.
    assert 10 < int(y.sum()) < n - 10

    idx = list(range(len(ALL_FEATURES)))
    lr = LogisticScorer(feature_indices=idx).fit(X[:350], y[:350]).calibrate(X[350:475], y[350:475])
    lgb = (
        LightGBMScorer(feature_indices=idx)
        .fit(X[:350], y[:350], X_early_stop=X[350:475], y_early_stop=y[350:475])
        .calibrate(X[350:475], y[350:475])
    )
    p_lr = lr.predict_proba(X[475:])
    p_lgb = lgb.predict_proba(X[475:])

    import io
    import joblib

    buf = io.BytesIO()
    joblib.dump({"lr": lr, "lgb": lgb}, buf)
    buf.seek(0)
    reloaded = joblib.load(buf)
    assert np.allclose(reloaded["lgb"].predict_proba(X[475:]), p_lgb)
    assert np.allclose(reloaded["lr"].predict_proba(X[475:]), p_lr)

    assert np.all((p_lr >= 0.0) & (p_lr <= 1.0))
    assert np.all((p_lgb >= 0.0) & (p_lgb <= 1.0))

    m_lr = compute_metrics(y[475:], p_lr)
    m_lgb = compute_metrics(y[475:], p_lgb)
    assert m_lr["roc_auc"] > 0.85
    assert m_lgb["roc_auc"] > 0.80
    assert "0.50%" in m_lr["at_review_capacity"]
