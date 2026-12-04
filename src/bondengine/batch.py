"""High-throughput vectorised pricing (NumPy float64).

Two stages, because they have very different cost profiles:

1. COMPILE (per bond + settlement, once): turn each bond into rows of a padded
   matrix: time t[i, k] in coupon periods and cash flow cf[i, k] per 100 face.
   This reuses the *same* Decimal schedule/timing code as the reference engine
   (single source of truth), so parity tests isolate pure numerical evaluation.
2. PRICE (many times, very fast): for yields y,
       P_i(y) = sum_k cf[i,k] * (1 + y_i/m_i) ** (-t[i,k])
   is one broadcasted NumPy expression. Padding has cf = 0, so it adds nothing.
   Because compiled schedules do not depend on yield, they can be reused across
   yield scenarios, solver iterations and repeated pricing runs.

Invariants (tested): matches the Decimal reference to ~1e-12 relative; a bond's
result does not depend on which other bonds share its batch; compiled arrays are
read-only; no hidden randomness.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import localcontext
from typing import Sequence

import numpy as np

from bondengine.bond import Bond
from bondengine.pricing import PRICING_CONTEXT, prepare_legs

_BISECT_AFTER = 40


@dataclass(frozen=True)
class CompiledBatch:
    t: np.ndarray        # (N, K) time in coupon periods (0 in padding)
    cf: np.ndarray       # (N, K) cash flow per 100 face (0 in padding)
    accrued: np.ndarray  # (N,)
    m: np.ndarray        # (N,) compounding periods per year

    @property
    def n(self) -> int:
        return self.t.shape[0]


def compile_bonds(bonds: Sequence[Bond], settlements: Sequence[date]) -> CompiledBatch:
    if len(bonds) == 0:
        raise ValueError("empty batch")
    if len(bonds) != len(settlements):
        raise ValueError("bonds and settlements must have the same length")
    with localcontext(PRICING_CONTEXT):
        prepared = [prepare_legs(b, s) for b, s in zip(bonds, settlements)]
    n, k = len(prepared), max(len(legs) for legs, _, _ in prepared)
    t, cf = np.zeros((n, k)), np.zeros((n, k))
    accrued, m = np.empty(n), np.empty(n)
    for i, (legs, acc, comp) in enumerate(prepared):
        for j, leg in enumerate(legs):
            t[i, j], cf[i, j] = float(leg.t), float(leg.cf)
        accrued[i], m[i] = float(acc), comp
    for a in (t, cf, accrued, m):
        a.setflags(write=False)
    return CompiledBatch(t, cf, accrued, m)


def _check_yields(batch: CompiledBatch, yields: np.ndarray) -> np.ndarray:
    y = np.asarray(yields, dtype=float)
    if y.ndim not in (1, 2) or y.shape[0] != batch.n:
        raise ValueError(f"yields must have shape ({batch.n},) or ({batch.n}, scenarios)")
    if not np.all(np.isfinite(y)):
        raise ValueError("yields must be finite")
    return y


def _base(batch: CompiledBatch, y: np.ndarray) -> np.ndarray:
    base = 1.0 + (y / batch.m if y.ndim == 1 else y / batch.m[:, None])
    if not np.all(base > 0):
        raise ValueError("a yield is at or below -m (discount base must be positive)")
    return base


def dirty_prices(batch: CompiledBatch, yields) -> np.ndarray:
    """Dirty prices per 100 face. yields: (N,) -> (N,), or (N, S) scenarios -> (N, S)."""
    y = _check_yields(batch, yields)
    base = _base(batch, y)
    if y.ndim == 1:
        return (batch.cf * np.power(base[:, None], -batch.t)).sum(axis=1)
    return (batch.cf[:, None, :] * np.power(base[:, :, None], -batch.t[:, None, :])).sum(axis=2)


def clean_prices(batch: CompiledBatch, yields) -> np.ndarray:
    d = dirty_prices(batch, yields)
    return d - (batch.accrued if d.ndim == 1 else batch.accrued[:, None])


@dataclass(frozen=True)
class BatchRisk:
    macaulay_duration: np.ndarray
    modified_duration: np.ndarray
    convexity: np.ndarray
    dv01: np.ndarray


def risk_measures_batch(batch: CompiledBatch, yields) -> BatchRisk:
    y = _check_yields(batch, yields)
    if y.ndim != 1:
        raise ValueError("risk measures take one yield per bond")
    base = _base(batch, y)
    pv = batch.cf * np.power(base[:, None], -batch.t)
    price = pv.sum(axis=1)
    mac = (pv * batch.t).sum(axis=1) / price / batch.m
    mod = mac / base
    conv = (pv * batch.t * (batch.t + 1)).sum(axis=1) / (price * base * base * batch.m * batch.m)
    return BatchRisk(mac, mod, conv, mod * price * 1e-4)


def yields_from_prices(
    batch: CompiledBatch,
    prices,
    *,
    clean: bool = True,
    tol: float = 1e-13,
    max_iter: int = 200,
) -> np.ndarray:
    """Vectorised safeguarded Newton: same bracket + bisection logic as the reference solver."""
    p = np.asarray(prices, dtype=float)
    if p.shape != (batch.n,):
        raise ValueError(f"prices must have shape ({batch.n},)")
    target = p + (batch.accrued if clean else 0.0)
    if not np.all(np.isfinite(target)) or np.any(target <= 0):
        raise ValueError("prices must be positive and finite")

    def pv(y: np.ndarray) -> np.ndarray:
        return (batch.cf * np.power((1.0 + y / batch.m)[:, None], -batch.t)).sum(axis=1)

    with np.errstate(all="ignore"):
        lo = -batch.m * 0.999999
        hi = np.full(batch.n, 50.0)
        if np.any(pv(lo) < target):
            raise ValueError("a price is above the maximum solvable price")
        if np.any(pv(hi) > target):
            raise ValueError("a price is below the minimum solvable price")

        y = np.full(batch.n, 0.05)
        done = np.zeros(batch.n, dtype=bool)
        for i in range(max_iter):
            base = 1.0 + y / batch.m
            powed = np.power(base[:, None], -batch.t)
            val = (batch.cf * powed).sum(axis=1) - target
            lo = np.where(val > 0, y, lo)
            hi = np.where(val <= 0, y, hi)
            deriv = -(batch.cf * batch.t / batch.m[:, None] * powed / base[:, None]).sum(axis=1)
            y_new = y - val / deriv
            outside = ~((y_new > lo) & (y_new < hi))  # also catches NaN
            if i >= _BISECT_AFTER:
                outside[:] = True
            y_new = np.where(outside, (lo + hi) / 2, y_new)
            step_small = np.abs(y_new - y) < tol
            y = np.where(done, y, y_new)
            done |= step_small
            if done.all():
                return y
    raise RuntimeError("batch yield solver failed to converge")