"""Cash-flow schedule generation.

Method (standard market practice):
  1. Build the *unadjusted* coupon grid backwards from maturity, stepping
     12/frequency months at a time, until we reach or pass the issue date.
  2. If the issue date is not on the grid, the first period is a short stub that
     starts at the issue date.
  3. Regular coupons pay face * rate / frequency. A stub coupon is pro-rated
     with the bond's day-count convention.
  4. Payment dates are the grid dates moved to a business day (accrual dates
     stay unadjusted).
Long first stubs are not supported (documented limitation).
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from bondengine.bond import Bond
from bondengine.daycount import year_fraction


@dataclass(frozen=True)
class CashFlow:
    accrual_start: date
    accrual_end: date      # unadjusted period end
    payment_date: date     # business-day adjusted
    coupon: Decimal
    principal: Decimal     # face at maturity, else 0
    is_stub: bool

    @property
    def amount(self) -> Decimal:
        return self.coupon + self.principal


def add_months(d: date, months: int, anchor_day: int, end_of_month: bool) -> date:
    """Shift ``d`` by whole months, keeping the anchor day (clamped to month length)."""
    total = d.year * 12 + (d.month - 1) + months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    last = calendar.monthrange(year, month)[1]
    return date(year, month, last if end_of_month else min(anchor_day, last))


def _grid(bond: Bond) -> list[date]:
    """Unadjusted period boundaries from accrual start to maturity (ascending)."""
    if bond.frequency == 0:
        return [bond.issue_date, bond.maturity_date]
    step = 12 // bond.frequency
    anchor = bond.maturity_date.day
    dates = [bond.maturity_date]
    k = 1
    while True:
        d = add_months(bond.maturity_date, -k * step, anchor, bond.end_of_month)
        if d <= bond.issue_date:
            break
        dates.append(d)
        k += 1
    dates.append(bond.issue_date)  # accrual start (== grid date when no stub)
    dates.reverse()
    return dates


def generate_cashflows(bond: Bond) -> list[CashFlow]:
    bounds = _grid(bond)
    regular_coupon = (
        bond.face * bond.coupon_rate / Decimal(bond.frequency) if bond.frequency else Decimal(0)
    )
    flows: list[CashFlow] = []
    last_index = len(bounds) - 2
    for i in range(len(bounds) - 1):
        start, end = bounds[i], bounds[i + 1]
        # Is this period shorter than a regular one? Only the first can be.
        is_stub = False
        coupon = regular_coupon
        if bond.frequency and i == 0:
            step = 12 // bond.frequency
            regular_start = add_months(end, -step, bond.maturity_date.day, bond.end_of_month)
            if start != regular_start:
                is_stub = True
                coupon = bond.face * bond.coupon_rate * year_fraction(start, end, bond.day_count)
        flows.append(
            CashFlow(
                accrual_start=start,
                accrual_end=end,
                payment_date=bond.calendar.adjust(end, bond.bdc),
                coupon=coupon,
                principal=bond.face if i == last_index else Decimal(0),
                is_stub=is_stub,
            )
        )
    return flows


def remaining_cashflows(bond: Bond, settlement: date) -> list[CashFlow]:
    """Cash flows paid strictly after ``settlement`` (what a buyer receives)."""
    return [cf for cf in generate_cashflows(bond) if cf.payment_date > settlement]