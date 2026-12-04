"""Price elasticity of demand and what it means for quoting.

Interpretation of the brief
---------------------------
The brief lists "price elasticity of demand" among the engine's inputs. We read
it as: how does investor demand for a bond (order quantity) respond to its
price? We estimate that from observed (price, quantity) pairs and then use it to
choose a quote relative to the engine's fair price.

Model: constant-elasticity demand      Q(P) = A * P^E ,   E < 0 normally

    E = dlnQ/dlnP   (signed; E = -2 means a 1% price rise cuts demand ~2%)

* Estimation: OLS of ln Q on ln P. The slope is E. Uncertainty comes from a
  seeded bootstrap (resampling observations), so it needs no distributional
  assumption and is exactly reproducible.
* Quoting (Lerner rule): a dealer with fair value c who sells at P earns
  (P - c) * A * P^E. For E < -1 this is maximised at   P* = c * E / (1 + E)
  (written with |E|:  P* = c * |E| / (|E| - 1)). If |E| <= 1 profit keeps rising
  with price, so no finite optimum exists and we refuse to invent one.
* Link to bond risk: dlnQ/dy = E * dlnP/dy = E * (-ModDur * y), the elasticity of
  demand with respect to yield (positive for normal demand: higher yield, more
  demand).

Note: this estimation layer uses float64 (it is statistics, not money). Only the
final quote is converted to Decimal at the boundary with the pricing engine.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Callable, Sequence

import numpy as np

from bondengine.bond import Bond
from bondengine.pricing import risk_measures, yield_from_price

_EPS = 1e-9


@dataclass(frozen=True)
class DemandObservation:
    price: float
    quantity: float


@dataclass(frozen=True)
class ElasticityFit:
    elasticity: float   # E (signed)
    scale: float        # A
    std_error: float    # classical OLS standard error of E
    r_squared: float
    ci_low: float       # bootstrap percentile interval for E
    ci_high: float
    confidence: float
    n: int


def _validate(observations: Sequence[DemandObservation]) -> tuple[np.ndarray, np.ndarray]:
    if len(observations) < 3:
        raise ValueError("need at least 3 observations")
    p = np.array([float(o.price) for o in observations])
    q = np.array([float(o.quantity) for o in observations])
    if not (np.all(np.isfinite(p)) and np.all(np.isfinite(q))):
        raise ValueError("observations must be finite")
    if np.any(p <= 0) or np.any(q <= 0):
        raise ValueError("prices and quantities must be positive")
    if np.ptp(p) == 0:
        raise ValueError("need at least two distinct prices")
    return np.log(p), np.log(q)


def fit_constant_elasticity(
    observations: Sequence[DemandObservation],
    *,
    bootstrap: int = 2000,
    seed: int = 12345,
    confidence: float = 0.95,
) -> ElasticityFit:
    if not 0 < confidence < 1:
        raise ValueError("confidence must be in (0, 1)")
    if bootstrap < 100:
        raise ValueError("bootstrap must be at least 100 resamples")
    x, y = _validate(observations)
    n = len(x)

    xm, ym = x.mean(), y.mean()
    sxx = float(((x - xm) ** 2).sum())
    slope = float(((x - xm) * (y - ym)).sum() / sxx)
    intercept = float(ym - slope * xm)
    resid = y - (intercept + slope * x)
    sse = float((resid**2).sum())
    sst = float(((y - ym) ** 2).sum())
    r2 = 1.0 if sst == 0 else 1.0 - sse / sst
    se = math.sqrt(sse / (n - 2) / sxx)

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(bootstrap, n))
    xs, ys = x[idx], y[idx]
    xc = xs - xs.mean(axis=1, keepdims=True)
    yc = ys - ys.mean(axis=1, keepdims=True)
    bxx = (xc**2).sum(axis=1)
    ok = bxx > 0
    if ok.sum() < bootstrap // 2:
        raise ValueError("too few distinct prices for a reliable bootstrap")
    slopes = (xc * yc).sum(axis=1)[ok] / bxx[ok]
    tail = 100 * (1 - confidence) / 2
    lo, hi = np.percentile(slopes, [tail, 100 - tail])

    return ElasticityFit(slope, math.exp(intercept), se, r2, float(lo), float(hi), confidence, n)


def demand(fit: ElasticityFit, price: float) -> float:
    """Fitted quantity demanded at ``price``."""
    if price <= 0:
        raise ValueError("price must be positive")
    return fit.scale * price**fit.elasticity


def arc_elasticity(p1: float, q1: float, p2: float, q2: float) -> float:
    """Midpoint (arc) elasticity between two observed points; symmetric in the points."""
    if min(p1, q1, p2, q2) <= 0:
        raise ValueError("prices and quantities must be positive")
    if p1 == p2:
        raise ValueError("prices must differ")
    return ((q2 - q1) / ((q1 + q2) / 2)) / ((p2 - p1) / ((p1 + p2) / 2))


def point_elasticity(demand_fn: Callable[[float], float], price: float, rel_step: float = 1e-6) -> float:
    """Numerical dlnQ/dlnP at ``price`` using a central difference in log-price."""
    if price <= 0:
        raise ValueError("price must be positive")
    up, dn = price * (1 + rel_step), price * (1 - rel_step)
    return (math.log(demand_fn(up)) - math.log(demand_fn(dn))) / (math.log(up) - math.log(dn))


def classify(elasticity: float) -> str:
    e = elasticity
    if e >= 0:
        return "anomalous (demand rises with price)"
    if abs(abs(e) - 1) < _EPS:
        return "unit elastic"
    return "elastic" if abs(e) > 1 else "inelastic"


def optimal_price(fair_value: float, elasticity: float) -> float:
    """Profit-maximising price over fair value c: P* = c * E / (1 + E), needs E < -1."""
    if fair_value <= 0:
        raise ValueError("fair_value must be positive")
    if elasticity >= -1:
        raise ValueError(
            f"no finite optimum: demand must be elastic (E < -1), got E = {elasticity:.4f}"
        )
    return fair_value * elasticity / (1 + elasticity)


def yield_elasticity(elasticity: float, modified_duration: float, yld: float) -> float:
    """dlnQ/dlny = E * (-ModDur * y)."""
    return elasticity * (-modified_duration * yld)


@dataclass(frozen=True)
class OptimalQuote:
    price: Decimal        # clean price per 100 face
    markup: Decimal       # price - fair clean price
    buyer_yield: Decimal  # yield the buyer earns at that price
    elasticity: float


def optimal_quote(bond: Bond, settlement: date, fair_clean: Decimal, fit: ElasticityFit) -> OptimalQuote:
    """Quote that maximises expected profit over the engine's fair clean price."""
    p_star = Decimal(repr(optimal_price(float(fair_clean), fit.elasticity)))
    return OptimalQuote(
        price=p_star,
        markup=p_star - fair_clean,
        buyer_yield=yield_from_price(bond, settlement, p_star),
        elasticity=fit.elasticity,
    )