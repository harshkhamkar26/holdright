"""Calibrated ML scorers (LogisticRegression & LightGBM) and imbalanced metrics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def _logit(p: np.ndarray) -> np.ndarray:
    clipped = np.clip(p.astype(np.float64), 1e-6, 1.0 - 1e-6)
    return np.log(clipped / (1.0 - clipped))


def expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    """Standard equal-width ECE in [0, 1]."""
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    if n == 0:
        return 0.0
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (y_prob >= lo) & (y_prob <= hi if i == n_bins - 1 else y_prob < hi)
        if np.any(mask):
            acc = float(np.mean(y_true[mask]))
            conf = float(np.mean(y_prob[mask]))
            ece += (float(np.sum(mask)) / n) * abs(acc - conf)
    return float(ece)


def compute_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    *,
    review_capacities: tuple[float, ...] = (0.001, 0.005, 0.01),
) -> dict[str, Any]:
    """Compute honest imbalanced-classification and fixed-capacity metrics."""
    y_true = np.asarray(y_true, dtype=np.int32)
    y_prob = np.asarray(y_prob, dtype=np.float64)
    n = len(y_true)
    pos = int(np.sum(y_true))
    prevalence = float(pos / n) if n else 0.0

    pr_auc = float(average_precision_score(y_true, y_prob)) if 0 < pos < n else 0.0
    roc_auc = float(roc_auc_score(y_true, y_prob)) if 0 < pos < n else 0.5
    brier = float(brier_score_loss(y_true, np.clip(y_prob, 0.0, 1.0))) if n else 0.0
    ece = expected_calibration_error(y_true, np.clip(y_prob, 0.0, 1.0))

    order = np.argsort(-y_prob, kind="mergesort")
    y_sorted = y_true[order]

    capacity_metrics: dict[str, dict[str, float]] = {}
    for cap in review_capacities:
        k = max(1, int(round(n * cap))) if n else 0
        tp_k = int(np.sum(y_sorted[:k])) if k else 0
        capacity_metrics[f"{cap * 100:.2f}%"] = {
            "alerts": float(k),
            "tp": float(tp_k),
            "precision_at_k": float(tp_k / k) if k else 0.0,
            "recall_at_k": float(tp_k / pos) if pos else 0.0,
        }

    return {
        "n_samples": n,
        "n_positives": pos,
        "prevalence": prevalence,
        "pr_auc": pr_auc,
        "roc_auc": roc_auc,
        "brier_score": brier,
        "ece_10bin": ece,
        "at_review_capacity": capacity_metrics,
    }


@dataclass
class PlattCalibrator:
    """Validation-only sigmoid calibration fitted in logit space."""

    lr: LogisticRegression

    @classmethod
    def fit(cls, raw_probs: np.ndarray, y_true: np.ndarray) -> PlattCalibrator:
        lr = LogisticRegression(C=1.0, solver="lbfgs")
        lr.fit(_logit(raw_probs).reshape(-1, 1), y_true)
        return cls(lr=lr)

    def transform(self, raw_probs: np.ndarray) -> np.ndarray:
        return self.lr.predict_proba(_logit(raw_probs).reshape(-1, 1))[:, 1]


class LogisticScorer:
    """Standardized Logistic Regression with optional validation-only Platt calibration."""

    def __init__(self, *, feature_indices: list[int], c: float = 1.0, random_state: int = 42):
        self.feature_indices = feature_indices
        self.model = make_pipeline(
            StandardScaler(),
            LogisticRegression(
                C=c,
                class_weight="balanced",
                max_iter=300,
                random_state=random_state,
            ),
        )
        self.calibrator: PlattCalibrator | None = None

    def fit(self, X: np.ndarray, y: np.ndarray) -> LogisticScorer:
        self.model.fit(X[:, self.feature_indices], y)
        return self

    def predict_raw(self, X: np.ndarray) -> np.ndarray:
        return self.model.predict_proba(X[:, self.feature_indices])[:, 1]

    def calibrate(self, X_cal: np.ndarray, y_cal: np.ndarray) -> LogisticScorer:
        self.calibrator = PlattCalibrator.fit(self.predict_raw(X_cal), y_cal)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        raw = self.predict_raw(X)
        return self.calibrator.transform(raw) if self.calibrator is not None else raw


class LightGBMScorer:
    """Regularized LightGBM scorer with early stopping and optional Platt calibration."""

    def __init__(self, *, feature_indices: list[int], random_state: int = 42):
        import lightgbm as lgb

        self.feature_indices = feature_indices
        self.model = lgb.LGBMClassifier(
            n_estimators=400,
            learning_rate=0.05,
            num_leaves=31,
            min_child_samples=50,
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.8,
            reg_alpha=1.0,
            reg_lambda=5.0,
            random_state=random_state,
            n_jobs=-1,
            verbose=-1,
        )
        self.calibrator: PlattCalibrator | None = None

    def fit(
        self,
        X: np.ndarray,
        y: np.ndarray,
        *,
        X_early_stop: np.ndarray | None = None,
        y_early_stop: np.ndarray | None = None,
        scale_pos_weight: float = 1.0,
    ) -> LightGBMScorer:
        # Natural class prior (scale_pos_weight=1.0) with binary_logloss early stopping
        # avoids premature tree-2 stopping and unstable tail logits on 0.1% prevalence.
        self.model.set_params(scale_pos_weight=scale_pos_weight)

        X_tr = X[:, self.feature_indices]
        if X_early_stop is not None and y_early_stop is not None:
            import lightgbm as lgb

            self.model.fit(
                X_tr,
                y,
                eval_X=X_early_stop[:, self.feature_indices],
                eval_y=y_early_stop,
                eval_metric="binary_logloss",
                callbacks=[lgb.early_stopping(stopping_rounds=40, verbose=False)],
            )
        else:
            self.model.fit(X_tr, y)
        return self

    def predict_raw(self, X: np.ndarray) -> np.ndarray:
        return self.model.predict_proba(X[:, self.feature_indices])[:, 1]

    def calibrate(self, X_cal: np.ndarray, y_cal: np.ndarray) -> LightGBMScorer:
        self.calibrator = PlattCalibrator.fit(self.predict_raw(X_cal), y_cal)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        raw = self.predict_raw(X)
        return self.calibrator.transform(raw) if self.calibrator is not None else raw

    def feature_importances(self, all_feature_names: tuple[str, ...]) -> dict[str, float]:
        imps = self.model.booster_.feature_importance(importance_type="gain")
        total = float(np.sum(imps)) or 1.0
        return {
            all_feature_names[idx]: float(val / total)
            for idx, val in sorted(
                zip(self.feature_indices, imps, strict=True), key=lambda kv: -kv[1]
            )
        }
