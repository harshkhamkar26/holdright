"""Exact integer minor-unit taint tracers: FIFO, LIFO, Proportional & MultiRuleTracer.

Legal/forensic analogies (see docs/04_prior_work_and_licenses.md):
- FIFO: Clayton's Case (1816) — oldest deposits leave first.
- LIFO: newest deposits leave first.
- Proportional (haircut): Barlow Clowes / pari passu — outflows carry the account's
  exact tainted fraction (integer floor; invariant-checked to avoid overdraft).

Conservation guarantee:
For every rule, `sum(tainted in tracked accounts) + sum(tainted in opaque off-ramps)
== seed_amount_minor` with zero rounding drift on every single transfer.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
from datetime import datetime

from holdright.domain import Account, AccountArchetype, TransactionEvent

from .models import ConservationReport, TraceSnapshot


@dataclass(slots=True)
class _Lot:
    """Homogeneous fund lot (`is_tainted` True => 100% tainted, False => 100% clean)."""

    amount_minor: int
    is_tainted: bool


class BaseTracer(ABC):
    rule_name: str

    def __init__(
        self,
        *,
        accounts: dict[str, Account] | None = None,
        offramp_accounts: set[str] | None = None,
        strict_balances: bool = True,
    ) -> None:
        self._strict_balances = strict_balances
        self._offramps: set[str] = set(offramp_accounts or ())
        self._balances: dict[str, int] = {}
        self._seed_amount_minor: int = 0
        self._seed_tx_id: str | None = None
        if accounts:
            for acct_id, acct in accounts.items():
                self._register_initial_balance(acct_id, acct.initial_balance_minor)
                if acct.archetype == AccountArchetype.OFFRAMP_OPAQUE:
                    self._offramps.add(acct_id)

    @abstractmethod
    def _register_initial_balance(self, account_id: str, amount_minor: int) -> None: ...

    @abstractmethod
    def _inject_implicit_clean(self, account_id: str, amount_minor: int) -> None: ...

    @abstractmethod
    def _move_funds(self, src: str, dst: str, amount_minor: int, *, seed_taint: bool) -> None: ...

    @abstractmethod
    def tainted_balance(self, account_id: str) -> int: ...

    @abstractmethod
    def _all_tainted_items(self) -> list[tuple[str, int]]: ...

    def balance(self, account_id: str) -> int:
        return self._balances.get(account_id, 0)

    def apply_transfer(self, tx: TransactionEvent, *, is_seed: bool = False) -> None:
        """Apply one settled transfer in exact minor units."""
        if tx.is_self_loop or tx.from_account_id == tx.to_account_id:
            return
        if tx.is_fx_mismatch:
            raise ValueError(
                f"Conservation tracing requires single-currency transfers; got FX mismatch in {tx.tx_id}"
            )
        amt = tx.amount_paid_minor
        if amt == 0:
            return

        src, dst = tx.from_account_id, tx.to_account_id
        src_bal = self._balances.get(src, 0)
        if src_bal < amt:
            if self._strict_balances:
                raise ValueError(
                    f"[{self.rule_name}] Overdraft on {src} in {tx.tx_id}: bal={src_bal} < amt={amt}"
                )
            deficit = amt - src_bal
            self._balances[src] = src_bal + deficit
            self._inject_implicit_clean(src, deficit)

        if is_seed:
            if self._seed_tx_id is not None:
                raise ValueError(f"Seed tx already set to {self._seed_tx_id!r}")
            self._seed_tx_id = tx.tx_id
            self._seed_amount_minor = amt

        self._move_funds(src, dst, amt, seed_taint=is_seed)
        self._balances[src] = self._balances.get(src, 0) - amt
        self._balances[dst] = self._balances.get(dst, 0) + amt

    def is_offramp(self, account_id: str) -> bool:
        return account_id in self._offramps

    def check_conservation(self) -> ConservationReport:
        tracked = 0
        dissipated = 0
        for acct_id, val in self._all_tainted_items():
            if val == 0:
                continue
            if acct_id in self._offramps:
                dissipated += val
            else:
                tracked += val
        return ConservationReport(
            rule_name=self.rule_name,
            seed_amount_minor=self._seed_amount_minor,
            in_tracked_accounts_minor=tracked,
            dissipated_offramps_minor=dissipated,
            is_exact=(tracked + dissipated == self._seed_amount_minor),
        )


class _LotOrderTracer(BaseTracer):
    """Shared exact homogeneous-lot engine for FIFO (popleft) and LIFO (pop)."""

    _pop_oldest: bool

    def __init__(
        self,
        *,
        accounts: dict[str, Account] | None = None,
        offramp_accounts: set[str] | None = None,
        strict_balances: bool = True,
    ) -> None:
        self._lots: dict[str, deque[_Lot]] = {}
        self._tainted_cache: dict[str, int] = {}
        super().__init__(
            accounts=accounts,
            offramp_accounts=offramp_accounts,
            strict_balances=strict_balances,
        )

    def _register_initial_balance(self, account_id: str, amount_minor: int) -> None:
        self._balances[account_id] = amount_minor
        dq = deque[_Lot]()
        if amount_minor > 0:
            dq.append(_Lot(amount_minor=amount_minor, is_tainted=False))
        self._lots[account_id] = dq
        self._tainted_cache[account_id] = 0

    def _inject_implicit_clean(self, account_id: str, amount_minor: int) -> None:
        dq = self._lots.setdefault(account_id, deque())
        # Prepend implicit opening balance so prior clean funds behave as oldest deposits.
        dq.appendleft(_Lot(amount_minor=amount_minor, is_tainted=False))

    def _append_lot(self, acct_id: str, amount_minor: int, is_tainted: bool) -> None:
        if amount_minor <= 0:
            return
        dq = self._lots.setdefault(acct_id, deque())
        if dq and dq[-1].is_tainted == is_tainted:
            dq[-1].amount_minor += amount_minor
        else:
            dq.append(_Lot(amount_minor=amount_minor, is_tainted=is_tainted))
        if is_tainted:
            self._tainted_cache[acct_id] = self._tainted_cache.get(acct_id, 0) + amount_minor

    def _move_funds(self, src: str, dst: str, amount_minor: int, *, seed_taint: bool) -> None:
        dq = self._lots.setdefault(src, deque())
        remaining = amount_minor
        moved_segments: list[tuple[int, bool]] = []

        while remaining > 0:
            lot = dq[0] if self._pop_oldest else dq[-1]
            take = min(lot.amount_minor, remaining)
            lot.amount_minor -= take
            remaining -= take
            if lot.amount_minor == 0:
                dq.popleft() if self._pop_oldest else dq.pop()
            if lot.is_tainted:
                self._tainted_cache[src] = self._tainted_cache.get(src, 0) - take
            moved_segments.append((take, lot.is_tainted))

        if seed_taint:
            # The seeded stolen transfer injects freshly tainted funds into the destination.
            self._seed_amount_minor = amount_minor
            self._append_lot(dst, amount_minor, True)
        else:
            for seg_amt, seg_tainted in moved_segments:
                self._append_lot(dst, seg_amt, seg_tainted)

    def tainted_balance(self, account_id: str) -> int:
        return self._tainted_cache.get(account_id, 0)

    def _all_tainted_items(self) -> list[tuple[str, int]]:
        return list(self._tainted_cache.items())


class FIFOTracer(_LotOrderTracer):
    """First-In, First-Out (Clayton's Case) taint attribution."""

    rule_name = "FIFO"
    _pop_oldest = True


class LIFOTracer(_LotOrderTracer):
    """Last-In, First-Out taint attribution."""

    rule_name = "LIFO"
    _pop_oldest = False


class ProportionalTracer(BaseTracer):
    """Proportional (haircut / Barlow Clowes) taint attribution in exact minor units."""

    rule_name = "PROPORTIONAL"

    def __init__(
        self,
        *,
        accounts: dict[str, Account] | None = None,
        offramp_accounts: set[str] | None = None,
        strict_balances: bool = True,
    ) -> None:
        self._tainted: dict[str, int] = {}
        super().__init__(
            accounts=accounts,
            offramp_accounts=offramp_accounts,
            strict_balances=strict_balances,
        )

    def _register_initial_balance(self, account_id: str, amount_minor: int) -> None:
        self._balances[account_id] = amount_minor
        self._tainted[account_id] = 0

    def _inject_implicit_clean(self, account_id: str, amount_minor: int) -> None:
        self._tainted.setdefault(account_id, 0)

    def _move_funds(self, src: str, dst: str, amount_minor: int, *, seed_taint: bool) -> None:
        src_bal = self._balances.get(src, 0)
        src_t = self._tainted.get(src, 0)

        if seed_taint:
            self._tainted[dst] = self._tainted.get(dst, 0) + amount_minor
            return

        if src_t == 0 or src_bal == 0:
            return

        # Integer floor of proportional taint; clamp strictly inside valid bounds.
        t_out = (amount_minor * src_t) // src_bal
        clean_bal = src_bal - src_t
        t_out = max(t_out, amount_minor - clean_bal)
        t_out = min(t_out, amount_minor, src_t)

        self._tainted[src] = src_t - t_out
        self._tainted[dst] = self._tainted.get(dst, 0) + t_out

    def tainted_balance(self, account_id: str) -> int:
        return self._tainted.get(account_id, 0)

    def _all_tainted_items(self) -> list[tuple[str, int]]:
        return list(self._tainted.items())


class MultiRuleTracer:
    """Runs FIFO, LIFO & Proportional in lockstep for one case.

    Supports realistic delayed complaint activation: records already-settled
    transactions strictly up to `as_of_time`, then replays them once when
    `activate_case(seed_tx_id)` fires (zero future leakage!).
    """

    def __init__(
        self,
        case_id: str,
        *,
        accounts: dict[str, Account] | None = None,
        offramp_accounts: set[str] | None = None,
        strict_balances: bool = True,
    ) -> None:
        self.case_id = case_id
        self._accounts = accounts
        self._offramp_accounts = offramp_accounts
        self._strict_balances = strict_balances
        self._history: list[TransactionEvent] = []
        self._active = False
        self._seed_tx_id: str | None = None
        self._snap_seq = 0
        self._fifo: FIFOTracer | None = None
        self._lifo: LIFOTracer | None = None
        self._prop: ProportionalTracer | None = None
        self._touched_accounts: set[str] = set()

    @property
    def is_active(self) -> bool:
        return self._active

    def _build_tracers(self) -> None:
        kwargs = {
            "accounts": self._accounts,
            "offramp_accounts": self._offramp_accounts,
            "strict_balances": self._strict_balances,
        }
        self._fifo = FIFOTracer(**kwargs)
        self._lifo = LIFOTracer(**kwargs)
        self._prop = ProportionalTracer(**kwargs)

    def observe_transaction(self, tx: TransactionEvent) -> None:
        """Record a visible settled transaction; propagate immediately if case is active."""
        self._history.append(tx)
        if not self._active:
            return
        self._propagate(tx)

    def activate_case(self, seed_tx_id: str) -> None:
        """Seed taint on `seed_tx_id` by replaying strictly past-seen transactions."""
        if self._active:
            raise ValueError(f"Case {self.case_id!r} is already active")
        if not any(tx.tx_id == seed_tx_id for tx in self._history):
            raise ValueError(f"Seed tx {seed_tx_id!r} not yet visible in history")
        self._seed_tx_id = seed_tx_id
        self._build_tracers()
        self._active = True
        for tx in self._history:
            self._propagate(tx)

    def _propagate(self, tx: TransactionEvent) -> None:
        assert self._fifo is not None and self._lifo is not None and self._prop is not None
        is_seed = tx.tx_id == self._seed_tx_id
        self._fifo.apply_transfer(tx, is_seed=is_seed)
        self._lifo.apply_transfer(tx, is_seed=is_seed)
        self._prop.apply_transfer(tx, is_seed=is_seed)
        if self._fifo.tainted_balance(tx.to_account_id) > 0 or (
            self._lifo.tainted_balance(tx.to_account_id) > 0
        ) or (self._prop.tainted_balance(tx.to_account_id) > 0):
            self._touched_accounts.add(tx.to_account_id)

    def snapshot_account(
        self, account_id: str, *, event_id: str, as_of_time: datetime
    ) -> TraceSnapshot:
        if not self._active or self._fifo is None or self._lifo is None or self._prop is None:
            raise RuntimeError("Case not active; call activate_case() first")
        self._snap_seq += 1
        return TraceSnapshot.build(
            snapshot_id=f"SN-{self.case_id}-{self._snap_seq:05d}",
            case_id=self.case_id,
            event_id=event_id,
            account_id=account_id,
            as_of_time=as_of_time,
            balance_minor=self._fifo.balance(account_id),
            fifo_minor=self._fifo.tainted_balance(account_id),
            lifo_minor=self._lifo.tainted_balance(account_id),
            prop_minor=self._prop.tainted_balance(account_id),
            is_offramp=self._fifo.is_offramp(account_id),
        )

    def snapshot_all_touched(self, *, event_id: str, as_of_time: datetime) -> list[TraceSnapshot]:
        return [
            self.snapshot_account(acct, event_id=event_id, as_of_time=as_of_time)
            for acct in sorted(self._touched_accounts)
        ]

    def conservation_reports(self) -> dict[str, ConservationReport]:
        if not self._active or self._fifo is None or self._lifo is None or self._prop is None:
            raise RuntimeError("Case not active; call activate_case() first")
        return {
            "FIFO": self._fifo.check_conservation(),
            "LIFO": self._lifo.check_conservation(),
            "PROPORTIONAL": self._prop.check_conservation(),
        }
