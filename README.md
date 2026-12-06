# bondengine: High-Precision Bond Pricing Engine

Yubi Engineering Campus Challenge, **Problem 1**.
Candidate: Mohd Bashar | VIT Bhopal University | 23BCG10082

A deterministic, high-throughput pricing engine for fixed-rate bonds: day-count conventions, business-day rules, stub periods, cash-flow schedules, price / yield / accrued interest, duration, convexity, DV01, market-data input (bid/ask quotes, zero curve) and price elasticity of demand. It ships with an HTTP API and a one-page dashboard.

## Run it (one command)

**Docker (any OS):**
```
docker build -t bondengine .
docker run --rm bondengine
```
Or as a single command on Linux/macOS with make: `make docker-run`.

**Linux / macOS with make:**
```
make run
```

**Windows PowerShell (no make needed):**
```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
$env:PYTHONPATH="src"
.venv\Scripts\python -m bondengine
```
(On Linux/macOS replace the last two lines with `PYTHONPATH=src .venv/bin/python -m bondengine`.)

The run prints, end to end and in a few seconds: a cash-flow schedule, pricing and risk for a sample bond, a price-to-yield round trip, pricing off a zero curve, an elasticity fit with an optimal quote (synthetic data), and a 2,000-bond batch run checked against the exact engine.

## Tests
```
make test                                   # Linux/macOS
.venv\Scripts\python -m pytest              # Windows (after $env:PYTHONPATH="src")
docker run --rm bondengine python -m pytest # inside the container
```
The QuantLib comparison (`tests/test_quantlib_parity.py`) needs the optional, test-only QuantLib package, so a plain run reports `1 skipped` by design. To run it locally: `pip install -r requirements-parity.txt`. The GitHub Actions workflow (`.github/workflows/ci.yml`) runs the full suite with QuantLib installed on every push and fails if anything is skipped.

## Dashboard and API
```
PYTHONPATH=src python -m uvicorn bondengine.api:app --port 8000
```
- Dashboard: http://127.0.0.1:8000/ (six ready-made examples, plain-English results, price-yield chart, elasticity demo)
- Interactive API docs: http://127.0.0.1:8000/docs
- In Docker: `docker run --rm -p 8000:8000 bondengine python -m uvicorn bondengine.api:app --host 0.0.0.0 --port 8000`

| Endpoint | Purpose |
|---|---|
| `POST /price` | price from a yield, or yield from a clean price, plus duration/convexity/DV01 (exact Decimal engine) |
| `POST /cashflows` | the schedule |
| `POST /scenario` | one bond at many yields (price-yield curve) |
| `POST /batch/price` | up to 20,000 bonds in one call (vectorised engine) |
| `POST /elasticity/fit` | demand elasticity fit, optional optimal quote |
| `GET /demo/elasticity` | end-to-end demo on synthetic data |

## Benchmarks
```
python -m bondengine.bench          # full run, writes benchmarks/results.md
python -m bondengine.bench --quick  # a few seconds
```
The report records latency percentiles, throughput, speedups, parity error and the exact environment it ran on.

## Execution flow
```
Bond (validated term sheet)
   |
   v
schedule.generate_cashflows --> coupon grid built backwards from maturity, stubs, month-ends,
   |                            business-day adjusted payment dates
   v
pricing.prepare_legs --> (time t_k in coupon periods, cash flow, accrued interest)
   |
   +--> EXACT PATH  pricing.py: Decimal (40 digits), dirty/clean/accrued, risk, bracketed-Newton yield solver
   |
   +--> FAST PATH   batch.py: compile once into a padded NumPy matrix, then price / risk / solve whole portfolios
   |
   +--> both paths are tied together by parity tests

market.py (quotes, zero curve) --> fair price --> elasticity.py --> optimal quote
api.py (FastAPI) + static/index.html (dashboard) sit on top of both engines
```

## Layout
```
src/bondengine/
  daycount.py     30/360 US, 30E/360, ACT/360, ACT/365F, ACT/ACT ISDA (exact Decimal)
  calendars.py    business-day calendars and adjustment rules
  bond.py         immutable, validated bond term sheet
  schedule.py     cash-flow schedule generation
  pricing.py      exact reference engine: price, accrued, risk, yield solver
  market.py       bid/ask quotes, zero curve, pricing off a curve
  elasticity.py   demand elasticity (log-log fit, seeded bootstrap) and optimal quote
  batch.py        vectorised NumPy engine
  bench.py        benchmark and report generator
  api.py          HTTP service
  static/         single-file dashboard
  sample_data.py  seeded SYNTHETIC data used by the demo, benchmark and tests
tests/            unit, edge-case, property-based (Hypothesis), oracle, adversarial, determinism, API tests
benchmarks/       generated results
SUBMISSION.md     technical write-up
```

## Design decisions in brief
- **Two engines on purpose.** Decimal for audit-grade single prices; NumPy float64 for speed. Both share the same schedule and timing code, so parity tests isolate pure numerical evaluation.
- **Deterministic.** Same input gives byte-identical output, across processes and regardless of the caller's Decimal settings. Seeds are fixed everywhere randomness appears.
- **Guaranteed yield solver.** Price falls strictly as yield rises, so a bracket always exists; Newton steps are used inside it with bisection as the fallback.
- **Errors are explained, not hidden.** Invalid input raises a clear `ValueError` (HTTP 422 in the API). No NaNs, no hangs.
- **Every dependency pinned**, including transitive ones; Docker base image pinned.

## Known limitations
- Long first coupon periods (long stubs) are not supported.
- The zero curve does not check for arbitrage (negative forward rates).
- Accrued interest for ACT/360 and ACT/365F is computed as coupon x (elapsed day-count fraction / period day-count fraction). Some systems (e.g. QuantLib) use rate x days / basis instead, which differs by roughly 0.5-1% of a coupon. QuantLib agreement is tested for 30/360 US and 30E/360.
- "Price elasticity of demand" is not defined in the brief. This project interprets it as how investor demand responds to price, estimated here on **synthetic** data.
- Benchmarks are synthetic, single-machine, single-process.

## AI assistance
This project was built with some help from Claude (Anthropic), which optimised the code and generated some of the scripts, ran tests and benchmarks under my direction. The audit log is in `SUBMISSION.md` (section 8).