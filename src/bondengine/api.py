"""HTTP service + dashboard (FastAPI).

Run locally:   python -m uvicorn bondengine.api:app --port 8000   (PYTHONPATH=src)
Dashboard:     http://127.0.0.1:8000/        API docs: http://127.0.0.1:8000/docs

Design rules
------------
* Money crosses the wire as exact decimal STRINGS (never binary floats) for the
  single-bond endpoints, which run on the exact Decimal reference engine.
* The batch endpoint is the throughput path: float64 arrays from the vectorised engine.
* Every engine ValueError becomes HTTP 422 with the engine's own message, so bad
  input is explained, never a 500. Request sizes are capped.
* The dashboard is ONE self-contained HTML file: no CDN, no external requests.
"""

from __future__ import annotations

import time
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from bondengine import __version__
from bondengine.batch import clean_prices, compile_bonds, dirty_prices, risk_measures_batch
from bondengine.bond import Bond
from bondengine.calendars import BusinessDayConvention, Calendar
from bondengine.daycount import DayCount
from bondengine.elasticity import classify, fit_constant_elasticity, optimal_quote, DemandObservation
from bondengine.market import curve_prices
from bondengine.pricing import (
    accrued_interest,
    clean_price,
    dirty_price,
    risk_measures,
    yield_from_price,
)
from bondengine.sample_data import sample_curve, synthetic_demand
from bondengine.schedule import generate_cashflows

MAX_BATCH = 20_000
MAX_SCENARIOS = 500
MAX_OBSERVATIONS = 10_000
_INDEX = Path(__file__).parent / "static" / "index.html"


def _s(d: Decimal, places: int = 10) -> str:
    """Exact decimal string, fixed places (what we send for money)."""
    return f"{d:.{places}f}"


class BondIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    face: Decimal = Field(default=Decimal(100), gt=0, allow_inf_nan=False)
    coupon_rate: Decimal = Field(ge=0, allow_inf_nan=False, description="annual, 0.05 = 5%")
    frequency: Literal[0, 1, 2, 4, 12] = Field(description="coupons per year; 0 = zero-coupon")
    issue_date: date
    maturity_date: date
    day_count: DayCount = DayCount.THIRTY_360_US
    bdc: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    end_of_month: bool = False
    holidays: list[date] = Field(default_factory=list, max_length=2000)

    def to_bond(self) -> Bond:
        return Bond(
            face=self.face,
            coupon_rate=self.coupon_rate,
            frequency=self.frequency,
            issue_date=self.issue_date,
            maturity_date=self.maturity_date,
            day_count=self.day_count,
            bdc=self.bdc,
            calendar=Calendar(holidays=frozenset(self.holidays)),
            end_of_month=self.end_of_month,
        )


