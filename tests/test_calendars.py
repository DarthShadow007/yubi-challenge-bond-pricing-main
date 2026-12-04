from datetime import date

import pytest

from bondengine.calendars import BusinessDayConvention as B, Calendar

CAL = Calendar()
SAT = date(2026, 12, 5)


def test_weekend_detection():
    assert not CAL.is_business_day(SAT)
    assert CAL.is_business_day(date(2026, 12, 7))


def test_following_and_preceding():
    assert CAL.adjust(SAT, B.FOLLOWING) == date(2026, 12, 7)
    assert CAL.adjust(SAT, B.PRECEDING) == date(2026, 12, 4)


def test_unadjusted_leaves_date():
    assert CAL.adjust(SAT, B.UNADJUSTED) == SAT


def test_business_day_never_moves():
    for conv in B:
        assert CAL.adjust(date(2026, 12, 7), conv) == date(2026, 12, 7)


def test_modified_following_does_not_cross_month():
    # Sat 30 May 2026: Following would give 1 Jun (next month) -> go back to Fri 29 May
    d = date(2026, 5, 30)
    assert CAL.adjust(d, B.FOLLOWING) == date(2026, 6, 1)
    assert CAL.adjust(d, B.MODIFIED_FOLLOWING) == date(2026, 5, 29)


def test_holidays_are_skipped():
    cal = Calendar(holidays=frozenset({date(2026, 12, 7)}))
    assert cal.adjust(SAT, B.FOLLOWING) == date(2026, 12, 8)


def test_all_days_closed_fails_loudly():
    cal = Calendar(weekend=(0, 1, 2, 3, 4, 5, 6))
    with pytest.raises(ValueError):
        cal.adjust(date(2026, 12, 7), B.FOLLOWING)