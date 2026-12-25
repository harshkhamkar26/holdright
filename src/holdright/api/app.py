"""FastAPI REST service for HoldRight case inspection and baseline comparison."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from holdright import __version__

from .service import (
    POLICY_REGISTRY,
    compare_policies,
    get_case_bundle,
    list_cases,
    load_benchmark_reports,
)

app = FastAPI(
    title="HoldRight API",
    version=__version__,
    description=(
        "Research prototype for evidence-updating debit holds on synthetic data. "
        "NOT connected to live banks/NPCI/I4C and does NOT claim RBI compliance."
    ),
)


class CompareRequest(BaseModel):
    family: str = Field(..., examples=["hold_gaming_2027"])
    lag_minutes: int = Field(default=30, ge=0, le=10080)
    include_customer_reply: bool = True


@app.get("/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "holdright",
        "version": __version__,
        "synthetic_only": True,
        "claims_rbi_compliance": False,
        "available_policies": list(POLICY_REGISTRY),
    }


@app.get("/cases")
def api_list_cases(lag_minutes: int = Query(default=30, ge=0, le=10080)) -> dict[str, object]:
    return {"cases": list_cases(lag_minutes=lag_minutes)}


@app.get("/cases/{family}")
def api_get_case(
    family: str,
    lag_minutes: int = Query(default=30, ge=0, le=10080),
    policy_name: str = Query(default="holdright_cost_init"),
    include_customer_reply: bool = Query(default=True),
) -> dict[str, object]:
    try:
        return get_case_bundle(
            family,
            lag_minutes=lag_minutes,
            policy_name=policy_name,
            include_customer_reply=include_customer_reply,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/cases/{family}/trail")
def api_get_trail(
    family: str,
    lag_minutes: int = Query(default=30, ge=0, le=10080),
) -> dict[str, object]:
    try:
        bundle = get_case_bundle(family, lag_minutes=lag_minutes)
        return {"case": bundle["case"], "trail": bundle["trail"]}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/cases/{family}/holds")
def api_get_holds(
    family: str,
    lag_minutes: int = Query(default=30, ge=0, le=10080),
    policy_name: str = Query(default="holdright_cost_init"),
    include_customer_reply: bool = Query(default=True),
) -> dict[str, object]:
    try:
        bundle = get_case_bundle(
            family,
            lag_minutes=lag_minutes,
            policy_name=policy_name,
            include_customer_reply=include_customer_reply,
        )
        return {
            "case": bundle["case"],
            "audit_integrity": bundle["audit_integrity"],
            "hold_history": bundle["hold_history"],
            "workflow": bundle["workflow"],
        }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/simulate/compare")
def api_compare(req: CompareRequest) -> dict[str, object]:
    try:
        return compare_policies(
            req.family,
            lag_minutes=req.lag_minutes,
            include_customer_reply=req.include_customer_reply,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/benchmarks")
def api_benchmarks() -> dict[str, object]:
    return load_benchmark_reports()