class PriceIn(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    bond: BondIn
    settlement: date
    ytm: Decimal | None = Field(default=None, alias="yield", allow_inf_nan=False)
    price: Decimal | None = Field(default=None, description="CLEAN price per 100 face", allow_inf_nan=False)

    @model_validator(mode="after")
    def _exactly_one(self) -> "PriceIn":
        if (self.ytm is None) == (self.price is None):
            raise ValueError("provide exactly one of 'yield' or 'price'")
        return self


class ScenarioIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bond: BondIn
    settlement: date
    yields: list[float] = Field(min_length=1, max_length=MAX_SCENARIOS)


class BatchItem(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    bond: BondIn
    settlement: date
    ytm: float = Field(alias="yield", allow_inf_nan=False)


class BatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[BatchItem] = Field(min_length=1, max_length=MAX_BATCH)


class ObservationIn(BaseModel):
    price: float = Field(gt=0, allow_inf_nan=False)
    quantity: float = Field(gt=0, allow_inf_nan=False)


class ElasticityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observations: list[ObservationIn] = Field(min_length=3, max_length=MAX_OBSERVATIONS)
    bond: BondIn | None = None
    settlement: date | None = None
    fair_clean_price: Decimal | None = Field(default=None, gt=0, allow_inf_nan=False)


def _fit_payload(fit, quote_args=None) -> dict:
    out = {
        "elasticity": fit.elasticity,
        "classification": classify(fit.elasticity),
        "std_error": fit.std_error,
        "r_squared": fit.r_squared,
        "ci_low": fit.ci_low,
        "ci_high": fit.ci_high,
        "confidence": fit.confidence,
        "n": fit.n,
        "quote": None,
        "quote_note": None,
    }
    if quote_args:
        bond, settlement, fair = quote_args
        try:
            q = optimal_quote(bond, settlement, fair, fit)
            out["quote"] = {
                "fair_clean_price": _s(fair),
                "price": _s(q.price),
                "markup": _s(q.markup),
                "buyer_yield": _s(q.buyer_yield),
            }
        except ValueError as exc:
            out["quote_note"] = str(exc)
    return out


def create_app() -> FastAPI:
    app = FastAPI(
        title="bondengine",
        version=__version__,
        description="Deterministic bond pricing engine (Yubi Engineering Campus Challenge, Problem 1).",
    )

    @app.exception_handler(ValueError)
    async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def dashboard() -> str:
        return _INDEX.read_text(encoding="utf-8")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    @app.post("/cashflows")
    def cashflows(bond: BondIn) -> dict:
        flows = generate_cashflows(bond.to_bond())
        return {
            "cashflows": [
                {
                    "accrual_start": cf.accrual_start,
                    "accrual_end": cf.accrual_end,
                    "payment_date": cf.payment_date,
                    "coupon": _s(cf.coupon, 6),
                    "principal": _s(cf.principal, 6),
                    "is_stub": cf.is_stub,
                }
                for cf in flows
            ]
        }

    @app.post("/price")
    def price(req: PriceIn) -> dict:
        bond = req.bond.to_bond()
        if req.ytm is not None:
            y = req.ytm
        else:
            y = yield_from_price(bond, req.settlement, req.price, clean=True)
        risk = risk_measures(bond, req.settlement, y)
        dirty = dirty_price(bond, req.settlement, y)
        accrued = accrued_interest(bond, req.settlement)
        return {
            "yield": _s(y, 12),
            "dirty_price": _s(dirty),
            "accrued_interest": _s(accrued),
            "clean_price": _s(clean_price(bond, req.settlement, y)),
            "macaulay_duration": _s(risk.macaulay_duration),
            "modified_duration": _s(risk.modified_duration),
            "convexity": _s(risk.convexity),
            "dv01": _s(risk.dv01),
            "engine": "decimal-reference",
        }

    @app.post("/scenario")
    def scenario(req: ScenarioIn) -> dict:
        """Price one bond at many yields (price-yield curve) with the vectorised engine."""
        batch = compile_bonds([req.bond.to_bond()], [req.settlement])
        grid = np.array(req.yields, dtype=float)[None, :]
        return {
            "yields": req.yields,
            "dirty": dirty_prices(batch, grid)[0].tolist(),
            "clean": clean_prices(batch, grid)[0].tolist(),
        }

    @app.post("/batch/price")
    def batch_price(req: BatchIn) -> dict:
        bonds = [i.bond.to_bond() for i in req.items]
        settlements = [i.settlement for i in req.items]
        yields = np.array([i.ytm for i in req.items], dtype=float)
        t0 = time.perf_counter()
        batch = compile_bonds(bonds, settlements)
        t1 = time.perf_counter()
        dirty = dirty_prices(batch, yields)
        risk = risk_measures_batch(batch, yields)
        t2 = time.perf_counter()
        return {
            "count": len(bonds),
            "dirty": dirty.tolist(),
            "clean": (dirty - batch.accrued).tolist(),
            "accrued": batch.accrued.tolist(),
            "modified_duration": risk.modified_duration.tolist(),
            "dv01": risk.dv01.tolist(),
            "timing_ms": {"compile": (t1 - t0) * 1000, "price": (t2 - t1) * 1000},
            "engine": "numpy-float64-batch",
        }

    @app.post("/elasticity/fit")
    def elasticity_fit(req: ElasticityIn) -> dict:
        fit = fit_constant_elasticity([DemandObservation(o.price, o.quantity) for o in req.observations])
        quote_args = None
        given = (req.bond is not None, req.settlement is not None, req.fair_clean_price is not None)
        if any(given):
            if not all(given):
                raise ValueError("bond, settlement and fair_clean_price must be given together")
            quote_args = (req.bond.to_bond(), req.settlement, req.fair_clean_price)
        return _fit_payload(fit, quote_args)

    @app.get("/demo/elasticity")
    def demo_elasticity() -> dict:
        """End-to-end demo on SYNTHETIC data: zero curve -> fair price -> elasticity -> quote."""
        bond = Bond(Decimal(100), Decimal("0.05"), 2, date(2025, 9, 1), date(2030, 6, 15))
        settle = date(2026, 2, 20)
        _, fair = curve_prices(bond, settle, sample_curve())
        fit = fit_constant_elasticity(synthetic_demand())
        out = _fit_payload(fit, (bond, settle, fair))
        out["synthetic"] = True
        return out

    return app


app = create_app()