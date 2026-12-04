"""Reference bond pricing engine (exact Decimal arithmetic).

Math (street convention)
------------------------
Let m = coupons per year, y = annual yield compounded m times a year, and
CF_k the k-th remaining cash flow (per 100 face). Let ``elapsed`` be the
fraction of the current coupon period already passed at settlement, and
w = 1 - elapsed the fraction still to go. The time of cash flow k, measured
in coupon periods, is

    t_k = w + (k - 1),            k = 1, 2, ...

    Dirty price  P(y) = sum_k CF_k * (1 + y/m)^(-t_k)
    Accrued      AI   = coupon_of_current_period * elapsed
    Clean price  = P(y) - AI

Risk measures (derivatives of P with respect to y):
    Modified duration = -P'(y)/P        Convexity = P''(y)/P
    Macaulay duration = ModDur * (1 + y/m)           (in years)
    DV01              = ModDur * P * 0.0001          (price change per 1bp)

Design decisions
----------------
* Cash flows with ``accrual_end > settlement`` are the ones the buyer gets.
  Unadjusted dates drive the maths (as in the street yield formula); business-day
  payment delays do not change the price.
* ``elapsed`` is a ratio, yf(start, settle) / yf(start, end), so it works for any
  day count, including stub periods, and w + elapsed = 1 by construction.
* Zero-coupon bonds use annual compounding with t in years via the day count.
* Every public function runs in its own fixed Decimal context (40 digits,
  round-half-even), so results never depend on the caller's global settings.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext

from bondengine.bond import Bond
from bondengine.daycount import year_fraction
from bondengine.schedule import generate_cashflows

PRICING_CONTEXT = Context(prec=40, rounding=ROUND_HALF_EVEN)
ONE_BP = Decimal("0.0001")
_BISECT_AFTER = 40  # after this many iterations, stop trusting Newton and bisect


@dataclass(frozen=True)
class Risk:
    macaulay_duration: Decimal  # years
    modified_duration: Decimal  # years
    convexity: Decimal
    dv01: Decimal               # price change per 1bp, per 100 face


@dataclass(frozen=True)
class _Leg:
    t: Decimal   # time in coupon periods (years for zero-coupon)
    cf: Decimal  # cash flow per 100 face


def _prepare(bond: Bond, settlement: date) -> tuple[list[_Leg], Decimal, int]:
    """Return (legs, accrued per 100 face, compounding periods per year)."""
    if settlement < bond.issue_date:
        raise ValueError("settlement is before the issue date")
    flows = [cf for cf in generate_cashflows(bond) if cf.accrual_end > settlement]
    if not flows:
        raise ValueError("settlement is on or after maturity: no cash flows remain")
    scale = Decimal(100) / bond.face

    if bond.frequency == 0:
        t = year_fraction(settlement, bond.maturity_date, bond.day_count)
        return [_Leg(t, flows[0].amount * scale)], Decimal(0), 1

    first = flows[0]
    period = year_fraction(first.accrual_start, first.accrual_end, bond.day_count)
    if period == 0:
        raise ValueError("degenerate coupon period under this day-count convention")
    elapsed = year_fraction(first.accrual_start, settlement, bond.day_count) / period
    remaining = Decimal(1) - elapsed
    legs = [_Leg(remaining + k, cf.amount * scale) for k, cf in enumerate(flows)]
    return legs, first.coupon * scale * elapsed, bond.frequency


def prepare_legs(bond: Bond, settlement: date) -> tuple[list[_Leg], Decimal, int]:
    """Public entry to the shared cash-flow timing logic (used by the batch engine).

    Must be called inside ``localcontext(PRICING_CONTEXT)``. Returns
    (legs with time t in coupon periods and cash flow per 100 face, accrued, m).
    """
    return _prepare(bond, settlement)


def _base(yld: Decimal, m: int) -> Decimal:
    base = Decimal(1) + yld / Decimal(m)
    if base <= 0:
        raise ValueError(f"yield {yld} is at or below -{m} (discount base must be positive)")
    return base


def _pv(legs: list[_Leg], m: int, yld: Decimal) -> Decimal:
    base = _base(yld, m)
    return sum((leg.cf * base ** (-leg.t) for leg in legs), Decimal(0))


def accrued_interest(bond: Bond, settlement: date) -> Decimal:
    """Accrued interest per 100 face at ``settlement``."""
    with localcontext(PRICING_CONTEXT):
        return _prepare(bond, settlement)[1]


def dirty_price(bond: Bond, settlement: date, yld: Decimal) -> Decimal:
    """Full price (what the buyer pays) per 100 face."""
    with localcontext(PRICING_CONTEXT):
        legs, _, m = _prepare(bond, settlement)
        return _pv(legs, m, Decimal(yld))


def clean_price(bond: Bond, settlement: date, yld: Decimal) -> Decimal:
    """Quoted price (dirty minus accrued) per 100 face."""
    with localcontext(PRICING_CONTEXT):
        legs, accrued, m = _prepare(bond, settlement)
        return _pv(legs, m, Decimal(yld)) - accrued


def risk_measures(bond: Bond, settlement: date, yld: Decimal) -> Risk:
    """Duration, convexity and DV01 in closed form."""
    with localcontext(PRICING_CONTEXT):
        legs, _, m = _prepare(bond, settlement)
        yld = Decimal(yld)
        base = _base(yld, m)
        dm = Decimal(m)
        pvs = [leg.cf * base ** (-leg.t) for leg in legs]
        price = sum(pvs, Decimal(0))
        mac = sum((pv * leg.t for pv, leg in zip(pvs, legs)), Decimal(0)) / price / dm
        mod = mac / base
        conv = (
            sum((pv * leg.t * (leg.t + 1) for pv, leg in zip(pvs, legs)), Decimal(0))
            / (price * base * base * dm * dm)
        )
        return Risk(mac, mod, conv, mod * price * ONE_BP)


def yield_from_price(
    bond: Bond,
    settlement: date,
    price: Decimal,
    *,
    clean: bool = True,
    tol: Decimal = Decimal("1e-15"),
    max_iter: int = 200,
) -> Decimal:
    """Solve P(y) = price for y.

    P is strictly decreasing in y (all cash flows are positive), so exactly one
    root exists inside any bracket where the sign changes. We keep such a bracket
    at all times and take Newton steps inside it, falling back to bisection when
    Newton leaves the bracket or after ``_BISECT_AFTER`` iterations. This
    guarantees convergence, unlike plain Newton.
    """
    with localcontext(PRICING_CONTEXT):
        legs, accrued, m = _prepare(bond, settlement)
        dm = Decimal(m)
        target = Decimal(price) + (accrued if clean else Decimal(0))
        if target <= 0:
            raise ValueError("price must be positive")

        lo = -dm * Decimal("0.999999")
        hi = Decimal(50)
        if _pv(legs, m, lo) < target:
            raise ValueError("price is above the maximum solvable price")
        if _pv(legs, m, hi) > target:
            raise ValueError("price is below the minimum solvable price")

        y = bond.coupon_rate if bond.coupon_rate > 0 else Decimal("0.05")
        for i in range(max_iter):
            base = _base(y, m)
            val = sum((leg.cf * base ** (-leg.t) for leg in legs), Decimal(0)) - target
            if val == 0:
                return y
            if val > 0:
                lo = y   # price too high -> yield too low
            else:
                hi = y
            deriv = -sum((leg.cf * leg.t / dm * base ** (-leg.t - 1) for leg in legs), Decimal(0))
            y_new = y - val / deriv
            if i >= _BISECT_AFTER or not (lo < y_new < hi):
                y_new = (lo + hi) / 2
            if abs(y_new - y) < tol:
                return y_new
            y = y_new
        raise RuntimeError("yield solver failed to converge")  # unreachable in practice