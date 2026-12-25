"""Scoring package exports with lazy loading for heavy ML dependencies."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .rules import RiskScore, score_rules_v1_matrix, score_rules_v1_one

if TYPE_CHECKING:
    from .models import (
        LightGBMScorer,
        LogisticScorer,
        PlattCalibrator,
        compute_metrics,
        expected_calibration_error,
    )

__all__ = [
    "LightGBMScorer",
    "LogisticScorer",
    "PlattCalibrator",
    "RiskScore",
    "compute_metrics",
    "expected_calibration_error",
    "score_rules_v1_matrix",
    "score_rules_v1_one",
]


def __getattr__(name: str):
    if name in (
        "LightGBMScorer",
        "LogisticScorer",
        "PlattCalibrator",
        "compute_metrics",
        "expected_calibration_error",
    ):
        from . import models

        return getattr(models, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
