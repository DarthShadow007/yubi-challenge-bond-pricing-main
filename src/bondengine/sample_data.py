"""Deterministic SYNTHETIC data for the demo and tests (clearly not real market data)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import numpy as np

from bondengine.bond import Bond
from bondengine.calendars import BusinessDayConvention
from bondengine.daycount import DayCount

from bondengine.elasticity import DemandObservation
from bondengine.market import ZeroCurve


def sample_curve() -> ZeroCurve:
    return ZeroCurve.from_pairs(
        [("0.25", "0.0410"), ("1", "0.0400"), ("2", "0.0395"), ("5", "0.0420"), ("10", "0.0450")]
    )


def synthetic_demand(
    true_elasticity: float = -60.0,
    fair_price: float = 100.0,
    n: int = 60,
    noise: float = 0.15,
    seed: int = 7,
) -> list[DemandObservation]:
    """Orders placed at prices within +-2% of fair value, log-normal noise, fixed seed."""
    rng = np.random.default_rng(seed)
    prices = fair_price * rng.uniform(0.98, 1.02, size=n)
    qty = 1000.0 * (prices / fair_price) ** true_elasticity * np.exp(rng.normal(0, noise, size=n))
    return [DemandObservation(float(p), float(q)) for p, q in zip(prices, qty)]


def random_bonds(n: int, seed: int = 2026):
    """Seeded SYNTHETIC portfolio: (bonds, settlements, yields as Decimal).

    Mixed frequencies, 1-30y maturities, all day counts / business-day rules,
    coupons 0.5-12%, yields 0.5-12%. Every bond has a valid settlement date.
    """
    rng = np.random.default_rng(seed)
    freqs = rng.choice([1, 2, 4, 12], size=n, p=[0.2, 0.6, 0.15, 0.05])
    years = rng.integers(1, 31, size=n)
    cpn_bp = rng.integers(50, 1201, size=n)
    dcs, bdcs = list(DayCount), list(BusinessDayConvention)
    dc_i, bdc_i = rng.integers(0, len(dcs), size=n), rng.integers(0, len(bdcs), size=n)
    frac = rng.uniform(0.0, 1.0, size=n)
    y_bp = rng.integers(50, 1201, size=n)
    base = date(2020, 1, 15)
    bonds, settlements, yields = [], [], []
    for i in range(n):
        maturity = date(base.year + int(years[i]), 6, 15)
        bonds.append(
            Bond(
                face=Decimal(100),
                coupon_rate=Decimal(int(cpn_bp[i])) / 10000,
                frequency=int(freqs[i]),
                issue_date=base,
                maturity_date=maturity,
                day_count=dcs[dc_i[i]],
                bdc=bdcs[bdc_i[i]],
            )
        )
        span = (maturity - base).days - 1
        settlements.append(base + timedelta(days=int(span * frac[i])))
        yields.append(Decimal(int(y_bp[i])) / 10000)
    return bonds, settlements, yields