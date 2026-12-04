"""Parity against QuantLib (a widely used third-party library) on a grid of bonds.

QuantLib is TEST-ONLY and optional: the test is skipped if it is not installed, so the
one-command run and ``pytest`` never depend on it. To run it:

    pip install QuantLib            # then pin the version that resolves, in requirements-parity.txt

Scope (stated honestly): the grid covers the conventions where QuantLib and this engine
define the SAME quantity.
* 30/360 US and 30E/360, regular bonds, settlement on the issue date and mid-period.
  There QuantLib's yield formula (time = 30/360 year fraction of settle -> payment)
  coincides with the street convention used here (time = whole periods + remaining fraction).
* ACT/360, ACT/365F and ACT/ACT ISDA are NOT compared: QuantLib accrues ``rate * yearfraction``
  while this engine accrues ``coupon * elapsed-fraction-of-period``; they are different
  (both legitimate) conventions, so a mismatch there would not be a bug. Those conventions
  are verified against the independent oracle in test_oracle_parity.py instead.
"""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest

ql = pytest.importorskip("QuantLib")

from bondengine.bond import Bond  # noqa: E402
from bondengine.calendars import BusinessDayConvention as B  # noqa: E402
from bondengine.daycount import DayCount  # noqa: E402
from bondengine.pricing import accrued_interest, clean_price  # noqa: E402

FREQ = {1: ql.Annual, 2: ql.Semiannual, 4: ql.Quarterly, 12: ql.Monthly}


def _us_30_360():
    return ql.Thirty360(getattr(ql.Thirty360, "BondBasis", None) or ql.Thirty360.USA)


def _eu_30_360():
    return ql.Thirty360(getattr(ql.Thirty360, "EurobondBasis", None) or ql.Thirty360.European)


QL_DC = {DayCount.THIRTY_360_US: _us_30_360, DayCount.THIRTY_E_360: _eu_30_360}


def _qd(d: date):
    return ql.Date(d.day, d.month, d.year)


def months_later(d: date, k: int) -> date:
    y, m0 = divmod(d.month - 1 + k, 12)
    return date(d.year + y, m0 + 1, d.day)


def _prices(freq, years, coupon, dc, settle, y):
    issue = date(2025, 3, 15)
    maturity = months_later(issue, 12 * years)
    ours = Bond(
        face=D(100), coupon_rate=D(str(coupon)), frequency=freq, issue_date=issue,
        maturity_date=maturity, day_count=dc, bdc=B.UNADJUSTED,
    )
    schedule = ql.Schedule(
        _qd(issue), _qd(maturity), ql.Period(12 // freq, ql.Months), ql.NullCalendar(),
        ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, False,
    )
    ql.Settings.instance().evaluationDate = _qd(settle)
    day_counter = QL_DC[dc]()
    bond = ql.FixedRateBond(0, 100.0, schedule, [coupon], day_counter)
    ql_clean = bond.cleanPrice(y, day_counter, ql.Compounded, FREQ[freq], _qd(settle))
    ql_accrued = bond.accruedAmount(_qd(settle))
    return ours, ql_clean, ql_accrued


GRID = [
    (f, yrs, cpn, dc, y)
    for f in (1, 2, 4, 12)
    for yrs in (2, 5, 10)
    for cpn in (0.03, 0.065)
    for dc in QL_DC
    for y in (0.0, 0.02, 0.07, 0.15)
]


@pytest.mark.parametrize("freq,years,coupon,dc,y", GRID)
def test_clean_price_and_accrued_match_quantlib(freq, years, coupon, dc, y):
    issue = date(2025, 3, 15)
    step_days = 365 // freq
    for offset in (0, step_days // 3, step_days + step_days // 2):  # issue date, mid-period x2
        settle = issue + timedelta(days=offset)
        ours, ql_clean, ql_accrued = _prices(freq, years, coupon, dc, settle, y)
        assert float(clean_price(ours, settle, D(str(y)))) == pytest.approx(ql_clean, abs=1e-8)
        assert float(accrued_interest(ours, settle)) == pytest.approx(ql_accrued, abs=1e-8)