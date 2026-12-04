from datetime import date, timedelta
from decimal import Decimal, getcontext, localcontext
from fractions import Fraction

import pytest
from hypothesis import given, settings, strategies as st

from bondengine.bond import Bond
from bondengine.calendars import BusinessDayConvention as B
from bondengine.daycount import DayCount
from bondengine.pricing import (
    accrued_interest,
    clean_price,
    dirty_price,
    risk_measures,
    yield_from_price,
)
from bondengine.schedule import generate_cashflows

D = Decimal


def make(**kw):
    base = dict(
        face=D(100),
        coupon_rate=D("0.05"),
        frequency=2,
        issue_date=date(2025, 6, 15),
        maturity_date=date(2030, 6, 15),
        bdc=B.UNADJUSTED,
    )
    base.update(kw)
    return Bond(**base)


def frac(d: Decimal) -> Fraction:
    return Fraction(d)


# ---- hand-computed reference values -----------------------------------------
def test_par_bond_prices_at_100():
    b = make()
    assert abs(dirty_price(b, b.issue_date, D("0.05")) - 100) < D("1e-30")


def test_three_year_annual_bond_matches_exact_fractions():
    b = make(frequency=1, issue_date=date(2025, 1, 1), maturity_date=date(2028, 1, 1))
    got = dirty_price(b, b.issue_date, D("0.06"))
    r = Fraction(106, 100)
    exact = 5 / r + 5 / r**2 + 105 / r**3
    assert abs(frac(got) - exact) < Fraction(1, 10**25)
    assert D("97.32") < got < D("97.33")  # textbook value ~97.3265


def test_zero_coupon_matches_exact_formula():
    b = make(
        coupon_rate=D(0), frequency=0, day_count=DayCount.ACT_365F,
        issue_date=date(2025, 1, 1), maturity_date=date(2027, 1, 1),  # 730 days = 2.0 years
    )
    got = dirty_price(b, b.issue_date, D("0.05"))
    exact = 100 / Fraction(105, 100) ** 2
    assert abs(frac(got) - exact) < Fraction(1, 10**25)
    assert accrued_interest(b, b.issue_date) == 0


# ---- accrued interest -------------------------------------------------------
def test_accrued_half_period_is_half_coupon():
    b = make()
    assert accrued_interest(b, date(2025, 9, 15)) == D("1.25")  # 90/180 of 2.50


def test_accrued_is_zero_on_coupon_date_and_clean_equals_dirty():
    b = make()
    d = date(2025, 12, 15)
    assert accrued_interest(b, d) == 0
    assert clean_price(b, d, D("0.04")) == dirty_price(b, d, D("0.04"))


def test_clean_is_dirty_minus_accrued():
    b = make()
    s = date(2026, 2, 20)
    y = D("0.043")
    # tolerance: this test's own subtraction runs in the default 28-digit context
    assert abs(clean_price(b, s, y) - (dirty_price(b, s, y) - accrued_interest(b, s))) < D("1e-20")


def test_accrued_in_stub_period_uses_stub_coupon():
    b = make(issue_date=date(2025, 9, 1))  # stub 1 Sep -> 15 Dec, coupon 1.4444
    stub_coupon = generate_cashflows(b)[0].coupon
    a = accrued_interest(b, date(2025, 10, 16))
    assert 0 < a < stub_coupon


# ---- pull to par ------------------------------------------------------------
def coupon_dates(b):
    return [cf.accrual_end for cf in generate_cashflows(b)][:-1]


def test_premium_bond_pulls_down_to_par():
    b = make()
    prices = [clean_price(b, d, D("0.03")) for d in coupon_dates(b)]
    assert all(p > 100 for p in prices)
    assert all(x > y for x, y in zip(prices, prices[1:]))


def test_discount_bond_pulls_up_to_par():
    b = make()
    prices = [clean_price(b, d, D("0.07")) for d in coupon_dates(b)]
    assert all(p < 100 for p in prices)
    assert all(x < y for x, y in zip(prices, prices[1:]))


# ---- risk measures vs finite differences -----------------------------------
@pytest.mark.parametrize("settle", [date(2025, 6, 15), date(2026, 3, 3), date(2029, 12, 1)])
def test_risk_matches_numerical_derivatives(settle):
    b = make()
    y, h = D("0.045"), D("0.00001")
    p0, up, dn = (dirty_price(b, settle, y + s) for s in (D(0), h, -h))
    r = risk_measures(b, settle, y)
    num_mod = -(up - dn) / (2 * h) / p0
    num_conv = (up - 2 * p0 + dn) / (h * h) / p0
    assert abs(r.modified_duration - num_mod) / num_mod < D("1e-7")
    assert abs(r.convexity - num_conv) / num_conv < D("1e-6")
    assert abs(r.dv01 - (dn - up) / 2 * D("0.0001") / h) / r.dv01 < D("1e-6")
    assert abs(r.macaulay_duration - r.modified_duration * (1 + y / 2)) < D("1e-25")


