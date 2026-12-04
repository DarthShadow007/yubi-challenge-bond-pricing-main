"""Adversarial and out-of-sample scenarios.

The engine must either return a correct, finite answer or raise a clear ``ValueError``.
It must never hang, return NaN/inf, or silently return a wrong number. Scenarios:
extreme / negative / zero yields, tiny and huge face values, holiday-heavy calendars,
a calendar with every day closed, month-end and leap-day maturities, one day to maturity,
stubs, 100-year monthly bonds, unreachable prices for the solver, and hostile batches.
"""

from datetime import date, timedelta
from decimal import Decimal as D

import numpy as np
import pytest

from bondengine.batch import (
    clean_prices,
    compile_bonds,
    dirty_prices,
    risk_measures_batch,
    yields_from_prices,
)
from bondengine.bond import Bond
from bondengine.calendars import BusinessDayConvention as B
from bondengine.calendars import Calendar
from bondengine.daycount import DayCount
from bondengine.pricing import (
    accrued_interest,
    clean_price,
    dirty_price,
    risk_measures,
    yield_from_price,
)


def make(**kw):
    base = dict(
        face=D(100), coupon_rate=D("0.05"), frequency=2,
        issue_date=date(2025, 6, 15), maturity_date=date(2030, 6, 15), bdc=B.UNADJUSTED,
    )
    base.update(kw)
    return Bond(**base)


# ---- yields: extreme, zero, negative ------------------------------------------
@pytest.mark.parametrize("freq", [1, 2, 4, 12])
@pytest.mark.parametrize("y", ["-0.5", "-0.05", "-0.001", "0", "0.000000000001", "0.5", "5", "40"])
def test_extreme_yields_price_and_round_trip(freq, y):
    bond = make(frequency=freq)
    settle = date(2026, 2, 20)
    y = D(y)
    assert dirty_price(bond, settle, y) > 0
    # At a 4000% yield the dirty price is smaller than the accrued interest, so the CLEAN
    # price is legitimately negative; the solver works on dirty = clean + accrued and must
    # still invert it.
    price = clean_price(bond, settle, y)
    assert abs(yield_from_price(bond, settle, price) - y) < D("1e-9") * max(D(1), abs(y))


@pytest.mark.parametrize("freq", [1, 2, 4, 12])
def test_yield_at_or_below_minus_m_is_rejected(freq):
    bond = make(frequency=freq)
    for y in (D(-freq), D(-freq) - D("0.5"), D(-1000)):
        with pytest.raises(ValueError):
            dirty_price(bond, date(2026, 2, 20), y)


def test_zero_yield_price_is_sum_of_cash_flows():
    b = make(issue_date=date(2025, 1, 1), maturity_date=date(2028, 1, 1), frequency=1)
    assert abs(dirty_price(b, b.issue_date, D(0)) - D(115)) < D("1e-25")


# ---- notional: tiny and huge faces must give the same per-100 price ------------
@pytest.mark.parametrize("face", ["0.01", "1", "100", "1000000", "1000000000000"])
def test_price_per_100_is_independent_of_face(face):
    settle, y = date(2026, 2, 20), D("0.043")
    ref, other = make(face=D(100)), make(face=D(face))
    assert abs(dirty_price(other, settle, y) - dirty_price(ref, settle, y)) < D("1e-25")
    assert abs(accrued_interest(other, settle) - accrued_interest(ref, settle)) < D("1e-25")
    assert abs(risk_measures(other, settle, y).dv01 - risk_measures(ref, settle, y).dv01) < D("1e-25")


# ---- calendars -------------------------------------------------------------------
def test_business_day_adjustment_does_not_change_price():
    """Decision #5: unadjusted dates drive the maths; payment delays are not priced."""
    holidays = frozenset(date(2025, 6, 15) + timedelta(days=d) for d in range(0, 4000, 7))
    cal = Calendar(holidays=holidays)
    settle, y = date(2026, 2, 20), D("0.047")
    ref = dirty_price(make(), settle, y)
    for bdc in B:
        assert dirty_price(make(bdc=bdc, calendar=cal), settle, y) == ref


def test_calendar_with_every_day_closed_fails_loudly_not_forever():
    cal = Calendar(weekend=(0, 1, 2, 3, 4, 5, 6))
    with pytest.raises(ValueError):
        dirty_price(make(bdc=B.FOLLOWING, calendar=cal), date(2026, 2, 20), D("0.05"))


# ---- month-end, leap day, stubs, long bonds -------------------------------------
def test_end_of_month_par_identity_across_a_leap_february():
    b = make(
        issue_date=date(2020, 8, 31), maturity_date=date(2025, 2, 28),
        end_of_month=True, day_count=DayCount.ACT_ACT_ISDA,
    )
    assert abs(dirty_price(b, b.issue_date, b.coupon_rate) - 100) < D("1e-25")


@pytest.mark.parametrize("dc", list(DayCount))
def test_leap_day_maturity_prices_and_round_trips(dc):
    b = make(issue_date=date(2024, 2, 29), maturity_date=date(2028, 2, 29), day_count=dc, frequency=4)
    settle = date(2026, 3, 1)
    price = clean_price(b, settle, D("0.041"))
    assert abs(yield_from_price(b, settle, price) - D("0.041")) < D("1e-12")


def test_one_day_before_maturity_is_priced_sanely():
    b = make()
    settle = b.maturity_date - timedelta(days=1)
    dirty = dirty_price(b, settle, D("0.05"))
    assert 100 < dirty < D("102.6")  # redemption plus last coupon, discounted by 1/180 of a period
    assert D("2.4") < accrued_interest(b, settle) < D("2.5")


