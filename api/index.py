"""Vercel Python Serverless entrypoint exposing the HoldRight FastAPI app under /api/*."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from holdright.api.app import app as core_app  # noqa: E402

# Mount core FastAPI app at `/api` so both local `/health` and Vercel `/api/health` work cleanly.
app = FastAPI(title="HoldRight Vercel API", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.mount("/api", core_app)
