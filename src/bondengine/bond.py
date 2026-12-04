"""Bond term-sheet model (immutable, validated at construction)."""

from __future__ import annotations

import calendar as _stdcal
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from bondengine.calendars import BusinessDayConvention, Calendar
from bondengine.daycount import DayCount

VALID_FREQUENCIES = (0, 1, 2, 4, 12)  # coupons per year; 0 = zero-coupon


@dataclass(frozen=True)
class Bond:
    """Fixed-rate bullet bond.

    Attributes:
        face: principal repaid at maturity (e.g. Decimal("100")).
        coupon_rate: annual coupon as a decimal (0.05 = 5%).
        frequency: coupons per year (1, 2, 4, 12). 0 means zero-coupon.
        issue_date: dated date; interest starts accruing here.
        maturity_date: final redemption date.
        day_count: convention for accrued interest and stub-period coupons.
        bdc: business-day convention for payment dates.
        calendar: holiday calendar used to adjust payment dates.
        end_of_month: if True, coupon dates stick to month-end (e.g. Feb 28 -> Aug 31).
    """

    face: Decimal
    coupon_rate: Decimal
    frequency: int
    issue_date: date
    maturity_date: date
    day_count: DayCount = DayCount.THIRTY_360_US
    bdc: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    calendar: Calendar = field(default_factory=Calendar)
    end_of_month: bool = False

    def __post_init__(self) -> None:
        if self.face <= 0:
            raise ValueError("face must be positive")
        if self.coupon_rate < 0:
            raise ValueError("coupon_rate must be non-negative")
        if self.frequency not in VALID_FREQUENCIES:
            raise ValueError(f"frequency must be one of {VALID_FREQUENCIES}")
        if self.frequency == 0 and self.coupon_rate != 0:
            raise ValueError("frequency 0 (zero-coupon) requires coupon_rate == 0")
        if self.frequency != 0 and self.coupon_rate == 0:
            raise ValueError("coupon_rate 0 requires frequency 0 (zero-coupon)")
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity_date must be after issue_date")
        m = self.maturity_date
        if self.end_of_month and m.day != _stdcal.monthrange(m.year, m.month)[1]:
            raise ValueError("end_of_month requires maturity_date to be the last day of its month")