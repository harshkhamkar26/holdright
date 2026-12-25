"""Separately labelled synthetic scam & 2027-2028 adversarial scenario generator.

STRICT SEPARATION NOTE:
These scenarios are stylized UPI-speed synthetic test cases built to stress-test
HoldRight's evidence-updating hold logic and baselines. They are NOT real Indian
UPI data and are ALWAYS evaluated in a separate table from IBM AML HI-Small.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from holdright.domain import (
    Account,
    AccountArchetype,
    DatasetSource,
    EventType,
    EvidenceEvent,
    LabelRecord,
    ReplayEvent,
    TransactionEvent,
    to_minor_units,
)
from holdright.replay import apply_reporting_lag

BASE_TIME = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)

SCENARIO_FAMILIES: tuple[str, ...] = (
    "classic_layering",
    "split_smurfing",
    "delayed_hold_and_mix",
    "extra_hops_cycle",
    "innocent_merchant",
    "hold_gaming_2027",
    "deepfake_app_fast_drain",
)


@dataclass(slots=True)
class ScenarioCase:
    case_id: str
    family: str
    seed_tx_id: str
    seed_amount_minor: int
    complaint_lag: timedelta
    accounts: dict[str, Account]
    events: list[ReplayEvent]
    labels: list[LabelRecord]
    notes: str = ""
    metadata: dict[str, object] = field(default_factory=dict)


def _acct(
    acct_id: str,
    bank_id: str,
    archetype: AccountArchetype,
    balance_inr: str,
) -> Account:
    return Account(
        account_id=acct_id,
        bank_id=bank_id,
        currency="INR",
        initial_balance_minor=to_minor_units(balance_inr, "INR"),
        archetype=archetype,
        created_at=BASE_TIME - timedelta(days=90),
        source=DatasetSource.HOLDRIGHT_SCENARIO,
    )


def _tx(
    tx_id: str,
    offset: timedelta,
    src: str,
    dst: str,
    amount_inr: str,
    *,
    channel: str = "INSTANT_P2P",
    case_id: str,
) -> TransactionEvent:
    ts = BASE_TIME + offset
    amt = to_minor_units(amount_inr, "INR")
    return TransactionEvent(
        tx_id=tx_id,
        event_time=ts,
        visible_time=ts,
        from_account_id=src,
        to_account_id=dst,
        amount_paid_minor=amt,
        payment_currency="INR",
        amount_received_minor=amt,
        receiving_currency="INR",
        channel=channel,
        source=DatasetSource.HOLDRIGHT_SCENARIO,
        is_self_loop=(src == dst),
        case_hint=case_id,
    )


def generate_scenario(
    family: str,
    *,
    complaint_lag: timedelta = timedelta(minutes=30),
    seed: int = 42,
    include_customer_reply: bool = False,
) -> ScenarioCase:
    """Generate one deterministic, exact-INR synthetic scam or adversarial case."""
    if family not in SCENARIO_FAMILIES:
        raise ValueError(f"Unknown scenario family {family!r}; expected one of {SCENARIO_FAMILIES}")

    rng = random.Random(seed)
    jitter_s = rng.randint(0, 15)  # deterministic slight timing variation without gaming outcomes
    case_id = f"SC-{family.upper()}-{seed}"
    txs: list[TransactionEvent] = []
    extra_evidence: list[EvidenceEvent] = []
    labels: list[LabelRecord] = []
    accounts: dict[str, Account] = {}

    if family == "classic_layering":
        accounts = {
            "ACCT-V01": _acct("ACCT-V01", "BANK_A", AccountArchetype.VICTIM, "150000"),
            "ACCT-M01": _acct("ACCT-M01", "BANK_B", AccountArchetype.MULE, "20000"),
            "ACCT-M02": _acct("ACCT-M02", "BANK_C", AccountArchetype.MULE, "10000"),
            "ACCT-OFF1": _acct("ACCT-OFF1", "EXT_OFFRAMP", AccountArchetype.OFFRAMP_OPAQUE, "0"),
        }
        txs = [
            _tx(f"{case_id}-T1", timedelta(minutes=0), "ACCT-V01", "ACCT-M01", "100000", case_id=case_id),
            _tx(
                f"{case_id}-T2",
                timedelta(minutes=4, seconds=jitter_s),
                "ACCT-M01",
                "ACCT-M02",
                "85000",
                case_id=case_id,
            ),
            _tx(
                f"{case_id}-T3",
                timedelta(minutes=9, seconds=jitter_s),
                "ACCT-M02",
                "ACCT-OFF1",
                "70000",
                channel="ATM_CASHOUT",
                case_id=case_id,
            ),
        ]
        notes = "Linear 3-hop layering: victim -> L1 mule -> L2 mule -> cash-out."
        labels = [
            LabelRecord("ACCT-M01", True, "account_fraud", family),
            LabelRecord("ACCT-M02", True, "account_fraud", family),
            LabelRecord(txs[0].tx_id, True, "scenario_tainted", family, txs[0].amount_paid_minor),
        ]

    elif family == "split_smurfing":
        accounts = {
            "ACCT-V01": _acct("ACCT-V01", "BANK_A", AccountArchetype.VICTIM, "200000"),
            "ACCT-M01": _acct("ACCT-M01", "BANK_B", AccountArchetype.MULE, "5000"),
        }
        for i in range(2, 7):
            accounts[f"ACCT-M0{i}"] = _acct(f"ACCT-M0{i}", f"BANK_{i}", AccountArchetype.MULE, "15000")
        seed_tx = _tx(f"{case_id}-T0", timedelta(minutes=0), "ACCT-V01", "ACCT-M01", "125000", case_id=case_id)
        txs.append(seed_tx)
        for i in range(2, 7):
            txs.append(
                _tx(
                    f"{case_id}-T{i-1}",
                    timedelta(minutes=2 + i, seconds=jitter_s),
                    "ACCT-M01",
                    f"ACCT-M0{i}",
                    "24000",
                    case_id=case_id,
                )
            )
        notes = "Fan-out split into 5 equal sub-threshold mule transfers."
        labels = [LabelRecord(f"ACCT-M0{i}", True, "account_fraud", family) for i in range(1, 7)]

    elif family == "delayed_hold_and_mix":
        accounts = {
            "ACCT-V01": _acct("ACCT-V01", "BANK_A", AccountArchetype.VICTIM, "120000"),
            "ACCT-SAL": _acct("ACCT-SAL", "BANK_A", AccountArchetype.CORP, "500000"),
            "ACCT-M01": _acct("ACCT-M01", "BANK_B", AccountArchetype.MULE, "10000"),
            "ACCT-M02": _acct("ACCT-M02", "BANK_C", AccountArchetype.MULE, "5000"),
        }
        txs = [
            _tx(f"{case_id}-T1", timedelta(minutes=0), "ACCT-V01", "ACCT-M01", "60000", case_id=case_id),
            # Clean salary inflow commingles with tainted deposit before forwarding.
            _tx(f"{case_id}-T2", timedelta(hours=3), "ACCT-SAL", "ACCT-M01", "60000", channel="SALARY", case_id=case_id),
            _tx(f"{case_id}-T3", timedelta(hours=5), "ACCT-M01", "ACCT-M02", "70000", case_id=case_id),
        ]
        notes = "Commingled delayed forwarding creating strong FIFO/LIFO/Proportional divergence."
        labels = [
            LabelRecord("ACCT-M01", True, "account_fraud", family),
            LabelRecord("ACCT-M02", True, "account_fraud", family),
        ]

    elif family == "extra_hops_cycle":
        accounts = {
            "ACCT-V01": _acct("ACCT-V01", "BANK_A", AccountArchetype.VICTIM, "150000"),
            "ACCT-M01": _acct("ACCT-M01", "BANK_B", AccountArchetype.MULE, "10000"),
            "ACCT-M02": _acct("ACCT-M02", "BANK_C", AccountArchetype.MULE, "10000"),
            "ACCT-M03": _acct("ACCT-M03", "BANK_D", AccountArchetype.MULE, "10000"),
            "ACCT-C01": _acct("ACCT-C01", "BANK_E", AccountArchetype.COLLECTOR, "0"),
        }
        txs = [
            _tx(f"{case_id}-T1", timedelta(minutes=0), "ACCT-V01", "ACCT-M01", "90000", case_id=case_id),
            _tx(f"{case_id}-T2", timedelta(minutes=6), "ACCT-M01", "ACCT-M02", "80000", case_id=case_id),
            _tx(f"{case_id}-T3", timedelta(minutes=12), "ACCT-M02", "ACCT-M03", "70000", case_id=case_id),
            _tx(f"{case_id}-T4", timedelta(minutes=18), "ACCT-M03", "ACCT-M01", "50000", case_id=case_id),
            _tx(f"{case_id}-T5", timedelta(minutes=25), "ACCT-M01", "ACCT-C01", "55000", case_id=case_id),
        ]
        notes = "Multi-hop cycle (M01 -> M02 -> M03 -> M01) before consolidation to collector."
        labels = [
            LabelRecord("ACCT-M01", True, "account_fraud", family),
            LabelRecord("ACCT-M02", True, "account_fraud", family),
            LabelRecord("ACCT-M03", True, "account_fraud", family),
            LabelRecord("ACCT-C01", True, "account_fraud", family),
        ]

    elif family == "innocent_merchant":
        accounts = {
            "ACCT-V01": _acct("ACCT-V01", "BANK_A", AccountArchetype.VICTIM, "80000"),
            "ACCT-M01": _acct("ACCT-M01", "BANK_B", AccountArchetype.MULE, "5000"),
            "ACCT-SHOP": _acct("ACCT-SHOP", "BANK_C", AccountArchetype.MERCHANT, "200000"),
            "ACCT-CUST1": _acct("ACCT-CUST1", "BANK_D", AccountArchetype.SALARY, "40000"),
            "ACCT-CUST2": _acct("ACCT-CUST2", "BANK_E", AccountArchetype.SALARY, "40000"),
        }
        txs = [
            _tx(f"{case_id}-T1", timedelta(minutes=0), "ACCT-V01", "ACCT-M01", "50000", case_id=case_id),
            _tx(f"{case_id}-T2", timedelta(minutes=5), "ACCT-CUST1", "ACCT-SHOP", "12000", channel="MERCHANT_POS", case_id=case_id),
            _tx(f"{case_id}-T3", timedelta(minutes=10), "ACCT-M01", "ACCT-SHOP", "4000", channel="MERCHANT_POS", case_id=case_id),
            _tx(f"{case_id}-T4", timedelta(minutes=15), "ACCT-CUST2", "ACCT-SHOP", "18000", channel="MERCHANT_POS", case_id=case_id),
        ]
        notes = "False-positive stress test: innocent shop (₹2L balance) receives one ₹4k tainted spend."
        labels = [
            LabelRecord("ACCT-M01", True, "account_fraud", family),
            LabelRecord("ACCT-SHOP", False, "account_fraud", family),
        ]
        if include_customer_reply:
            extra_evidence.append(
                EvidenceEvent(
                    event_id=f"RSP-{case_id}-SHOP",
                    event_type=EventType.CUSTOMER_EXPLANATION,
                    event_time=BASE_TIME + complaint_lag + timedelta(days=1),
                    visible_time=BASE_TIME + complaint_lag + timedelta(days=1),
                    case_id=case_id,
                    account_id="ACCT-SHOP",
                    payload=(("outcome_hint", "invoice_verified"),),
                )
            )

    elif family == "hold_gaming_2027":
        # 2027-2028 adversarial threat: maximize FIFO vs LIFO disagreement so consensus floor -> 0.
        accounts = {
            "ACCT-V01": _acct("ACCT-V01", "BANK_A", AccountArchetype.VICTIM, "150000"),
            "ACCT-CLEAN": _acct("ACCT-CLEAN", "BANK_A", AccountArchetype.CORP, "300000"),
            "ACCT-M01": _acct("ACCT-M01", "BANK_B", AccountArchetype.MULE, "0"),
            "ACCT-OFF1": _acct("ACCT-OFF1", "EXT_OFFRAMP", AccountArchetype.OFFRAMP_OPAQUE, "0"),
        }
        txs = [
            # Equal clean + dirty inflows followed by half-withdrawal -> FIFO keeps 0 tainted,
            # LIFO keeps 100% tainted (or vice versa): consensus floor collapses!
            _tx(f"{case_id}-T1", timedelta(minutes=0), "ACCT-V01", "ACCT-M01", "50000", case_id=case_id),
            _tx(f"{case_id}-T2", timedelta(minutes=1), "ACCT-CLEAN", "ACCT-M01", "50000", case_id=case_id),
            _tx(f"{case_id}-T3", timedelta(minutes=2), "ACCT-M01", "ACCT-OFF1", "50000", channel="CROSS_RAIL", case_id=case_id),
        ]
        notes = "2027-28 adversary: exact 50/50 commingling forces FIFO=0, Prop=25k, LIFO=50k (floor=0)."
        labels = [LabelRecord("ACCT-M01", True, "account_fraud", family)]

    elif family == "deepfake_app_fast_drain":
        # 2027-2028 threat: clean victim coerced into instant multi-hop drain to opaque rail.
        accounts = {
            "ACCT-V01": _acct("ACCT-V01", "BANK_A", AccountArchetype.VICTIM, "250000"),
            "ACCT-M01": _acct("ACCT-M01", "BANK_B", AccountArchetype.MULE, "5000"),
            "ACCT-M02": _acct("ACCT-M02", "BANK_C", AccountArchetype.MULE, "5000"),
            "ACCT-VASP": _acct("ACCT-VASP", "EXT_VASP", AccountArchetype.OFFRAMP_OPAQUE, "0"),
        }
        txs = [
            _tx(f"{case_id}-T1", timedelta(seconds=0), "ACCT-V01", "ACCT-M01", "200000", channel="INSTANT_APP", case_id=case_id),
            _tx(f"{case_id}-T2", timedelta(seconds=25), "ACCT-M01", "ACCT-M02", "195000", channel="INSTANT_P2P", case_id=case_id),
            _tx(f"{case_id}-T3", timedelta(seconds=55), "ACCT-M02", "ACCT-VASP", "190000", channel="VASP_OFFRAMP", case_id=case_id),
        ]
        notes = "2027-28 threat: sub-minute deepfake APP scam draining to opaque VASP before complaints arrive."
        labels = [
            LabelRecord("ACCT-M01", True, "account_fraud", family),
            LabelRecord("ACCT-M02", True, "account_fraud", family),
        ]

    seed_tx = txs[0]
    events = [ReplayEvent.from_transaction(t) for t in txs]
    events.append(ReplayEvent.from_evidence(apply_reporting_lag(seed_tx, complaint_lag, case_id)))
    for ev in extra_evidence:
        events.append(ReplayEvent.from_evidence(ev))

    return ScenarioCase(
        case_id=case_id,
        family=family,
        seed_tx_id=seed_tx.tx_id,
        seed_amount_minor=seed_tx.amount_paid_minor,
        complaint_lag=complaint_lag,
        accounts=accounts,
        events=events,
        labels=labels,
        notes=notes,
        metadata={"seed": seed, "include_customer_reply": include_customer_reply},
    )


def generate_all_scenarios(
    *,
    complaint_lag: timedelta = timedelta(minutes=30),
    seed: int = 42,
) -> list[ScenarioCase]:
    """Generate one case from each of the 7 scenario families."""
    return [
        generate_scenario(fam, complaint_lag=complaint_lag, seed=seed + idx)
        for idx, fam in enumerate(SCENARIO_FAMILIES)
    ]
