"""Parity of the engine against an INDEPENDENT oracle, on a grid of bonds.

The oracle below deliberately shares no code with ``bondengine``: it builds its own coupon
dates with plain ``datetime`` arithmetic, computes the elapsed fraction of the coupon
period from raw day counts, and discounts in its own 50-digit Decimal context. If the
engine and the oracle agree on every grid point, the agreement is not an artefact of a
shared bug.

Where each day count can be computed independently without re-implementing the library:
* every convention, settlement on a coupon date (no day count is needed at all);
* 30/360 US and 30E/360, settlement a whole number of months into a period;
* ACT/360 and ACT/365F, any settlement (the ratio of two day counts is a ratio of actual days).
ACT/ACT ISDA mid-period is covered by the Fraction-based tests in test_pricing.py.
"""

from datetime import date, timedelta
from decimal import Decimal as D
from decimal import localcontext

import pytest

from bondengine.bond import Bond
from bondengine.calendars import BusinessDayConvention as B
from bondengine.daycount import DayCount
from bondengine.pricing import accrued_interest, clean_price, dirty_price

TOL = D("1e-30")


def _sub(a: D, b: D) -> D:
    with localcontext() as ctx:
        ctx.prec = 60
        return a - b


def gap(a: D, b: D) -> D:
    """|a - b| computed in 60 digits. A plain ``a - b`` in the test would round to the default
    28 digits and fake a ~1e-26 mismatch (the test, not the engine, would be wrong)."""
    with localcontext() as ctx:
        ctx.prec = 60
        return abs(a - b)
YIELDS_BP = [-50, 0, 250, 800, 2000]


def months_later(d: date, k: int) -> date:
    y, m0 = divmod(d.month - 1 + k, 12)
    return date(d.year + y, m0 + 1, d.day)


def make(freq: int, years: int, dc: DayCount) -> Bond:
    issue = date(2025, 3, 15)
    return Bond(
        face=D(100), coupon_rate=D("0.06"), frequency=freq, issue_date=issue,
        maturity_date=months_later(issue, 12 * years), day_count=dc, bdc=B.UNADJUSTED,
    )


def oracle(bond: Bond, settle: date, y: D, elapsed: tuple[int, int]) -> tuple[D, D]:
    """(dirty, accrued) per 100 face. ``elapsed`` = (numerator, denominator) of the fraction
    of the current period already gone. It is divided INSIDE the 50-digit context: dividing
    in the caller would round it to the default 28 digits and fake a 1e-28 mismatch.
    """
    with localcontext() as ctx:
        ctx.prec = 50
        elapsed = D(elapsed[0]) / D(elapsed[1])
        m = bond.frequency
        step = 12 // m
        n = (bond.maturity_date.year - bond.issue_date.year) * m + (
            bond.maturity_date.month - bond.issue_date.month
        ) // step
        coupon = D(100) * bond.coupon_rate / m
        ends = [months_later(bond.issue_date, k * step) for k in range(1, n + 1)]
        remaining = [e for e in ends if e > settle]
        base = D(1) + y / m
        w = D(1) - elapsed
        dirty = D(0)
        for k, _ in enumerate(remaining):
            cf = coupon + (D(100) if k == len(remaining) - 1 else D(0))
            dirty += cf / base ** (w + k)
        return dirty, coupon * elapsed


GRID = [
    (f, yrs, dc, y)
    for f in (1, 2, 4, 12)
    for yrs in (1, 3, 10)
    for dc in DayCount
    for y in YIELDS_BP
]


@pytest.mark.parametrize("freq,years,dc,y_bp", GRID)
def test_coupon_date_settlement_matches_oracle(freq, years, dc, y_bp):
    bond = make(freq, years, dc)
    y = D(y_bp) / 10000
    step = 12 // freq
    n = freq * years
    for k in sorted({0, 1, n - 1} & set(range(n))):  # issue date, first and last coupon dates
        settle = months_later(bond.issue_date, k * step)
        dirty, accrued = oracle(bond, settle, y, (0, 1))
        assert gap(dirty_price(bond, settle, y), dirty) < TOL
        assert accrued_interest(bond, settle) == 0
        assert gap(clean_price(bond, settle, y), _sub(dirty, accrued)) < TOL


@pytest.mark.parametrize("freq", [1, 2, 4])
@pytest.mark.parametrize("dc", [DayCount.THIRTY_360_US, DayCount.THIRTY_E_360])
@pytest.mark.parametrize("y_bp", YIELDS_BP)
def test_thirty_360_mid_period_matches_oracle(freq, dc, y_bp):
    bond = make(freq, 5, dc)
    step = 12 // freq
    y = D(y_bp) / 10000
    for j in range(1, step):  # j whole months after a coupon date; 30/360 days = 30*j
        settle = months_later(bond.issue_date, 2 * step + j)
        dirty, accrued = oracle(bond, settle, y, (30 * j, 30 * step))
        assert gap(dirty_price(bond, settle, y), dirty) < TOL
        assert gap(accrued_interest(bond, settle), accrued) < TOL


@pytest.mark.parametrize("freq", [1, 2, 4, 12])
@pytest.mark.parametrize("dc", [DayCount.ACT_360, DayCount.ACT_365F])
@pytest.mark.parametrize("y_bp", YIELDS_BP)
def test_act_mid_period_matches_oracle(freq, dc, y_bp):
    bond = make(freq, 5, dc)
    step = 12 // freq
    y = D(y_bp) / 10000
    start = months_later(bond.issue_date, 3 * step)
    end = months_later(bond.issue_date, 4 * step)
    period_days = (end - start).days
    for offset in (1, period_days // 2, period_days - 1):
        settle = start + timedelta(days=offset)
        dirty, accrued = oracle(bond, settle, y, (offset, period_days))
        assert gap(dirty_price(bond, settle, y), dirty) < TOL
        assert gap(accrued_interest(bond, settle), accrued) < TOL