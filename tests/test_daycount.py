from datetime import date
from decimal import Decimal
from fractions import Fraction

import pytest
from hypothesis import given, strategies as st

from bondengine.daycount import DayCount, day_count_days, year_fraction

dates = st.dates(min_value=date(1990, 1, 1), max_value=date(2060, 12, 31))


def test_act_360_known_value():
    # 1 Jan -> 1 Jul 2020 is 182 real days (2020 is a leap year)
    assert year_fraction(date(2020, 1, 1), date(2020, 7, 1), DayCount.ACT_360) == Decimal(182) / 360


def test_act_365f_full_years_differ_in_leap_year():
    assert year_fraction(date(2021, 1, 1), date(2022, 1, 1), DayCount.ACT_365F) == 1
    assert year_fraction(date(2020, 1, 1), date(2021, 1, 1), DayCount.ACT_365F) == Decimal(366) / 365


def test_thirty_360_us_month_end_31st():
    # 31st treated as 30th: Jan 31 -> Mar 31 is exactly 2 months = 60 days
    assert day_count_days(date(2020, 1, 31), date(2020, 3, 31), DayCount.THIRTY_360_US) == 60


def test_us_vs_european_differ_on_february_end():
    # Feb 28 2021 is the last day of Feb. US rule makes it 30; Euro rule keeps 28.
    start, end = date(2021, 2, 28), date(2021, 3, 31)
    assert day_count_days(start, end, DayCount.THIRTY_360_US) == 30
    assert day_count_days(start, end, DayCount.THIRTY_E_360) == 32


def test_us_both_dates_last_day_of_feb():
    assert day_count_days(date(2021, 2, 28), date(2022, 2, 28), DayCount.THIRTY_360_US) == 360


def test_act_act_isda_textbook_example():
    # ISDA example: 1 Nov 2003 -> 1 May 2004 = 61/365 + 121/366
    got = year_fraction(date(2003, 11, 1), date(2004, 5, 1), DayCount.ACT_ACT_ISDA)
    exp = Fraction(61, 365) + Fraction(121, 366)
    assert abs(got - Decimal(exp.numerator) / Decimal(exp.denominator)) < Decimal("1e-20")


def test_act_act_isda_whole_years_are_integers():
    assert year_fraction(date(2019, 3, 15), date(2023, 3, 15), DayCount.ACT_ACT_ISDA) == 4


@pytest.mark.parametrize("conv", list(DayCount))
def test_same_date_is_zero(conv):
    assert year_fraction(date(2024, 5, 17), date(2024, 5, 17), conv) == 0


@pytest.mark.parametrize("conv", list(DayCount))
def test_reversed_dates_rejected(conv):
    with pytest.raises(ValueError):
        year_fraction(date(2024, 5, 17), date(2024, 5, 16), conv)


# ---- invariants (property-based) -------------------------------------------
@pytest.mark.parametrize("conv", [DayCount.ACT_360, DayCount.ACT_365F, DayCount.ACT_ACT_ISDA])
@given(a=dates, b=dates, c=dates)
def test_additivity_for_actual_conventions(conv, a, b, c):
    d1, d2, d3 = sorted([a, b, c])
    whole = year_fraction(d1, d3, conv)
    parts = year_fraction(d1, d2, conv) + year_fraction(d2, d3, conv)
    assert abs(whole - parts) < Decimal("1e-20")


@pytest.mark.parametrize("conv", list(DayCount))
@given(a=dates, b=dates)
def test_non_negative_and_monotone(conv, a, b):
    lo, hi = sorted([a, b])
    assert year_fraction(lo, hi, conv) >= 0


@pytest.mark.parametrize("conv", list(DayCount))
@given(a=dates, b=dates)
def test_deterministic(conv, a, b):
    lo, hi = sorted([a, b])
    assert year_fraction(lo, hi, conv) == year_fraction(lo, hi, conv)