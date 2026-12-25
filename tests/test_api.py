"""FastAPI endpoint integration tests via TestClient."""

from __future__ import annotations

from fastapi.testclient import TestClient

from holdright.api import app

client = TestClient(app)


def test_health_endpoint_discloses_synthetic_scope() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["synthetic_only"] is True
    assert body["claims_rbi_compliance"] is False
    assert "holdright_cost_init" in body["available_policies"]


def test_list_cases_returns_all_seven_families() -> None:
    r = client.get("/cases")
    assert r.status_code == 200
    cases = r.json()["cases"]
    assert len(cases) == 7
    assert any(c["family"] == "hold_gaming_2027" for c in cases)


def test_trail_and_holds_endpoints_match_exact_math() -> None:
    rt = client.get("/cases/hold_gaming_2027/trail?lag_minutes=10")
    assert rt.status_code == 200
    trail = rt.json()["trail"]
    m01 = next(n for n in trail["nodes"] if n["account_id"] == "ACCT-M01")
    assert m01["floor_inr"] == 0.0
    assert m01["prop_inr"] == 25000.0
    assert m01["lifo_inr"] == 50000.0
    assert m01["band_inr"] == 50000.0
    assert all(rep["is_exact"] for rep in trail["conservation"].values())

    rh = client.get("/cases/innocent_merchant/holds?policy_name=holdright_cost_init")
    assert rh.status_code == 200
    body = rh.json()
    assert body["audit_integrity"]["is_valid"] is True
    assert len(body["hold_history"]) >= 1
    assert "retain_until" in body["workflow"]


def test_simulate_compare_returns_all_seven_policies() -> None:
    r = client.post("/simulate/compare", json={"family": "classic_layering", "lag_minutes": 30})
    assert r.status_code == 200
    pols = r.json()["policies"]
    assert len(pols) == 7
    names = {p["policy_name"] for p in pols}
    assert {"full_freeze", "onetime_prop", "onetime_ceiling", "holdright_cost_init"} <= names


def test_benchmarks_and_404_handling() -> None:
    rb = client.get("/benchmarks")
    assert rb.status_code == 200
    assert "phase2_ml_val" in rb.json()
    assert "phase4_policy_benchmark" in rb.json()

    r404 = client.get("/cases/does_not_exist")
    assert r404.status_code == 404
    r400 = client.get("/cases/classic_layering?policy_name=unknown_pol")
    assert r400.status_code == 400


def test_tamper_demo_workflow_sim_and_artifacts_endpoints() -> None:
    rt = client.post("/audit/tamper-demo", json={"family": "hold_gaming_2027", "tamper_index": 0})
    assert rt.status_code == 200
    tb = rt.json()
    assert tb["before_tamper"]["is_valid"] is True
    assert tb["after_tamper"]["is_valid"] is False
    assert tb["after_tamper"]["first_broken_index"] == 0

    rw = client.post(
        "/workflow/simulate",
        json={"scenario": "no_reply_day31_lift", "lea_timer_anchor": "police_reference", "try_self_approve": True},
    )
    assert rw.status_code == 200
    wb = rw.json()
    assert wb["self_approve_blocked"] is not None
    assert wb["final_status"] == "RELEASED"
    assert wb["final_hold_inr"] == 0.0

    ra = client.get("/artifacts")
    assert ra.status_code == 200
    assert len(ra.json()["artifacts"]) >= 14

    rd = client.get("/artifacts/uml_05_state")
    assert rd.status_code == 200
    assert "stateDiagram-v2" in rd.json()["mermaid"]
