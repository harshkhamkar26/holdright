"""Streamlit investigator dashboard for HoldRight (synthetic research prototype).

Run locally:
    streamlit run src/holdright/dashboard/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

SRC_DIR = Path(__file__).resolve().parents[2]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from holdright.api.service import (  # noqa: E402
    POLICY_REGISTRY,
    compare_policies,
    get_case_bundle,
    load_benchmark_reports,
)
from holdright.ingestion import SCENARIO_FAMILIES  # noqa: E402

st.set_page_config(
    page_title="HoldRight — Evidence-Updating Debit-Hold Explorer",
    page_icon="🛡️",
    layout="wide",
)

st.title("HoldRight — Evidence-Updating Debit-Hold Explorer")
st.warning(
    "**Research prototype on synthetic data only.** Not connected to live banks, NPCI, I4C, or "
    "CFCFRMS. Pseudonymous IDs only (`ACCT-xxxx`). **Does not claim RBI compliance.**"
)

with st.sidebar:
    st.header("Scenario Controls")
    family = st.selectbox("Scenario Family", options=SCENARIO_FAMILIES, index=5)
    lag_minutes = st.slider("Complaint Arrival Lag (minutes)", min_value=0, max_value=1440, value=30, step=5)
    policy_name = st.selectbox("Active Policy", options=POLICY_REGISTRY, index=0)
    include_reply = st.checkbox("Include merchant invoice reply (day 1)", value=True)
    st.caption(
        "Tip: Try `hold_gaming_2027` to see FIFO vs LIFO collapse the consensus floor to ₹0, "
        "or `deepfake_app_fast_drain` at 30m lag to see why post-complaint holds fail."
    )

bundle = get_case_bundle(
    family,
    lag_minutes=lag_minutes,
    policy_name=policy_name,
    include_customer_reply=include_reply,
)
comp = compare_policies(
    family,
    lag_minutes=lag_minutes,
    include_customer_reply=include_reply,
)

sim = bundle["simulation"]
audit_info = bundle["audit_integrity"]

st.caption(f"**Case `{bundle['case']['case_id']}`:** {bundle['case']['notes']}")
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Seed Amount", f"₹{bundle['case']['seed_inr']:,.2f}")
c2.metric("Stolen Intercepted", f"{sim['intercept_pct']:.1f}%")
c3.metric("Innocent ₹-Days Held", f"{sim['innocent_inr_days']:,.0f}")
c4.metric("Wrong Holds", str(sim["wrong_hold_accounts"]))
c5.metric(
    "Audit Chain",
    "VALID" if audit_info["is_valid"] else f"BROKEN@{audit_info['first_broken_index']}",
    f"{audit_info['n_records']} records",
)

tab_trail, tab_holds, tab_compare, tab_rbi = st.tabs(
    [
        "Money Trail & Disagreement Band",
        "Hold History & Reasons",
        "Policy vs 5 Baselines",
        "RBI Timeline & Benchmarks",
    ]
)

with tab_trail:
    st.subheader("Directed Money Trail (Exact Minor-Unit Conservation)")
    dot_lines = ['digraph G {', '  rankdir=LR;', '  node [shape=box, style="rounded,filled", fontname="Arial"];']
    for node in bundle["trail"]["nodes"]:
        color = "#fee2e2" if node["is_offramp"] else ("#fef3c7" if node["band_inr"] > 0 else "#e0f2fe")
        label = (
            f"{node['account_id']}\\n({node['archetype']})\\n"
            f"Bal: ₹{node['balance_inr']:,.0f}\\n"
            f"Floor: ₹{node['floor_inr']:,.0f} | Band: ₹{node['band_inr']:,.0f}"
        )
        dot_lines.append(f'  "{node["account_id"]}" [label="{label}", fillcolor="{color}"];')
    for edge in bundle["trail"]["edges"]:
        ecolor = "#dc2626" if edge["is_seed"] else "#475569"
        elabel = f"₹{edge['amount_inr']:,.0f} ({edge['channel']})"
        dot_lines.append(
            f'  "{edge["from_account"]}" -> "{edge["to_account"]}" [label="{elabel}", color="{ecolor}"];'
        )
    dot_lines.append("}")
    st.graphviz_chart("\n".join(dot_lines), use_container_width=True)

    df_nodes = pd.DataFrame(bundle["trail"]["nodes"])
    st.dataframe(
        df_nodes[
            [
                "account_id",
                "archetype",
                "is_offramp",
                "balance_inr",
                "fifo_inr",
                "prop_inr",
                "lifo_inr",
                "floor_inr",
                "ceiling_inr",
                "band_inr",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )
    chart_df = df_nodes.set_index("account_id")[["fifo_inr", "prop_inr", "lifo_inr"]]
    st.bar_chart(chart_df)

    st.caption("Conservation reconciliation across all 3 tracing rules:")
    st.json(bundle["trail"]["conservation"])

with tab_holds:
    st.subheader(f"Append-Only Hold History (`{policy_name}`)")
    if bundle["hold_history"]:
        st.dataframe(pd.DataFrame(bundle["hold_history"]), use_container_width=True, hide_index=True)
    else:
        st.info("No hold records emitted for this scenario and policy.")

with tab_compare:
    st.subheader(f"Live Comparison on `{family}` (lag = {lag_minutes} min)")
    df_comp = pd.DataFrame(comp["policies"])
    st.dataframe(df_comp, use_container_width=True, hide_index=True)
    col_a, col_b = st.columns(2)
    with col_a:
        st.caption("Stolen Money Intercepted (%)")
        st.bar_chart(df_comp.set_index("policy_name")[["intercept_pct"]])
    with col_b:
        st.caption("Innocent ₹-Days Held (lower is better)")
        st.bar_chart(df_comp.set_index("policy_name")[["innocent_inr_days"]])

with tab_rbi:
    st.subheader("Simulated Case Workflow Timeline (RBI/2026-27/311 Excerpts)")
    st.json(bundle["workflow"])

    reports = load_benchmark_reports()
    if "phase2_ml_val" in reports:
        st.subheader("Phase 2 — IBM AML HI-Small Causal Risk Scoring (Val-Eval: 2022-09-08)")
        p2_rows = []
        for mname, m in reports["phase2_ml_val"]["val_eval_metrics"].items():
            p2_rows.append(
                {
                    "model": mname,
                    "pr_auc": round(m["pr_auc"], 4),
                    "roc_auc": round(m["roc_auc"], 4),
                    "brier": round(m["brier_score"], 5),
                    "ece": round(m["ece_10bin"], 5),
                    "recall_at_0.5pct": round(m["at_review_capacity"]["0.50%"]["recall_at_k"], 4),
                }
            )
        st.dataframe(pd.DataFrame(p2_rows), use_container_width=True, hide_index=True)

    if "phase4_policy_benchmark" in reports:
        st.subheader("Phase 4 — 42-Case Mixed Workload Benchmark (lag = 30m, cap = 15/day)")
        p4_rows = [
            {
                "policy": k,
                "weighted_intercept_pct": round(v["weighted_intercept_pct"], 2),
                "innocent_inr_days": round(v["total_innocent_inr_days"], 1),
                "wrong_holds": v["total_wrong_hold_accounts"],
                "escalations": v["total_escalations"],
                "expiry_rate_pct": round(v["queue_expiry_rate"] * 100.0, 1),
            }
            for k, v in reports["phase4_policy_benchmark"]["mixed_42_with_reply"].items()
        ]
        st.dataframe(pd.DataFrame(p4_rows), use_container_width=True, hide_index=True)
