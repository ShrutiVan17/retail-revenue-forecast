"""Small REST API over the pipeline outputs.

    uvicorn revforecast.api:app --reload
    curl localhost:8000/forecast
    curl -X POST localhost:8000/ask -H "Content-Type: application/json" -d '{"question": "Why did revenue drop in January 2011?"}'
"""

from __future__ import annotations

import json
from functools import lru_cache

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from . import assistant, config

app = FastAPI(title="Retail revenue forecast API", version="0.1.0")


@lru_cache
def _dashboard() -> dict:
    path = config.OUTPUT_DIR / "dashboard.json"
    if not path.exists():
        raise HTTPException(503, "No outputs yet. Run `python -m revforecast.pipeline` first.")
    return json.loads(path.read_text())


@lru_cache
def _retriever() -> assistant.Retriever:
    return assistant.Retriever(_dashboard()["notes"])


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)


class Answer(BaseModel):
    answer: str
    sources: list[str]
    mode: str


@app.get("/health")
def health() -> dict:
    ready = (config.OUTPUT_DIR / "dashboard.json").exists()
    return {"status": "ok", "outputs_ready": ready}


@app.get("/kpis")
def kpis() -> dict:
    return _dashboard()["kpis"]


@app.get("/forecast")
def forecast() -> dict:
    d = _dashboard()
    w = d["weekly"]
    return {
        "model": d["kpis"]["forecast_model"],
        "backtest_wape": d["kpis"]["forecast_wape"],
        "weeks": [{"week_ending": wk, "forecast": f, "lower": lo, "upper": hi}
                  for wk, f, lo, hi in zip(w["fc_weeks"], w["forecast"], w["lower"], w["upper"])],
    }


@app.get("/customers/at-risk")
def at_risk(limit: int = Query(10, ge=1, le=12)) -> list[dict]:
    return _dashboard()["churn"]["top_customers"][:limit]


@app.post("/ask", response_model=Answer)
def ask(q: Question) -> Answer:
    return Answer(**assistant.answer(q.question, _retriever()))