def test_zero_coupon_macaulay_duration_equals_maturity():
    b = make(
        coupon_rate=D(0), frequency=0, day_count=DayCount.ACT_365F,
        issue_date=date(2025, 1, 1), maturity_date=date(2030, 1, 1),
    )
    r = risk_measures(b, date(2025, 1, 1), D("0.04"))
    assert abs(r.macaulay_duration - D(1826) / 365) < D("1e-25")


# ---- yield solver -----------------------------------------------------------
def test_yield_roundtrip_simple():
    b = make()
    p = clean_price(b, date(2026, 2, 20), D("0.0437"))
    assert abs(yield_from_price(b, date(2026, 2, 20), p) - D("0.0437")) < D("1e-12")


def test_par_price_gives_coupon_yield():
    b = make()
    assert abs(yield_from_price(b, b.issue_date, D(100)) - D("0.05")) < D("1e-12")


def test_negative_yields_supported():
    b = make()
    p = clean_price(b, b.issue_date, D("-0.01"))
    assert p > 100
    assert abs(yield_from_price(b, b.issue_date, p) - D("-0.01")) < D("1e-12")


def test_solver_handles_extreme_prices():
    b = make()
    for y in (D("-0.5"), D("0.0001"), D("0.9"), D("5")):
        p = clean_price(b, b.issue_date, y)
        assert abs(yield_from_price(b, b.issue_date, p) - y) < D("1e-9")


# ---- error handling ---------------------------------------------------------
def test_rejects_bad_inputs():
    b = make()
    with pytest.raises(ValueError):
        dirty_price(b, date(2025, 6, 14), D("0.05"))       # before issue
    with pytest.raises(ValueError):
        dirty_price(b, b.maturity_date, D("0.05"))         # on maturity
    with pytest.raises(ValueError):
        dirty_price(b, b.issue_date, D("-2"))              # yield <= -m
    with pytest.raises(ValueError):
        yield_from_price(b, b.issue_date, D(0))            # non-positive price
    with pytest.raises(ValueError):
        yield_from_price(b, b.issue_date, D("1e-60"))      # below solvable range


# ---- determinism / isolation ------------------------------------------------
def test_result_independent_of_callers_decimal_context():
    b = make()
    s, y = date(2026, 2, 20), D("0.043")
    ref = (clean_price(b, s, y), risk_measures(b, s, y), yield_from_price(b, s, D(99)))
    with localcontext() as ctx:
        ctx.prec = 5
        got = (clean_price(b, s, y), risk_measures(b, s, y), yield_from_price(b, s, D(99)))
    assert got == ref
    assert getcontext().prec == 28  # our code must not leak a context change


def test_deterministic_repeat():
    b = make()
    assert clean_price(b, date(2026, 2, 20), D("0.04")) == clean_price(b, date(2026, 2, 20), D("0.04"))


# ---- property-based invariants ---------------------------------------------
bond_strategy = st.builds(
    lambda freq, years, cpn, dc, bdc: make(
        frequency=freq,
        coupon_rate=D(cpn) / 10000,
        maturity_date=date(2025 + years, 6, 15),
        day_count=dc,
        bdc=bdc,
    ),
    freq=st.sampled_from([1, 2, 4, 12]),
    years=st.integers(1, 15),
    cpn=st.integers(50, 1200),  # 0.5% .. 12% in bp
    dc=st.sampled_from(list(DayCount)),
    bdc=st.sampled_from(list(B)),
)


def settlement_for(b, offset_frac):
    span = (b.maturity_date - b.issue_date).days - 1
    return b.issue_date + timedelta(days=int(span * offset_frac))


@settings(max_examples=150, deadline=None)
@given(b=bond_strategy, off=st.floats(0, 1), yb=st.integers(-200, 2500), clean=st.booleans())
def test_price_yield_roundtrip(b, off, yb, clean):
    s = settlement_for(b, off)
    y = D(yb) / 10000
    p = clean_price(b, s, y) if clean else dirty_price(b, s, y)
    assert abs(yield_from_price(b, s, p, clean=clean) - y) < D("1e-10")


@settings(max_examples=150, deadline=None)
@given(b=bond_strategy, off=st.floats(0, 1), y1=st.integers(-200, 2500), y2=st.integers(-200, 2500))
def test_price_strictly_decreasing_in_yield(b, off, y1, y2):
    if y1 == y2:
        return
    s = settlement_for(b, off)
    lo, hi = sorted([y1, y2])
    assert dirty_price(b, s, D(lo) / 10000) > dirty_price(b, s, D(hi) / 10000)


@settings(max_examples=150, deadline=None)
@given(b=bond_strategy, off=st.floats(0, 1), yb=st.integers(-200, 2500))
def test_accrued_bounds_and_positive_risk(b, off, yb):
    s = settlement_for(b, off)
    y = D(yb) / 10000
    first = [cf for cf in generate_cashflows(b) if cf.accrual_end > s][0]
    a = accrued_interest(b, s)
    assert 0 <= a <= first.coupon * 100 / b.face
    r = risk_measures(b, s, y)
    assert r.modified_duration > 0 and r.convexity > 0 and r.dv01 > 0
    # a coupon bond's Macaulay duration cannot exceed its remaining life
    assert r.macaulay_duration <= (b.maturity_date - s).days / D(365) + D("0.1")