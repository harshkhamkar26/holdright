"""Explainable rules-v1 baseline scorer and shared RiskScore contract."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from holdright.features import ALL_FEATURES

_IDX = {name: i for i, name in enumerate(ALL_FEATURES)}


@dataclass(frozen=True, slots=True)
class RiskScore:
    account_id: str
    as_of_time: datetime
    model_version: str
    raw_score: float
    calibrated_prob: float
    reason_codes: tuple[str, ...]


def score_rules_v1_matrix(X: np.ndarray) -> tuple[np.ndarray, list[list[str]]]:
    """Deterministic, zero-training explainable risk rule baseline.

    Scores each transaction in [0, 1] using weighted red-flag points:
    - RF-ACH-WIRE: ACH or Wire or Bitcoin rail (+0.20)
    - RF-CROSSBANK: cross-bank hop (+0.10)
    - RF-PASSTHROUGH: sender received money within last 6 hours (+0.20)
    - RF-FANOUT: sender sent to >= 4 unique prior peers (+0.15)
    - RF-NEW-PAIR: first-ever transfer between this pair (+0.10)
    - RF-REVERSE: reverse edge previously observed (bounce/cycle) (+0.15)
    - RF-FX: currency mismatch (+0.05)
    - RF-HIGH-AMT: log1p(amount_paid) >= 9.2 (~10k+ units) (+0.05)
    """
    n = X.shape[0]
    scores = np.zeros(n, dtype=np.float32)

    channel = X[:, _IDX["channel_id"]]
    is_risky_rail = (channel == 0) | (channel == 1) | (channel == 5) | (channel == 13)
    is_cross_bank = X[:, _IDX["is_cross_bank"]] > 0.5
    secs_since_in = X[:, _IDX["src_secs_since_last_in"]]
    is_passthrough = (secs_since_in >= 0) & (secs_since_in <= 21600)
    is_fanout = X[:, _IDX["src_unique_dst_prior"]] >= 4
    is_new_pair = X[:, _IDX["pair_seen_prior"]] < 0.5
    is_reverse = X[:, _IDX["reverse_edge_seen_prior"]] > 0.5
    is_fx = X[:, _IDX["is_fx_mismatch"]] > 0.5
    is_high_amt = X[:, _IDX["log_amount_paid"]] >= 9.2

    scores += 0.20 * is_risky_rail
    scores += 0.10 * is_cross_bank
    scores += 0.20 * is_passthrough
    scores += 0.15 * is_fanout
    scores += 0.10 * is_new_pair
    scores += 0.15 * is_reverse
    scores += 0.05 * is_fx
    scores += 0.05 * is_high_amt
    scores = np.clip(scores, 0.0, 1.0)

    # Reason codes only materialized for small batches (avoids 4.5M Python lists).
    reasons: list[list[str]] = []
    if n <= 10000:
        for i in range(n):
            rc: list[str] = []
            if is_risky_rail[i]:
                rc.append("RF-RISKY-RAIL")
            if is_cross_bank[i]:
                rc.append("RF-CROSSBANK")
            if is_passthrough[i]:
                rc.append("RF-PASSTHROUGH")
            if is_fanout[i]:
                rc.append("RF-FANOUT")
            if is_new_pair[i]:
                rc.append("RF-NEW-PAIR")
            if is_reverse[i]:
                rc.append("RF-REVERSE")
            if is_fx[i]:
                rc.append("RF-FX")
            if is_high_amt[i]:
                rc.append("RF-HIGH-AMT")
            reasons.append(rc)
    return scores, reasons


def score_rules_v1_one(features: dict[str, float]) -> tuple[float, tuple[str, ...]]:
    vec = np.array([[features[name] for name in ALL_FEATURES]], dtype=np.float32)
    scores, reasons = score_rules_v1_matrix(vec)
    return float(scores[0]), tuple(reasons[0])
