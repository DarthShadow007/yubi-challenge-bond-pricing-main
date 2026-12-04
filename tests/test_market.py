from datetime import date
from decimal import Decimal as D

import pytest
from hypothesis import given, settings, strategies as st

from bondengine.bond import Bond
from bondengine.calendars import BusinessDayConvention as B
from bondengine.daycount import DayCount
from bondengine.market import Quote, ZeroCurve, curve_prices
from bondengine.pricing import accrued_interest, dirty_price


def make(**kw):
    base = dict(
        face=D(100), coupon_rate=D("0.05"), frequency=2,
        issue_date=date(2025, 6, 15), maturity_date=date(2030, 6, 15), bdc=B.UNADJUSTED,
    )
    base.update(kw)
    return Bond(**base)


# ---- quotes -----------------------------------------------------------------
def test_quote_mid_and_spread():
    q = Quote(D("99.50"), D("99.70"))
    assert q.mid == D("99.60") and q.spread == D("0.20")


@pytest.mark.parametrize(
    "bid,ask",
    [(D("100"), D("99")), (D("0"), D("1")), (D("-1"), D("1")), (D("NaN"), D("100")), (99.5, D("100"))],
)
def test_bad_quotes_rejected(bid, ask):
    with pytest.raises(ValueError):
        Quote(bid, ask)


# ---- curve validation -------------------------------------------------------
@pytest.mark.parametrize(
    "pairs",
    [
        [],
        [(0, "0.04")],                      # zero tenor
        [(1, "0.04"), (1, "0.05")],         # not strictly increasing
        [(2, "0.04"), (1, "0.05")],         # decreasing
        [(1, "-1")],                        # rate <= -100%
        [(1, "NaN")],
        [(1, "inf")],
        [("inf", "0.04")],
    ],
)
def test_bad_curves_rejected(pairs):
    with pytest.raises(ValueError):
        ZeroCurve.from_pairs(pairs)


def test_mismatched_lengths_rejected():
    with pytest.raises(ValueError):
        ZeroCurve((D(1), D(2)), (D("0.04"),))


# ---- interpolation ----------------------------------------------------------
CURVE = ZeroCurve.from_pairs([(1, "0.04"), (3, "0.06"), (5, "0.05")])


def test_exact_at_nodes_linear_between_flat_outside():
    assert CURVE.zero_rate(D(1)) == D("0.04")
    assert CURVE.zero_rate(D(3)) == D("0.06")
    assert CURVE.zero_rate(D(2)) == D("0.05")          # midpoint of 0.04 and 0.06
    assert CURVE.zero_rate(D(4)) == D("0.055")
    assert CURVE.zero_rate(D("0.1")) == D("0.04")      # flat before first node
    assert CURVE.zero_rate(D(30)) == D("0.05")         # flat after last node


def test_discount_factor_basics():
    assert CURVE.discount_factor(D(0)) == 1
    flat = ZeroCurve.from_pairs([(1, "0.05")])
    # exp(-0.05 * 2) computed independently
    import math
    assert abs(float(flat.discount_factor(D(2))) - math.exp(-0.1)) < 1e-15
    with pytest.raises(ValueError):
        flat.discount_factor(D(-1))


nodes = st.lists(st.integers(1, 3000), min_size=2, max_size=8, unique=True).map(sorted)


@settings(max_examples=100, deadline=None)
@given(ts=nodes, base=st.integers(0, 800), steps=st.lists(st.integers(0, 300), min_size=8, max_size=8))
def test_upward_sloping_nonnegative_curve_has_decreasing_discount_factors(ts, base, steps):
    rates, r = [], base
    for s in steps[: len(ts)]:
        r += s
        rates.append(D(r) / 10000)
    curve = ZeroCurve.from_pairs([(D(t) / 100, rt) for t, rt in zip(ts, rates)])
    grid = [D(i) / 10 for i in range(0, 400)]
    dfs = [curve.discount_factor(t) for t in grid]
    assert all(0 < d <= 1 for d in dfs)
    assert all(a >= b for a, b in zip(dfs, dfs[1:]))


# ---- pricing off a curve ----------------------------------------------------
def test_zero_coupon_price_is_face_times_discount_factor():
    b = make(coupon_rate=D(0), frequency=0, day_count=DayCount.ACT_365F)
    settle = date(2026, 1, 15)
    dirty, clean = curve_prices(b, settle, CURVE)
    t = D((b.maturity_date - settle).days) / 365
    # tolerance: the test's own arithmetic runs at the default 28 digits
    assert abs(dirty - 100 * CURVE.discount_factor(t)) < D("1e-20")
    assert clean == dirty


def test_clean_equals_dirty_minus_accrued():
    b = make()
    s = date(2026, 2, 20)
    dirty, clean = curve_prices(b, s, CURVE)
    assert abs(clean - (dirty - accrued_interest(b, s))) < D("1e-20")


def test_flat_curve_close_to_equivalent_yield_price():
    # z (continuous) -> y (semi-annual): y = 2*(exp(z/2)-1). Time conventions differ
    # slightly (ACT/365 vs coupon-period counting), so allow 0.1%.
    import math

    z = 0.04
    y = D(repr(2 * (math.exp(z / 2) - 1)))
    b, s = make(), date(2026, 2, 20)
    dirty_curve, _ = curve_prices(b, s, ZeroCurve.from_pairs([(1, z)]))
    dirty_yield = dirty_price(b, s, y)
    assert abs(dirty_curve - dirty_yield) / dirty_yield < D("0.001")


@settings(max_examples=60, deadline=None)
@given(bp1=st.integers(-300, 800), bp2=st.integers(-300, 800))
def test_higher_curve_means_lower_price(bp1, bp2):
    if bp1 == bp2:
        return
    b, s = make(), date(2026, 2, 20)
    lo, hi = sorted([bp1, bp2])
    assert curve_prices(b, s, CURVE.shifted(lo))[0] > curve_prices(b, s, CURVE.shifted(hi))[0]


def test_curve_pricing_rejects_bad_settlement():
    b = make()
    with pytest.raises(ValueError):
        curve_prices(b, date(2025, 1, 1), CURVE)       # before issue
    with pytest.raises(ValueError):
        curve_prices(b, b.maturity_date, CURVE)        # nothing left to pay