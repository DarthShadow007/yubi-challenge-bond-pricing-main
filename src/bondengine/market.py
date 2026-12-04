"""Market-data layer: validated bid/ask quotes and a zero-rate curve.

Everything entering the engine is validated here, so the pricing code can
assume clean inputs. Rates are annual, continuously compounded:

    discount factor  DF(t) = exp(-z(t) * t)

where z(t) is linearly interpolated between curve nodes and held flat outside
the first and last node (flat extrapolation).
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from typing import Iterable

from bondengine.bond import Bond
from bondengine.pricing import PRICING_CONTEXT, accrued_interest
from bondengine.schedule import generate_cashflows


def _dec(x: Decimal | str | int | float) -> Decimal:
    # str() first: Decimal(0.1) would import binary float noise.
    d = x if isinstance(x, Decimal) else Decimal(str(x))
    if not d.is_finite():
        raise ValueError(f"non-finite value: {x}")
    return d


@dataclass(frozen=True)
class Quote:
    """Clean-price bid/ask quote per 100 face."""

    bid: Decimal
    ask: Decimal

    def __post_init__(self) -> None:
        for name in ("bid", "ask"):
            v = getattr(self, name)
            if not isinstance(v, Decimal) or not v.is_finite() or v <= 0:
                raise ValueError(f"{name} must be a positive finite Decimal")
        if self.bid > self.ask:
            raise ValueError("crossed quote: bid is above ask")

    @property
    def mid(self) -> Decimal:
        return (self.bid + self.ask) / 2

    @property
    def spread(self) -> Decimal:
        return self.ask - self.bid


@dataclass(frozen=True)
class ZeroCurve:
    tenors: tuple[Decimal, ...]  # years, strictly increasing, > 0
    rates: tuple[Decimal, ...]   # continuously compounded annual zero rates

    def __post_init__(self) -> None:
        if not self.tenors or len(self.tenors) != len(self.rates):
            raise ValueError("curve needs at least one node and equal numbers of tenors and rates")
        if any(not t.is_finite() or t <= 0 for t in self.tenors):
            raise ValueError("tenors must be positive and finite")
        if any(b <= a for a, b in zip(self.tenors, self.tenors[1:])):
            raise ValueError("tenors must be strictly increasing")
        if any(not r.is_finite() or r <= -1 or r > 10 for r in self.rates):
            raise ValueError("rates must be finite and within (-100%, 1000%]")

    @classmethod
    def from_pairs(cls, pairs: Iterable[tuple[object, object]]) -> "ZeroCurve":
        items = [(_dec(t), _dec(r)) for t, r in pairs]  # type: ignore[arg-type]
        return cls(tuple(t for t, _ in items), tuple(r for _, r in items))

    def zero_rate(self, t: Decimal) -> Decimal:
        t = _dec(t)
        if t <= self.tenors[0]:
            return self.rates[0]
        if t >= self.tenors[-1]:
            return self.rates[-1]
        i = bisect_right(self.tenors, t)
        t0, t1, r0, r1 = self.tenors[i - 1], self.tenors[i], self.rates[i - 1], self.rates[i]
        return r0 + (r1 - r0) * (t - t0) / (t1 - t0)

    def discount_factor(self, t: Decimal) -> Decimal:
        t = _dec(t)
        if t < 0:
            raise ValueError("time must be non-negative")
        with localcontext(PRICING_CONTEXT):
            return (-self.zero_rate(t) * t).exp()

    def shifted(self, bp: Decimal | int | str) -> "ZeroCurve":
        """Parallel shift of every zero rate by ``bp`` basis points."""
        d = _dec(bp) / 10000
        return ZeroCurve(self.tenors, tuple(r + d for r in self.rates))


def curve_prices(bond: Bond, settlement: date, curve: ZeroCurve) -> tuple[Decimal, Decimal]:
    """(dirty, clean) price per 100 face, discounting each cash flow on the curve.

    Time to each flow is ACT/365F from settlement to its (adjusted) payment date.
    """
    with localcontext(PRICING_CONTEXT):
        accrued = accrued_interest(bond, settlement)  # also validates the settlement date
        flows = [cf for cf in generate_cashflows(bond) if cf.accrual_end > settlement]
        scale = Decimal(100) / bond.face
        dirty = sum(
            (
                cf.amount * scale
                * curve.discount_factor(Decimal(max(0, (cf.payment_date - settlement).days)) / 365)
                for cf in flows
            ),
            Decimal(0),
        )
        return dirty, dirty - accrued