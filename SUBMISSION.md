# Problem 1 – High-Precision Bond Pricing Engine

**Candidate Name:** Mohd Bashar
**Institution & Roll Identifier:** VIT Bhopal University | 23BCG10082
**GitHub Repository Link:** <PASTE URL>
**Target Commit Hash:** <PASTE SHA>

## 1. Problem Definition
Price fixed-rate bonds deterministically and fast: term-sheet conventions (day counts, business-day rules, stub periods, end-of-month), cash-flow schedules, price/yield/risk, market data, and price elasticity of demand. "Deterministic" means identical input gives byte-identical output; "high-precision" means exact decimal arithmetic on the audited path. The brief does not define elasticity, so I interpret it as how investor demand reacts to price, and use it to set a quote.

## 2. Solution Approach with use case
1. Enter a bond (dashboard, API or code) and a yield or clean price.
2. Get clean/dirty price, accrued interest, duration, convexity, DV01 and the cash-flow table.
3. Price a portfolio in one batch call, or scan a yield ladder.
4. Fit demand elasticity and get a profit-maximising quote over fair value.

Trade-offs: two engines, exact Decimal (audit reference) and float64 NumPy (speed), tied together by parity tests. Regular coupons are face×rate/frequency (market practice); day counts drive stubs and accrued interest. Unadjusted dates drive price; business-day rules only move payment dates.

## 3. User Interface Design
One self-contained dashboard (no external requests): six ready examples, plain-English summary, price-yield chart with a duration tangent (the gap is convexity), cash-flow table, elasticity panel. FastAPI serves the same engine; bad input returns a 422 with the engine's message.

## 4. System Architecture & Technical Approach
Price P(y) = Σ CF_k·(1+y/m)^(−t_k), where t_k counts coupon periods from settlement. Accrued = current coupon × fraction elapsed; clean = dirty − accrued. Duration and convexity are closed-form derivatives of P; DV01 = ModDur·P·1bp. Price is strictly decreasing in yield, so the yield solver keeps a bracket: Newton steps with bisection fallback, guaranteed to converge.

Elasticity: log-log OLS (E = dlnQ/dlnP), seeded-bootstrap interval, quote P* = c·E/(1+E), refused unless E < −1.

Data structures: frozen dataclasses; Decimal in a private 40-digit context; a padded NumPy matrix where schedules are compiled once and priced many times.

## 5. Invariants, Concurrency & Edge Conditions
Hypothesis properties: price↔yield round trip; price strictly decreasing in yield; par at 100 on coupon dates; pull-to-par; zero-coupon closed form; price increasing in coupon; batch equals Decimal engine; batch independent of order and composition. Output is byte-identical across processes and unaffected by the caller's Decimal context. Compiled arrays are read-only and the engine is stateless, so concurrent requests need no locks.

Edge cases: stubs, 31st/February clamping, holidays, yields from −m to 4000%, tiny/huge face, zero-coupon, invalid dates (clear errors, never NaN or hangs).

Evidence: 639 tests; 370-point independent-oracle grid; QuantLib agreement on 192 cases (30/360 US, 30E/360); deliberately injected bugs, each caught.

## 6. Empirical Benchmarks & Performance Metrics
Environment: Windows 11, AMD64 (16 logical cores), Python 3.14.3, NumPy 2.5.5, single thread. Data: 5,000 synthetic bonds (seed 2026; 1/2/4/12 coupons a year, 1–30 years, all day counts).
- Decimal engine, one bond: p50/p95/p99 = 1.39/6.80/15.41 ms; 415 bonds/s.
- Batch pricing of all 5,000: p50/p95/p99 = 24.1/27.8/29.0 ms; 207,093 bonds/s.
- Schedule compile: 3,857 bonds/s; end-to-end: 3,786 bonds/s.
- 500,000 yield-scenario valuations: 2.32 s.
- Speedup: 499× price-only, 9.1× end-to-end.
- Max relative price error vs Decimal: 1.6e-14.

Synthetic data, one machine: relative evidence, not an SLA.

## 7. Trade-Off Analysis & Scalability Limits
float64 trades ~1e-14 accuracy for speed. Schedule generation, not maths, is the bottleneck (hence 9.1× versus 499×). At 10×: compile time and padding memory (5,000×356 matrix). Remedy: cache compiled schedules, bucket bonds by cash-flow count, multiprocess compilation, stateless API workers behind a load balancer.

Known limits: no long first stubs; the zero curve has no arbitrage check; ACT/360 and ACT/365F accrued uses a ratio of day-count fractions, differing from QuantLib by about 0.5–1% of a coupon; elasticity data is synthetic.

## 8. AI Assistance Audit Log
Tool: Claude (Anthropic), used as the main assistant to generate the implementation, tests and benchmarks under my direction. I chose the problem and approved the plan, required every step to be explained to me, ran all tests, benchmarks and the QuantLib comparison on my machine, and requested the dashboard redesign.

Flawed AI output I caught or confirmed:
1. AI-written tests compared values at 1e-30 while their own arithmetic used Python's default 28-digit Decimal context, so they failed falsely (four times). Fix: compare in a wider context.
2. The AI asserted that clean prices of 0 and 1e30 were unreachable for the solver. Wrong: dirty = clean + accrued makes them reachable. The engine was right; the tests were fixed.
3. The first dashboard truncated instead of rounding (101.936646 vs 101.936647), found by comparing page and CLI.