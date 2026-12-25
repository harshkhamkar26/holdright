"""HoldRight evidence-updating debit-hold policy and 5 benchmark baselines."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from holdright.tracing import TraceSnapshot

from .models import HoldAction


@dataclass(frozen=True, slots=True)
class PolicyOutput:
    new_hold_minor: int
    action: HoldAction
    reason_code: str
    reason_detail: str
    escalate: bool = False


class BaseHoldPolicy(ABC):
    policy_name: str
    is_dynamic: bool = False
    uses_oracle_labels: bool = False

    @abstractmethod
    def decide(
        self,
        snapshot: TraceSnapshot,
        *,
        risk_prob: float,
        current_hold_minor: int,
        c_fp: float,
        c_fn: float,
        is_init: bool,
        customer_cleared: bool = False,
        oracle_is_illicit: bool | None = None,
    ) -> PolicyOutput: ...


def _odds_weight(p: float, c_fp: float, c_fn: float) -> float:
    """Interpretable Bayesian cost-odds weight g in [0, 1]."""
    p_c = min(max(p, 0.0), 1.0)
    num = p_c * max(c_fn, 0.0)
    den = num + (1.0 - p_c) * max(c_fp, 0.0)
    return num / den if den > 0.0 else 0.0


class HoldRightPolicy(BaseHoldPolicy):
    """Evidence-updating policy: consensus floor + cost-weighted disagreement band.

    When `alpha_init=0.0` (`holdright_start_low`), the very first hold starts at
    the strict multi-rule consensus floor `L` to test whether starting low lets
    too much stolen money escape before new evidence arrives.
    When `alpha_init=None` (`holdright_cost_init`), initial sizing immediately
    uses the Bayesian cost-odds weight `g(p, c_fp, c_fn)`.
    """

    is_dynamic = True

    def __init__(
        self,
        *,
        policy_name: str = "holdright_cost_init",
        alpha_init: float | None = None,
        delta_min_minor: int = 50_000,  # INR 500 dead-band hysteresis
        escalate_band_minor: int = 1_500_000,  # INR 15,000 uncertainty threshold
        escalate_hold_minor: int = 5_000_000,  # INR 50,000 high-value threshold
    ) -> None:
        self.policy_name = policy_name
        self.alpha_init = alpha_init
        self.delta_min_minor = delta_min_minor
        self.escalate_band_minor = escalate_band_minor
        self.escalate_hold_minor = escalate_hold_minor

    def decide(
        self,
        snapshot: TraceSnapshot,
        *,
        risk_prob: float,
        current_hold_minor: int,
        c_fp: float,
        c_fn: float,
        is_init: bool,
        customer_cleared: bool = False,
        oracle_is_illicit: bool | None = None,
    ) -> PolicyOutput:
        if customer_cleared:
            return PolicyOutput(
                new_hold_minor=0,
                action=HoldAction.RELEASE,
                reason_code="CUSTOMER_CLEARED",
                reason_detail="Verified explanation/invoice cleared hold.",
                escalate=False,
            )

        if snapshot.is_offramp:
            return PolicyOutput(
                new_hold_minor=0,
                action=HoldAction.MAINTAIN,
                reason_code="OPAQUE_OFFRAMP",
                reason_detail="Funds exited tracked rail; external recovery required.",
                escalate=True,
            )

        g = self.alpha_init if (is_init and self.alpha_init is not None) else _odds_weight(
            risk_prob, c_fp, c_fn
        )
        raw_target = snapshot.floor_minor + int(round(g * snapshot.band_minor))
        target = max(0, min(raw_target, snapshot.balance_minor))

        delta = target - current_hold_minor
        if not is_init and abs(delta) < self.delta_min_minor:
            return PolicyOutput(
                new_hold_minor=current_hold_minor,
                action=HoldAction.MAINTAIN,
                reason_code="WITHIN_HYSTERESIS",
                reason_detail=f"delta={delta} < deadband={self.delta_min_minor}; g={g:.3f}",
                escalate=False,
            )

        detail = (
            f"floor={snapshot.floor_minor}, band={snapshot.band_minor}, "
            f"p={risk_prob:.3f}, c_fp={c_fp:.2f}, c_fn={c_fn:.2f}, g={g:.3f}"
        )
        should_escalate = (
            snapshot.band_minor >= self.escalate_band_minor
            or target >= self.escalate_hold_minor
        )

        if target == 0:
            if current_hold_minor == 0:
                return PolicyOutput(
                    new_hold_minor=0,
                    action=HoldAction.MAINTAIN,
                    reason_code="ZERO_CONSENSUS_FLOOR",
                    reason_detail=detail,
                    escalate=should_escalate,
                )
            return PolicyOutput(
                new_hold_minor=0,
                action=HoldAction.RELEASE,
                reason_code="ZERO_TAINT_BOUND",
                reason_detail=detail,
                escalate=False,
            )
        if current_hold_minor == 0 and target > 0:
            return PolicyOutput(
                new_hold_minor=target,
                action=HoldAction.INIT_HOLD,
                reason_code="CONSENSUS_PLUS_RISK_BAND" if g > 0 else "CONSENSUS_FLOOR_ONLY",
                reason_detail=detail,
                escalate=should_escalate,
            )
        if target > current_hold_minor:
            return PolicyOutput(
                new_hold_minor=target,
                action=HoldAction.INCREASE,
                reason_code="NEW_TAINT_OR_RISK",
                reason_detail=detail,
                escalate=should_escalate,
            )
        return PolicyOutput(
            new_hold_minor=target,
            action=HoldAction.REDUCE,
            reason_code="DISSIPATION_OR_LOWER_RISK",
            reason_detail=detail,
            escalate=False,
        )


class BaselineStaticPolicy(BaseHoldPolicy):
    """One-time static hold baselines (do not resize after initial placement)."""

    is_dynamic = False

    def __init__(self, mode: str) -> None:
        if mode not in ("full_freeze", "onetime_fifo", "onetime_prop", "onetime_ceiling"):
            raise ValueError(f"Unknown static baseline mode: {mode!r}")
        self.mode = mode
        self.policy_name = mode

    def decide(
        self,
        snapshot: TraceSnapshot,
        *,
        risk_prob: float,
        current_hold_minor: int,
        c_fp: float,
        c_fn: float,
        is_init: bool,
        customer_cleared: bool = False,
        oracle_is_illicit: bool | None = None,
    ) -> PolicyOutput:
        if snapshot.is_offramp:
            return PolicyOutput(0, HoldAction.MAINTAIN, "OPAQUE_OFFRAMP", "External rail", False)
        if not is_init:
            return PolicyOutput(
                current_hold_minor,
                HoldAction.MAINTAIN,
                "STATIC_NO_RESIZE",
                f"Baseline {self.mode} holds once.",
                False,
            )
        if self.mode == "full_freeze":
            target = snapshot.balance_minor
        elif self.mode == "onetime_fifo":
            target = snapshot.fifo_minor
        elif self.mode == "onetime_prop":
            target = snapshot.prop_minor
        else:
            target = snapshot.ceiling_minor

        target = max(0, min(target, snapshot.balance_minor))
        action = HoldAction.INIT_HOLD if target > 0 else HoldAction.MAINTAIN
        return PolicyOutput(
            new_hold_minor=target,
            action=action,
            reason_code=f"STATIC_{self.mode.upper()}",
            reason_detail=f"One-time {self.mode} hold={target}",
            escalate=(target > 0),
        )


class OracleHindsightPolicy(BaseHoldPolicy):
    """Theoretical upper bound (ORACLE ONLY — reads held-out ground-truth label)."""

    policy_name = "oracle_hindsight"
    is_dynamic = True
    uses_oracle_labels = True

    def decide(
        self,
        snapshot: TraceSnapshot,
        *,
        risk_prob: float,
        current_hold_minor: int,
        c_fp: float,
        c_fn: float,
        is_init: bool,
        customer_cleared: bool = False,
        oracle_is_illicit: bool | None = None,
    ) -> PolicyOutput:
        if snapshot.is_offramp or customer_cleared or not oracle_is_illicit:
            return PolicyOutput(
                0,
                HoldAction.RELEASE if current_hold_minor > 0 else HoldAction.MAINTAIN,
                "ORACLE_CLEAN",
                "Oracle knows account is clean or cleared.",
                False,
            )
        target = min(snapshot.prop_minor, snapshot.balance_minor)
        if target == current_hold_minor:
            return PolicyOutput(target, HoldAction.MAINTAIN, "ORACLE_EXACT", "Exact match.", False)
        action = (
            HoldAction.INIT_HOLD
            if current_hold_minor == 0
            else (HoldAction.INCREASE if target > current_hold_minor else HoldAction.REDUCE)
        )
        return PolicyOutput(target, action, "ORACLE_EXACT", f"Oracle target={target}", False)
