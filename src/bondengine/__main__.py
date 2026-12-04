"""End-to-end sample run: cash flows, pricing, risk and yield round-trip."""

import time
from datetime import date
from decimal import Decimal

import numpy as np

from bondengine import __version__
from bondengine.batch import compile_bonds, dirty_prices
from bondengine.bond import Bond
from bondengine.elasticity import classify, fit_constant_elasticity, optimal_quote
from bondengine.market import curve_prices
from bondengine.pricing import (
    accrued_interest,
    clean_price,
    dirty_price,
    risk_measures,
    yield_from_price,
)
from bondengine.sample_data import random_bonds, sample_curve, synthetic_demand
from bondengine.schedule import generate_cashflows


def main() -> None:
    print(f"bondengine v{__version__}")
    bond = Bond(
        face=Decimal("100"),
        coupon_rate=Decimal("0.05"),
        frequency=2,
        issue_date=date(2025, 9, 1),
        maturity_date=date(2030, 6, 15),
    )
    print("Sample bond: 5% semi-annual, 30/360 US, issued 2025-09-01, matures 2030-06-15\n")
    print(f"{'accrual start':<14}{'accrual end':<13}{'pay date':<12}{'coupon':>10}{'principal':>11}  stub")
    for cf in generate_cashflows(bond):
        print(
            f"{cf.accrual_start!s:<14}{cf.accrual_end!s:<13}{cf.payment_date!s:<12}"
            f"{cf.coupon:>10.4f}{cf.principal:>11.2f}  {'yes' if cf.is_stub else ''}"
        )

    settle, ytm = date(2026, 2, 20), Decimal("0.045")
    clean = clean_price(bond, settle, ytm)
    r = risk_measures(bond, settle, ytm)
    print(f"\nPricing on {settle} at a 4.50% yield (per 100 face):")
    print(f"  dirty price      {dirty_price(bond, settle, ytm):>12.6f}")
    print(f"  accrued interest {accrued_interest(bond, settle):>12.6f}")
    print(f"  clean price      {clean:>12.6f}")
    print(f"  modified duration{r.modified_duration:>12.6f} yrs   convexity {r.convexity:.4f}   DV01 {r.dv01:.6f}")
    print(f"  yield solved back from clean price: {yield_from_price(bond, settle, clean):.12f}")

    # Market data -> fair price -> demand elasticity -> optimal quote (SYNTHETIC data)
    _, fair = curve_prices(bond, settle, sample_curve())
    fit = fit_constant_elasticity(synthetic_demand())
    quote = optimal_quote(bond, settle, fair, fit)
    print("\nSynthetic market data (zero curve + 60 simulated investor orders):")
    print(f"  fair clean price off the zero curve   {fair:>10.4f}")
    print(f"  demand elasticity (bootstrap 95% CI)  {fit.elasticity:>10.2f}  [{fit.ci_low:.2f}, {fit.ci_high:.2f}]  -> {classify(fit.elasticity)}")
    print(f"  profit-maximising quote               {quote.price:>10.4f}  (markup {quote.markup:.4f}, buyer yield {quote.buyer_yield:.4%})")

    # Batch engine on a synthetic portfolio, checked against the exact Decimal engine
    bonds, settles, yields = random_bonds(2000)
    yf = np.array([float(y) for y in yields])
    t0 = time.perf_counter()
    batch = compile_bonds(bonds, settles)
    t1 = time.perf_counter()
    prices = dirty_prices(batch, yf)
    t2 = time.perf_counter()
    worst = max(
        abs(prices[i] - float(dirty_price(bonds[i], settles[i], yields[i]))) / prices[i]
        for i in range(100)
    )
    print(f"\nBatch engine, {len(bonds)} synthetic bonds: compile {t1 - t0:.2f}s, price {1000 * (t2 - t1):.1f} ms")
    print(f"  max relative difference vs exact Decimal engine (100 bonds): {worst:.1e}")
    print("  full benchmark: python -m bondengine.bench")


if __name__ == "__main__":
    main()