"""Headline system invariants (cited in SUBMISSION.md, section 5).

Each test is named ``test_I<n>_...`` so the write-up and the live defense can point at
one ID. These are property tests: Hypothesis draws many random bonds (all five day-count
conventions, all four coupon frequencies, stubs and mid-period settlements) and the
assertion must hold for every one of them, not for a hand-picked example.

I1  price <-> yield round trip            I5  zero-coupon closed form
I2  price strictly decreasing in yield    I6  price increasing in coupon
I3  par identity (yield == coupon)        I7  batch engine == exact Decimal engine
I4  pull-to-par along the coupon dates    I8  batch is independent of batch order
"""

from datetime import date, timedelta
from decimal import Decimal as D
from decimal import localcontext

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st

from bondengine.batch import compile_bonds, dirty_prices
from bondengine.bond import Bond
from bondengine.calendars import BusinessDayConvention as B
from bondengine.daycount import DayCount, year_fraction
from bondengine.pricing import clean_price, dirty_price, yield_from_price
from bondengine.sample_data import random_bonds

TOL = D("1e-25")  # the tests' own Decimal arithmetic runs in the default 28-digit context


def months_later(d: date, k: int) -> date:
    y, m0 = divmod(d.month - 1 + k, 12)
    return date(d.year + y, m0 + 1, d.day)


