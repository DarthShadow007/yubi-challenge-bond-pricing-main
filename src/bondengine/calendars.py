"""Business-day calendars and date-adjustment conventions.

A coupon due on a Saturday is paid on a business day. *Which* business day
depends on the convention in the term sheet.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum


class BusinessDayConvention(str, Enum):
    UNADJUSTED = "Unadjusted"
    FOLLOWING = "Following"                    # next business day
    MODIFIED_FOLLOWING = "Modified Following"  # next, unless it crosses month-end, then previous
    PRECEDING = "Preceding"                    # previous business day


@dataclass(frozen=True)
class Calendar:
    """Weekends (Sat/Sun by default) plus an explicit set of holidays."""

    holidays: frozenset[date] = field(default_factory=frozenset)
    weekend: tuple[int, ...] = (5, 6)  # Monday=0 ... Sunday=6

    def is_business_day(self, d: date) -> bool:
        return d.weekday() not in self.weekend and d not in self.holidays

    def _step(self, d: date, step: int) -> date:
        # Bounded loop: a calendar with every day closed must fail loudly, not hang.
        for _ in range(366):
            d += timedelta(days=step)
            if self.is_business_day(d):
                return d
        raise ValueError("no business day found within a year; calendar is invalid")

    def adjust(self, d: date, convention: BusinessDayConvention) -> date:
        if convention is BusinessDayConvention.UNADJUSTED or self.is_business_day(d):
            return d
        if convention is BusinessDayConvention.FOLLOWING:
            return self._step(d, +1)
        if convention is BusinessDayConvention.PRECEDING:
            return self._step(d, -1)
        # MODIFIED_FOLLOWING
        following = self._step(d, +1)
        if following.month != d.month:
            return self._step(d, -1)
        return following