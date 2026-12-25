"""Causal online tabular and rolling graph feature extractor.

Every feature for a transaction at time `t` is computed strictly from state
accumulated from earlier transactions (`<= t`, strictly prior to applying the
current transaction). No future edges, future balances, or labels are readable.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

from holdright.domain import TransactionEvent

CHANNEL_IDS: dict[str, int] = {
    "ACH": 0,
    "Wire": 1,
    "Cheque": 2,
    "Credit Card": 3,
    "Cash": 4,
    "Bitcoin": 5,
    "Reinvestment": 6,
    "INSTANT_P2P": 7,
    "INSTANT_APP": 8,
    "MERCHANT_POS": 9,
    "SALARY": 10,
    "ATM_CASHOUT": 11,
    "CROSS_RAIL": 12,
    "VASP_OFFRAMP": 13,
    "SIM_TRANSFER": 14,
}

CURRENCY_IDS: dict[str, int] = {
    "US Dollar": 0,
    "Euro": 1,
    "Swiss Franc": 2,
    "Yuan": 3,
    "Shekel": 4,
    "Rupee": 5,
    "UK Pound": 6,
    "Canadian Dollar": 7,
    "Australian Dollar": 8,
    "Mexican Peso": 9,
    "Yen": 10,
    "Brazil Real": 11,
    "Ruble": 12,
    "Saudi Riyal": 13,
    "Bitcoin": 14,
    "INR": 5,
    "USD": 0,
    "EUR": 1,
    "SYNTH": 15,
}

TABULAR_FEATURES: tuple[str, ...] = (
    "log_amount_paid",
    "is_round_amount",
    "is_fx_mismatch",
    "is_cross_bank",
    "hour_of_day",
    "day_of_week",
    "channel_id",
    "currency_id",
    "is_self_loop",
)

GRAPH_FEATURES: tuple[str, ...] = (
    "src_out_count_prior",
    "src_in_count_prior",
    "dst_in_count_prior",
    "dst_out_count_prior",
    "src_unique_dst_prior",
    "dst_unique_src_prior",
    "src_out_count_24h",
    "src_in_sum_24h_log",
    "src_secs_since_last_in",
    "pair_seen_prior",
    "reverse_edge_seen_prior",
)

ALL_FEATURES: tuple[str, ...] = TABULAR_FEATURES + GRAPH_FEATURES

_WINDOW_24H_SEC = 86400


@dataclass(slots=True)
class _AcctState:
    out_count: int = 0
    in_count: int = 0
    last_in_sec: int = -1
    out_times_24h: deque[int] | None = None
    in_events_24h: deque[tuple[int, float]] | None = None
    # Capped unique counterparty sets to bound memory on giant hubs (e.g., banks/merchants).
    out_peers: set[int] | None = None
    in_peers: set[int] | None = None


class CausalFeatureExtractor:
    """Memory-bounded online feature extractor for causal event-time streams.

    Works on both domain `TransactionEvent` objects and lightweight integer-indexed
    tuples (used by the 4.5M-row HI-Small streaming trainer) via the exact same
    feature math to eliminate train-serve skew.
    """

    def __init__(
        self,
        *,
        max_degree_track: int = 256,
        max_edge_memory: int = 3_000_000,
    ) -> None:
        self._max_degree = max_degree_track
        self._max_edge_memory = max_edge_memory
        self._acct_to_idx: dict[str, int] = {}
        self._bank_to_idx: dict[str, int] = {}
        self._states: dict[int, _AcctState] = {}
        # Directed edges encoded as `(src_idx << 32) | dst_idx` for compact RAM usage.
        self._edges: set[int] = set()
        self._edge_order: deque[int] = deque()

    def _intern_acct(self, account_id: str) -> int:
        idx = self._acct_to_idx.get(account_id)
        if idx is None:
            idx = len(self._acct_to_idx)
            self._acct_to_idx[account_id] = idx
        return idx

    def _get_state(self, acct_idx: int) -> _AcctState:
        st = self._states.get(acct_idx)
        if st is None:
            st = _AcctState()
            self._states[acct_idx] = st
        return st

    def _prune_24h(self, st: _AcctState, now_sec: int) -> None:
        cutoff = now_sec - _WINDOW_24H_SEC
        if st.out_times_24h:
            dq = st.out_times_24h
            while dq and dq[0] < cutoff:
                dq.popleft()
        if st.in_events_24h:
            dq_in = st.in_events_24h
            while dq_in and dq_in[0][0] < cutoff:
                dq_in.popleft()

    def _remember_edge(self, key: int) -> None:
        if key in self._edges:
            return
        if len(self._edges) >= self._max_edge_memory:
            oldest = self._edge_order.popleft()
            self._edges.discard(oldest)
        self._edges.add(key)
        self._edge_order.append(key)

    def extract_and_update_raw(
        self,
        *,
        ts_epoch_sec: int,
        hour_of_day: int,
        day_of_week: int,
        src_idx: int,
        dst_idx: int,
        is_cross_bank: int,
        amount_paid_major: float,
        channel_id: int,
        currency_id: int,
        is_fx_mismatch: int,
        is_self_loop: int,
    ) -> list[float]:
        """Compute 20 causal features purely from pre-tx state, then update state."""
        src = self._get_state(src_idx)
        dst = self._get_state(dst_idx)

        self._prune_24h(src, ts_epoch_sec)

        src_out_24h = len(src.out_times_24h) if src.out_times_24h else 0
        src_in_sum_24h = sum(v for _, v in src.in_events_24h) if src.in_events_24h else 0.0
        secs_since_in = float(ts_epoch_sec - src.last_in_sec) if src.last_in_sec >= 0 else -1.0

        fwd_key = (src_idx << 32) | dst_idx
        rev_key = (dst_idx << 32) | src_idx
        pair_seen = 1.0 if fwd_key in self._edges else 0.0
        rev_seen = 1.0 if rev_key in self._edges else 0.0

        is_round = (
            1.0
            if amount_paid_major >= 100.0
            and abs(amount_paid_major - round(amount_paid_major / 100.0) * 100.0) < 1e-6
            else 0.0
        )

        feats = [
            # Tabular (9)
            math.log1p(max(0.0, amount_paid_major)),
            is_round,
            float(is_fx_mismatch),
            float(is_cross_bank),
            float(hour_of_day),
            float(day_of_week),
            float(channel_id),
            float(currency_id),
            float(is_self_loop),
            # Causal graph & rolling behavior (11)
            float(src.out_count),
            float(src.in_count),
            float(dst.in_count),
            float(dst.out_count),
            float(len(src.out_peers)) if src.out_peers else 0.0,
            float(len(dst.in_peers)) if dst.in_peers else 0.0,
            float(src_out_24h),
            math.log1p(max(0.0, src_in_sum_24h)),
            secs_since_in,
            pair_seen,
            rev_seen,
            # Note: kept exact count = 20 (9 tabular + 11 graph).
        ]

        # Update rolling state AFTER computing features (strict causality).
        src.out_count += 1
        dst.in_count += 1
        dst.last_in_sec = ts_epoch_sec

        if src.out_times_24h is None:
            src.out_times_24h = deque()
        src.out_times_24h.append(ts_epoch_sec)

        if dst.in_events_24h is None:
            dst.in_events_24h = deque()
        dst.in_events_24h.append((ts_epoch_sec, amount_paid_major))

        if src.out_peers is None:
            src.out_peers = set()
        if len(src.out_peers) < self._max_degree:
            src.out_peers.add(dst_idx)

        if dst.in_peers is None:
            dst.in_peers = set()
        if len(dst.in_peers) < self._max_degree:
            dst.in_peers.add(src_idx)

        self._remember_edge(fwd_key)
        return feats

    def extract_and_update(self, tx: TransactionEvent) -> dict[str, float]:
        """Domain-object wrapper sharing the exact same causal math."""
        src_idx = self._intern_acct(tx.from_account_id)
        dst_idx = self._intern_acct(tx.to_account_id)
        from_bank = tx.from_account_id.split(":", 1)[0]
        to_bank = tx.to_account_id.split(":", 1)[0]
        scale = 10**8 if tx.payment_currency in ("BTC", "Bitcoin") else (
            1 if tx.payment_currency in ("JPY", "Yen") else 100
        )
        amt_major = tx.amount_paid_minor / scale
        vec = self.extract_and_update_raw(
            ts_epoch_sec=int(tx.event_time.timestamp()),
            hour_of_day=tx.event_time.hour,
            day_of_week=tx.event_time.weekday(),
            src_idx=src_idx,
            dst_idx=dst_idx,
            is_cross_bank=1 if from_bank != to_bank else 0,
            amount_paid_major=amt_major,
            channel_id=CHANNEL_IDS.get(tx.channel, len(CHANNEL_IDS)),
            currency_id=CURRENCY_IDS.get(tx.payment_currency, len(CURRENCY_IDS)),
            is_fx_mismatch=1 if tx.is_fx_mismatch else 0,
            is_self_loop=1 if tx.is_self_loop else 0,
        )
        return dict(zip(ALL_FEATURES, vec, strict=True))