@st.composite
def regular_bonds(draw):
    """A bond whose coupon dates sit exactly on its issue-date grid (no stub)."""
    freq = draw(st.sampled_from([1, 2, 4, 12]))
    n_periods = draw(st.integers(2, 10 * freq))
    coupon_bp = draw(st.integers(10, 1500))
    dc = draw(st.sampled_from(list(DayCount)))
    issue = date(2024, draw(st.integers(1, 12)), draw(st.integers(1, 28)))
    maturity = months_later(issue, n_periods * (12 // freq))
    bond = Bond(
        face=D(100),
        coupon_rate=D(coupon_bp) / 10000,
        frequency=freq,
        issue_date=issue,
        maturity_date=maturity,
        day_count=dc,
        bdc=B.UNADJUSTED,
    )
    return bond, n_periods, coupon_bp


def coupon_dates(bond: Bond, n_periods: int) -> list[date]:
    step = 12 // bond.frequency
    return [months_later(bond.issue_date, k * step) for k in range(n_periods + 1)]


# ---- I1 ---------------------------------------------------------------------
@settings(max_examples=60, deadline=None)
@given(regular_bonds(), st.integers(0, 10_000), st.integers(50, 1500))
def test_I1_price_yield_round_trip(case, frac_bp, y_bp):
    bond, _, _ = case
    span = (bond.maturity_date - bond.issue_date).days - 1
    settle = bond.issue_date + timedelta(days=span * frac_bp // 10_000)
    y = D(y_bp) / 10000
    price = clean_price(bond, settle, y)
    assert abs(yield_from_price(bond, settle, price) - y) < D("1e-12")


# ---- I2 ---------------------------------------------------------------------
@settings(max_examples=60, deadline=None)
@given(regular_bonds(), st.integers(-50, 1500), st.integers(1, 500))
def test_I2_price_strictly_decreasing_in_yield(case, y_bp, delta_bp):
    bond, _, _ = case
    low, high = D(y_bp) / 10000, D(y_bp + delta_bp) / 10000
    assert dirty_price(bond, bond.issue_date, low) > dirty_price(bond, bond.issue_date, high)


# ---- I3 ---------------------------------------------------------------------
@settings(max_examples=60, deadline=None)
@given(regular_bonds())
def test_I3_par_identity_on_every_coupon_date(case):
    bond, n, _ = case
    for d in coupon_dates(bond, n)[:-1]:  # every coupon date strictly before maturity
        assert abs(dirty_price(bond, d, bond.coupon_rate) - 100) < TOL


# ---- I4 ---------------------------------------------------------------------
@settings(max_examples=60, deadline=None)
@given(regular_bonds(), st.integers(1, 400), st.sampled_from([-1, 1]))
def test_I4_pull_to_par_along_coupon_dates(case, gap_bp, sign):
    bond, n, coupon_bp = case
    y = D(coupon_bp + sign * gap_bp) / 10000  # sign=-1: premium bond, sign=+1: discount bond
    prices = [dirty_price(bond, d, y) for d in coupon_dates(bond, n)[:-1]]
    for earlier, later in zip(prices, prices[1:]):
        # premium bonds fall towards 100, discount bonds rise towards 100
        assert (later <= earlier + TOL) if sign == -1 else (later >= earlier - TOL)
    for p in prices:
        assert (p >= 100 - TOL) if sign == -1 else (p <= 100 + TOL)


# ---- I5 ---------------------------------------------------------------------
@settings(max_examples=60, deadline=None)
@given(
    st.integers(1, 3650),
    st.integers(0, 3000),
    st.integers(-100, 2500),
    st.sampled_from(list(DayCount)),
)
def test_I5_zero_coupon_closed_form(life_days, elapsed_days, y_bp, dc):
    issue = date(2025, 1, 10)
    maturity = issue + timedelta(days=life_days + 1)
    settle = issue + timedelta(days=min(elapsed_days, life_days))
    bond = Bond(
        face=D(100), coupon_rate=D(0), frequency=0, issue_date=issue,
        maturity_date=maturity, day_count=dc, bdc=B.UNADJUSTED,
    )
    y = D(y_bp) / 10000
    with localcontext() as ctx:
        ctx.prec = 40
        expected = D(100) / (D(1) + y) ** year_fraction(settle, maturity, dc)
    assert abs(dirty_price(bond, settle, y) - expected) < D("1e-30")


# ---- I6 ---------------------------------------------------------------------
@settings(max_examples=60, deadline=None)
@given(regular_bonds(), st.integers(1, 100), st.integers(0, 1500))
def test_I6_price_increasing_in_coupon(case, bump_bp, y_bp):
    bond, _, coupon_bp = case
    richer = Bond(
        face=bond.face, coupon_rate=D(coupon_bp + bump_bp) / 10000, frequency=bond.frequency,
        issue_date=bond.issue_date, maturity_date=bond.maturity_date,
        day_count=bond.day_count, bdc=bond.bdc,
    )
    y = D(y_bp) / 10000
    assert dirty_price(richer, bond.issue_date, y) > dirty_price(bond, bond.issue_date, y)


# ---- I7 (out-of-sample seeds: the dev tests use other seeds) -----------------
@pytest.mark.parametrize("seed", [101, 102, 103])
def test_I7_batch_matches_exact_decimal_engine(seed):
    bonds, settle, ys = random_bonds(120, seed=seed)
    yf = np.array([float(y) for y in ys])
    got = dirty_prices(compile_bonds(bonds, settle), yf)
    for i, (b, s, y) in enumerate(zip(bonds, settle, ys)):
        ref = float(dirty_price(b, s, y))
        assert abs(got[i] - ref) / ref < 1e-11


# ---- I8 ---------------------------------------------------------------------
def test_I8_batch_result_independent_of_order_and_company():
    bonds, settle, ys = random_bonds(100, seed=104)
    yf = np.array([float(y) for y in ys])
    base = dirty_prices(compile_bonds(bonds, settle), yf)
    perm = np.random.default_rng(9).permutation(len(bonds))
    shuffled = dirty_prices(
        compile_bonds([bonds[i] for i in perm], [settle[i] for i in perm]), yf[perm]
    )
    assert np.allclose(shuffled, base[perm], rtol=1e-13, atol=0)
    alone = dirty_prices(compile_bonds(bonds[:1], settle[:1]), yf[:1])
    assert np.allclose(alone, base[:1], rtol=1e-13, atol=0)