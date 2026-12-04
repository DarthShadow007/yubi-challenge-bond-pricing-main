from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given, strategies as st

from bondengine.bond import Bond
from bondengine.calendars import BusinessDayConvention as B
from bondengine.daycount import DayCount
from bondengine.schedule import add_months, generate_cashflows, remaining_cashflows


def make(**kw):
    base = dict(
        face=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        frequency=2,
        issue_date=date(2025, 6, 15),
        maturity_date=date(2030, 6, 15),
        bdc=B.UNADJUSTED,
    )
    base.update(kw)
    return Bond(**base)


def test_plain_semiannual_schedule():
    flows = generate_cashflows(make())
    assert len(flows) == 10
    assert all(cf.coupon == Decimal("2.5") for cf in flows)
    assert not any(cf.is_stub for cf in flows)
    assert flows[-1].principal == 100 and flows[-1].amount == Decimal("102.5")


def test_short_first_stub_is_prorated():
    flows = generate_cashflows(make(issue_date=date(2025, 9, 1)))
    first = flows[0]
    assert first.is_stub
    assert (first.accrual_start, first.accrual_end) == (date(2025, 9, 1), date(2025, 12, 15))
    # 30/360 US: Sep 1 -> Dec 15 = 104 days
    assert first.coupon == Decimal(100) * Decimal("0.05") * Decimal(104) / Decimal(360)
    assert len(flows) == 10


def test_zero_coupon_single_cashflow():
    b = make(coupon_rate=Decimal(0), frequency=0)
    flows = generate_cashflows(b)
    assert len(flows) == 1 and flows[0].amount == 100 and flows[0].coupon == 0


def test_end_of_month_rule():
    maturity = date(2030, 2, 28)
    plain = generate_cashflows(make(issue_date=date(2029, 1, 1), maturity_date=maturity))
    eom = generate_cashflows(make(issue_date=date(2029, 1, 1), maturity_date=maturity, end_of_month=True))
    assert plain[-1].accrual_start == date(2029, 8, 28)
    assert eom[-1].accrual_start == date(2029, 8, 31)


def test_day_31_clamps_in_short_months():
    flows = generate_cashflows(make(issue_date=date(2029, 1, 1), maturity_date=date(2030, 8, 31)))
    starts = [cf.accrual_start for cf in flows]
    assert date(2030, 2, 28) in starts  # clamped, not an invalid date


def test_payment_dates_use_business_day_convention():
    b = make(bdc=B.FOLLOWING, issue_date=date(2029, 6, 15))
    flows = generate_cashflows(b)
    assert flows[0].accrual_end == date(2029, 12, 15)   # Saturday
    assert flows[0].payment_date == date(2029, 12, 17)  # next Monday
    assert flows[-1].payment_date == date(2030, 6, 17)  # 15 Jun 2030 is a Saturday


def test_remaining_cashflows_excludes_past():
    flows = remaining_cashflows(make(), date(2027, 6, 15))
    assert flows[0].payment_date == date(2027, 12, 15)  # payment on settlement is not received
    assert len(flows) == 6


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(face=Decimal(0)),
        dict(coupon_rate=Decimal("-0.01")),
        dict(frequency=3),
        dict(frequency=0),  # coupon 5% but zero-coupon frequency
        dict(coupon_rate=Decimal(0)),  # frequency 2 but 0% coupon
        dict(maturity_date=date(2025, 6, 15)),
        dict(end_of_month=True),  # maturity 15 Jun is not a month-end
    ],
)
def test_invalid_bonds_rejected(kwargs):
    with pytest.raises(ValueError):
        make(**kwargs)


def test_add_months_never_invalid():
    assert add_months(date(2024, 1, 31), 1, 31, False) == date(2024, 2, 29)
    assert add_months(date(2023, 1, 31), 1, 31, False) == date(2023, 2, 28)
    assert add_months(date(2024, 3, 15), -15, 15, False) == date(2022, 12, 15)


def _is_month_end(d):
    import calendar

    return d.day == calendar.monthrange(d.year, d.month)[1]


# ---- invariants (property-based) -------------------------------------------
@given(
    freq=st.sampled_from([1, 2, 4, 12]),
    issue=st.dates(min_value=date(2000, 1, 1), max_value=date(2040, 12, 31)),
    years=st.integers(min_value=1, max_value=30),
    extra_days=st.integers(min_value=0, max_value=27),
    eom=st.booleans(),
    bdc=st.sampled_from(list(B)),
    dc=st.sampled_from(list(DayCount)),
)
def test_schedule_invariants(freq, issue, years, extra_days, eom, bdc, dc):
    from datetime import timedelta

    try:
        maturity = date(issue.year + years, issue.month, min(issue.day, 28)) + timedelta(days=extra_days)
    except ValueError:
        return
    b = Bond(Decimal("100"), Decimal("0.06"), freq, issue, maturity, dc, bdc, end_of_month=eom and _is_month_end(maturity))
    flows = generate_cashflows(b)

    # 1. principal repaid exactly once, equal to face, at the end
    assert sum(cf.principal for cf in flows) == b.face
    assert flows[-1].principal == b.face
    # 2. accrual periods are contiguous and cover [issue, maturity] exactly
    assert flows[0].accrual_start == issue and flows[-1].accrual_end == maturity
    for prev, nxt in zip(flows, flows[1:]):
        assert prev.accrual_end == nxt.accrual_start
    # 3. strictly increasing, never negative coupons
    assert all(cf.accrual_start < cf.accrual_end for cf in flows)
    assert all(cf.coupon >= 0 for cf in flows)
    # 4. at most one stub, and only as the first period
    assert not any(cf.is_stub for cf in flows[1:])
    # 5. determinism
    assert flows == generate_cashflows(b)