def test_settlement_outside_the_life_of_the_bond_is_rejected():
    b = make()
    for bad in (b.maturity_date, b.maturity_date + timedelta(days=1), b.issue_date - timedelta(days=1)):
        with pytest.raises(ValueError):
            dirty_price(b, bad, D("0.05"))
    dirty_price(b, b.issue_date, D("0.05"))  # the issue date itself is fine


def test_short_first_stub_round_trips_and_pays_a_prorated_coupon():
    b = make(issue_date=date(2025, 2, 1), maturity_date=date(2030, 6, 15))
    settle = date(2025, 3, 10)
    price = clean_price(b, settle, D("0.052"))
    assert abs(yield_from_price(b, settle, price) - D("0.052")) < D("1e-12")


def test_hundred_year_monthly_bond():
    b = make(frequency=12, issue_date=date(2025, 1, 15), maturity_date=date(2125, 1, 15))
    assert abs(dirty_price(b, b.issue_date, b.coupon_rate) - 100) < D("1e-20")
    r = risk_measures(b, b.issue_date, D("0.05"))
    assert 0 < r.modified_duration < 100 and r.convexity > 0


# ---- solver: unreachable prices must raise, never hang ---------------------------
@pytest.mark.parametrize("price", ["-5", "-1e9", "1e100"])
def test_solver_rejects_unreachable_clean_prices(price):
    with pytest.raises(ValueError):
        yield_from_price(make(), date(2026, 2, 20), D(price))


@pytest.mark.parametrize("price", ["0", "-1", "1e-9", "1e100"])
def test_solver_rejects_unreachable_dirty_prices(price):
    with pytest.raises(ValueError):
        yield_from_price(make(), date(2026, 2, 20), D(price), clean=False)


@pytest.mark.parametrize("price", ["1e9", "1e30"])
def test_solver_handles_huge_but_reachable_prices(price):
    """A 1e30 price is reachable (yield very close to -m); the answer must be finite and legal."""
    y = yield_from_price(make(), date(2026, 2, 20), D(price), clean=False)
    assert -2 < y < -1
    assert abs(dirty_price(make(), date(2026, 2, 20), y) / D(price) - 1) < D("1e-9")


# ---- batch engine under hostile input --------------------------------------------
def mixed_batch():
    bonds = [
        make(),
        make(frequency=0, coupon_rate=D(0), day_count=DayCount.ACT_365F),
        make(issue_date=date(2025, 2, 1), frequency=4),                       # stub
        make(frequency=12, day_count=DayCount.ACT_ACT_ISDA),
        make(issue_date=date(2020, 8, 31), maturity_date=date(2025, 2, 28), end_of_month=True),
        make(face=D("1e12"), frequency=1),
    ]
    settles = [date(2026, 2, 20), date(2026, 2, 20), date(2025, 3, 10),
               date(2026, 7, 4), date(2021, 1, 1), date(2027, 1, 1)]
    return bonds, settles


@pytest.mark.parametrize("y", [-0.01, 0.0, 0.0001, 0.05, 0.4, 3.0])
def test_batch_matches_reference_on_mixed_and_extreme_inputs(y):
    bonds, settles = mixed_batch()
    cb = compile_bonds(bonds, settles)
    got = dirty_prices(cb, np.full(len(bonds), y))
    for i, (b, s) in enumerate(zip(bonds, settles)):
        ref = float(dirty_price(b, s, D(repr(float(y)))))
        assert abs(got[i] - ref) / ref < 1e-11


def test_batch_clean_equals_dirty_minus_accrued_and_risk_is_sane():
    bonds, settles = mixed_batch()
    cb = compile_bonds(bonds, settles)
    y = np.full(len(bonds), 0.05)
    assert np.allclose(clean_prices(cb, y), dirty_prices(cb, y) - cb.accrued, rtol=0, atol=1e-12)
    r = risk_measures_batch(cb, y)
    assert np.all(r.modified_duration > 0) and np.all(r.convexity > 0) and np.all(r.dv01 > 0)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_batch_rejects_non_finite_yields(bad):
    bonds, settles = mixed_batch()
    cb = compile_bonds(bonds, settles)
    y = np.full(len(bonds), 0.05)
    y[2] = bad
    with pytest.raises(ValueError):
        dirty_prices(cb, y)


def test_batch_rejects_yield_at_or_below_minus_m_and_bad_shapes():
    bonds, settles = mixed_batch()
    cb = compile_bonds(bonds, settles)
    y = np.full(len(bonds), 0.05)
    y[0] = -2.0  # bond 0 is semiannual: base = 1 + y/2 = 0
    with pytest.raises(ValueError):
        dirty_prices(cb, y)
    with pytest.raises(ValueError):
        dirty_prices(cb, np.full(len(bonds) + 1, 0.05))
    with pytest.raises(ValueError):
        compile_bonds([], [])
    with pytest.raises(ValueError):
        compile_bonds(bonds, settles[:-1])


def test_batch_solver_rejects_bad_prices_and_inverts_good_ones():
    bonds, settles = mixed_batch()
    cb = compile_bonds(bonds, settles)
    y = np.array([0.01, 0.03, 0.05, 0.07, 0.02, 0.04])
    p = clean_prices(cb, y)
    assert np.allclose(yields_from_prices(cb, p), y, atol=1e-10)
    for bad in (0.0, -1.0, float("nan"), float("inf"), 1e100):
        q = p.copy()
        q[1] = bad
        with pytest.raises(ValueError):
            yields_from_prices(cb, q)


def test_duplicate_bonds_in_one_batch_get_identical_prices():
    b, s = make(), date(2026, 2, 20)
    cb = compile_bonds([b] * 50, [s] * 50)
    out = dirty_prices(cb, np.full(50, 0.043))
    assert np.all(out == out[0])