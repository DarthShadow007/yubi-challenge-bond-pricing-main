"""Day-count conventions.

A day-count convention answers: "how much of a year has elapsed between two
dates?" That fraction scales coupon interest, so the convention directly
changes bond cash flows and prices.

All results are exact ``Decimal`` values (no binary floating-point error), which
is what makes the reference engine deterministic.
"""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal
from enum import Enum


class DayCount(str, Enum):
    THIRTY_360_US = "30/360 US"      # US corporate / agency bond basis
    THIRTY_E_360 = "30E/360"         # Eurobond basis
    ACT_360 = "ACT/360"              # money-market basis
    ACT_365F = "ACT/365F"            # fixed 365-day year
    ACT_ACT_ISDA = "ACT/ACT ISDA"    # actual days, split by leap/non-leap year


def _is_last_day_of_feb(d: date) -> bool:
    return d.month == 2 and d.day == calendar.monthrange(d.year, 2)[1]


def _days_in_year(year: int) -> int:
    return 366 if calendar.isleap(year) else 365


def _thirty_360(y1: int, m1: int, d1: int, y2: int, m2: int, d2: int) -> int:
    return 360 * (y2 - y1) + 30 * (m2 - m1) + (d2 - d1)


def day_count_days(start: date, end: date, convention: DayCount) -> int:
    """Number of 'days' between start and end under the convention.

    For the 30/360 family this is the adjusted 30-day-month count; for ACT
    conventions it is the real calendar day difference.
    """
    if end < start:
        raise ValueError(f"end {end} is before start {start}")

    if convention is DayCount.THIRTY_360_US:
        d1, d2 = start.day, end.day
        # US (NASD) end-of-February rules, applied in this order.
        if _is_last_day_of_feb(start) and _is_last_day_of_feb(end):
            d2 = 30
        if _is_last_day_of_feb(start):
            d1 = 30
        if d2 == 31 and d1 >= 30:
            d2 = 30
        if d1 == 31:
            d1 = 30
        return _thirty_360(start.year, start.month, d1, end.year, end.month, d2)

    if convention is DayCount.THIRTY_E_360:
        d1, d2 = min(start.day, 30), min(end.day, 30)
        return _thirty_360(start.year, start.month, d1, end.year, end.month, d2)

    return (end - start).days  # ACT/* conventions


def year_fraction(start: date, end: date, convention: DayCount) -> Decimal:
    """Fraction of a year between ``start`` and ``end`` (exact Decimal)."""
    days = day_count_days(start, end, convention)

    if convention in (DayCount.THIRTY_360_US, DayCount.THIRTY_E_360, DayCount.ACT_360):
        return Decimal(days) / Decimal(360)

    if convention is DayCount.ACT_365F:
        return Decimal(days) / Decimal(365)

    # ACT/ACT ISDA: each part of the period is divided by the length of the
    # year it falls in. This makes the measure additive across split dates.
    if start == end:
        return Decimal(0)
    if start.year == end.year:
        return Decimal(days) / Decimal(_days_in_year(start.year))
    first = (date(start.year + 1, 1, 1) - start).days
    last = (end - date(end.year, 1, 1)).days
    whole_years = end.year - start.year - 1
    return (
        Decimal(first) / Decimal(_days_in_year(start.year))
        + Decimal(whole_years)
        + Decimal(last) / Decimal(_days_in_year(end.year))
    )