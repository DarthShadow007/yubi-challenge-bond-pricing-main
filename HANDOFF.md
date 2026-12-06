# HANDOFF.md — Yubi Engineering Campus Challenge

> **If you are a new AI agent reading this: read this whole file first, then continue from the first unchecked item in the checklist.**

## 0. Instructions to the AI agent (READ FIRST)
1. The user is **Mohd Bashar** (final-year B.Tech CSE, VIT Bhopal, Reg. 23BCG10082). He communicates casually and directly, wants honest assessments, and prefers **targeted fixes over full rewrites**. When code changes, give him only the changed file(s) (full content or exact paste-able snippet), not a re-zip of the whole project.
2. He must **defend this project live** with Yubi platform engineers. So **while building, explain each step in plain language**: what we are doing, why, and the trade-off. Add a short "Explain it like a demo" note after each milestone (see section 6).
3. **Update this file every time a checklist item is completed**: tick the box, update "Current state", add decisions to the log, and list changed files. Give him the updated file after each milestone.
4. Never hardcode results or lookup tables (disqualification risk). Pin every dependency. Keep the one-command run under 3 minutes.
5b. **AI-use honesty (decided 2026-12-05):** Yubi's section 8 is a MANDATORY, truthful disclosure. The user once asked for the log to make it look like he created everything himself with only one or two mentions of AI. The agent declined and offered instead to frame, truthfully, his real contributions (choosing the problem, approving the plan, running every test/benchmark/QuantLib check on his machine, giving UI feedback). Any future agent must keep the audit log accurate and must not rewrite it to hide or minimise AI authorship; it should also help him prepare to explain the code, since the live defense is 20% of the score.
5. Keep a running **AI Audit Log** (section 7). Yubi requires at least one real case where AI produced flawed logic and how it was diagnosed and fixed. Record real bugs as they happen; do not invent them.

## 1. The challenge (summary)
- Yubi (fintech) campus challenge. Pick ONE of 5 systems problems, build it in a GitHub repo, defend it live.
- **Deadline:** email says Google Form submit by **Sun 6 Dec 2026, 2:00 PM**; PDF says **5:00 PM IST**. Conflict, so **treat 2:00 PM as the real deadline** and confirm with the campus coordinator. Freeze commits at the deadline.
- Submit: full name + roll no, problem number/title, public GitHub URL, frozen commit SHA (form link is in the email: https://forms.gle/AP76f8NLWVNmRV6F9).
- Eligibility: UG CGPA > 7.

### Required repo layout
```
yubi-challenge-/
├── README.md        # architecture flow + ONE run command (make run / docker run), finishes < 3 min
├── SUBMISSION.md    # max 800 words, fixed 8-section template (below)
├── Dockerfile       # or pinned lockfile
├── src/             # modular code
└── tests/           # unit + edge-case + invariant tests
```
### Mandates
One-command run (<3 min, sample data) · strict dependency pinning · invariant tests as proof · no hardcoding (tested on unseen data/stress) · freeze after deadline.

### SUBMISSION.md template (≤ 800 words)
Header: Problem number & title · Candidate name · College | Roll no · Repo URL · Commit SHA (7–40 chars)
1 Problem Definition · 2 Solution Approach with use case (+ trade-offs) · 3 UI design (if applicable) · 4 Architecture & math formulation · 5 Invariants, concurrency, edge cases · 6 Benchmarks (state environment + assumptions) · 7 Trade-offs & 10× scale bottlenecks · 8 AI Assistance Audit Log (tools used + ≥1 real flawed-AI-output case)

### Scoring
Correctness & invariants 35% · Engineering rigor/tests/reproducibility 25% · Performance & quantitative depth 20% · Live technical defense 20%

## 2. Chosen problem
**Problem 1 — High-Precision Bond Pricing Engine** (deterministic, high-throughput; market data, term-sheet conventions, day-count fractions, cash-flow schedules, price elasticity of demand).
_Status: CONFIRMED by user on 2026-12-04 (Python)._

**Planned differentiators (why it should stand out):**
- Exact decimal math in the reference path + vectorized NumPy batch path, proven numerically identical within a stated tolerance.
- Parity tests against an independent library (QuantLib) on a grid of bonds, so correctness is proven, not claimed.
- Property-based tests (Hypothesis): price↔yield round-trip, pull-to-par, price monotonic in yield, zero-coupon identity.
- A real **price elasticity of demand** module (most people will skip it though it is in the problem text).
- Honest benchmark table (p50/p95/p99 latency, bonds/sec) with stated hardware.
- Small FastAPI service + simple dashboard for the UI section.

## 3. Tech stack (decide and PIN versions at Phase 0)
Python 3.12 · NumPy · Hypothesis + pytest · FastAPI + Uvicorn · (QuantLib for test-only parity) · Docker · Makefile. **Pinned (Phase 0):** Python 3.12 · numpy==2.5.5 · pytest==9.2.0 · hypothesis==6.170.28 (+ transitive pins in requirements.txt). **Phase 6 added (pinned in requirements.txt, lines in requirements-additions-phase6.txt):** fastapi==0.165.1, starlette==1.10.0, uvicorn==0.55.0, pydantic==2.14.4, pydantic_core==2.50.5, httpx==0.29.0 (+ transitive pins). QuantLib is test-only (requirements-parity.txt). Docker base image: python:3.12.7-slim-bookworm.

## 4. CHECKLIST
Tick items as done. Never skip the handoff update.

### Phase 0 — Setup
- [x] Confirm problem choice with user
- [x] Create repo `yubi-challenge-bond-pricing`, skeleton (README, SUBMISSION, Dockerfile, src, tests, Makefile)
- [x] Pin Python + dependency versions (lockfile / requirements with `==`)
- [x] `make test` and `make run` stubs working (verified in a clean venv; Docker build NOT yet tested, no Docker in build sandbox, verify on user's machine)
- [x] **HANDOFF UPDATE #0**

### Phase 1 — Domain core (dates & cash flows)
- [x] Day-count conventions: 30/360 (US), 30E/360, ACT/360, ACT/365F, ACT/ACT (ISDA)
- [x] Business-day adjustment + holiday calendar abstraction
- [x] Bond term-sheet model (face, coupon, frequency, maturity, day-count, convention)
- [x] Cash-flow schedule generator (incl. stub periods, end-of-month edge cases)
- [x] Unit tests for each convention (known textbook values)
- [x] **HANDOFF UPDATE #1**

### Phase 2 — Pricing math
- [x] Price from yield (clean & dirty), accrued interest
- [x] YTM solver (Newton + bisection fallback, guaranteed convergence)
- [x] Macaulay/modified duration, convexity, DV01
- [x] Zero / negative yield, last coupon period, settlement-on-coupon-date edge cases
- [x] **HANDOFF UPDATE #2**

### Phase 3 — Market data & elasticity
- [x] Market data input layer (yield curve / quotes, validated)
- [x] Price elasticity of demand module (define model, formula, assumptions)
- [x] Tests for the module
- [x] **HANDOFF UPDATE #3**

### Phase 4 — Throughput
- [x] Vectorized batch pricer (NumPy)
- [x] Parity test: batch vs scalar reference
- [x] Benchmark script → results table (p50/p95/p99, bonds/sec, hardware noted)
- [x] **HANDOFF UPDATE #4**

### Phase 5 — Proof (invariants)
- [x] Hypothesis property tests (round-trip, monotonicity, pull-to-par, par-bond identity, zero-coupon identity, coupon monotonicity, batch parity, batch order-independence) -> tests/test_invariants.py, IDs I1-I8
- [x] Independent-oracle parity grid (always runs, no external library; 370 grid points, all 5 day counts) -> tests/test_oracle_parity.py
- [x] QuantLib parity grid test (tests/test_quantlib_parity.py): RAN on the user's machine 2026-12-05 with QuantLib==1.44 (win_amd64 wheel, works on Python 3.14); every case passed (30/360 US + 30E/360, 192 grid cases). Pinned in requirements-parity.txt (NOT in requirements.txt, so the Docker build never depends on it). Skipped automatically when QuantLib is absent.
- [x] Adversarial / out-of-sample tests -> tests/test_adversarial.py (weird calendars, extreme yields, tiny/huge notionals)
- [x] Determinism test (same input → byte-identical output; in-process, hostile Decimal context, separate processes with different PYTHONHASHSEED) -> tests/test_determinism.py
- [x] **HANDOFF UPDATE #5** (all Phase 5 items complete)

### Phase 6 — Service & UI
- [x] FastAPI endpoints (price, yield, risk, batch) -> src/bondengine/api.py: /health, /cashflows, /price (yield->price or price->yield + risk), /scenario, /batch/price, /elasticity/fit, /demo/elasticity, /docs
- [x] Simple dashboard (input a bond → price, cash-flow table, risk numbers) -> src/bondengine/static/index.html at `/` (also price-yield chart and elasticity demo)
- [x] **HANDOFF UPDATE #6** (built and tested in the SANDBOX; the user must still run it on his machine, see Next action)

### Phase 7 — Reproducibility
- [x] Dockerfile builds clean from scratch -> VERIFIED 2026-12-05 by GitHub Actions run CI #1 (commit 1493d1a, pushed by DarthShadow007, GREEN). The workflow runs `docker build --no-cache`, so a green run proves a from-scratch build on a clean Linux machine. Repo: https://github.com/DarthShadow007/yubi-challenge-bond-pricing-main
  - Phase 7 pre-check by the agent (2026-12-05, SANDBOX, no Docker available there, so this does NOT tick the box): rebuilt the exact file set the Dockerfile copies (requirements.txt, src, tests, pyproject.toml only) in a clean Python 3.12 venv: all pins install, `pip check` clean, no unpinned lines, `python -m bondengine` takes 0.6 s, 181 tests pass (sandbox subset). Still needed: a REAL Docker build, via the GitHub Actions workflow (.github/workflows/ci.yml) and/or Docker Desktop, plus a fresh-clone test on the user's PC. Plan agreed with the user: do Phase 7 step by step, beginner level, update this file after each step.
- [x] `make run` / `docker run` runs end-to-end on sample data in < 3 min (timed) -> VERIFIED by the same green run: the whole workflow (build + run + full pytest inside the container) took 50 s, and the run step asserts `elapsed < 180` (exact `docker run took Ns` line can be read in the run log).
- [x] Fresh-clone test -> PASSED 2026-12-05 on the user's PC: `git clone` of the public repo into C:\Users\Mohd Bashar\Downloads\fresh-test, fresh venv, `pip install -r requirements.txt`, `python -m bondengine` printed the full demo (schedule, pricing 101.936647 clean, elasticity -58.44, batch parity 6.6e-15), `python -m pytest` = 640 passed, 1 skipped, 2 warnings in 25 s. The 1 skip is tests/test_quantlib_parity.py (QuantLib is optional and test-only; skipped by design when absent). The 2 warnings are third-party deprecations from fastapi/starlette.
- [x] **HANDOFF UPDATE #7** (Phase 7 complete). Follow-up the same evening: added CI job `quantlib-parity` (Python 3.12 + requirements-parity.txt, QuantLib 1.44 abi3 wheel verified to install on Linux/3.12) that fails if ANY test is skipped, so the 1 skip is explained and the QuantLib agreement is proven on every push; README updated to say so. Moved this file to docs/HANDOFF.md (root copy removed).

### Phase 8 — Documents
- [x] README (architecture flow + run command) -> README.md drafted 2026-12-05
- [x] SUBMISSION.md ≤ 800 words (count it), all 8 sections, real numbers -> drafted, 774 words by `wc -w` (strict). Benchmark numbers are the user's real 2026-12-05 run. STILL TO DO by the user: paste repo URL and commit SHA; update the test count to the final run (his last run: 639 passed, 1 skipped; +1 new dashboard test = 640); re-run `python -m bondengine.bench` before the freeze and update section 6 if the numbers changed.
- [x] AI Audit Log with a genuine bug story -> SUBMISSION.md section 8 (honest: tool disclosed, user's real role, 3 genuine AI flaws)
- [x] **HANDOFF UPDATE #8**

### Phase 9 — Freeze & submit (target: done by Sun 6 Dec, 12:00 PM)
- [ ] Final test run green, Docker build green
- [ ] SHA procedure (a file cannot contain its own commit hash): commit all code, record that SHA (`git rev-parse HEAD`), paste it into SUBMISSION.md as the target hash, commit again (docs-only change). In the Google Form submit the FINAL SHA (the commit that contains SUBMISSION.md) and add one line in SUBMISSION.md: `Code frozen at <first SHA>; only this line differs in the final commit.`
- [ ] Submit Google Form + message campus coordinator
- [ ] No pushes after deadline
- [ ] Demo prep: read section 6, rehearse the 10 likely questions

### Suggested timeline
- **Fri 4 Dec:** Phases 0–3
- **Sat 5 Dec:** Phases 4–7
- **Sun 6 Dec morning:** Phases 8–9, submit by noon

## 5. Current state (update every milestone)
- User's machine: Windows + PowerShell, Python 3.14.3, no `make`. Use PowerShell commands (`.venv\Scripts\python -m pytest` with `$env:PYTHONPATH="src"`), not Makefile targets. Docker target is Python 3.12. Docker build still UNTESTED.
- requirements.txt also needs `colorama==0.4.6; sys_platform == "win32"`; pyproject `requires-python = ">=3.12"`.
- Last completed milestone: **Phase 7 (Docker, CI, fresh clone) COMPLETE** (2026-12-05; user confirmed run #3: docker 37 s + quantlib-parity 23 s both green; quantlib-parity log says `832 passed, 2 warnings in 10.73s`, 0 skipped): GitHub Actions CI #1 (1493d1a, 50 s), #2 (052c7ba, 39 s) and #3 (b2eefdd, 39 s) all GREEN; #3 is the first run with both jobs (docker + quantlib-parity). Repo is public: https://github.com/DarthShadow007/yubi-challenge-bond-pricing-main . Earlier milestone: **Phase 6 (service + dashboard)**, built and verified in the sandbox only: 180 tests passed there (sandbox has Phases 1-4 + 38 API tests; the user's machine has more), 5 deliberate API bugs caught, live uvicorn smoke test OK, and the real dashboard page driven in jsdom (cards, 10 cash-flow rows, 41-point chart, error path, price-mode, elasticity demo all correct). NOT yet run on the user's machine or in a real browser.
- Phase 5 (previous milestone, fully complete): Real results on the user's machine (Windows, Python 3.14.3): full suite `597 passed, 1 skipped` (the skip is the QuantLib file when QuantLib is not installed); after `pip install QuantLib` (1.44) `tests/test_quantlib_parity.py` passes in full. Phase 5 added 5 test files: test_invariants (I1-I8), test_oracle_parity (370 grid points), test_adversarial (76), test_determinism (3), test_quantlib_parity (192). Mutation checks (5 deliberate engine bugs) were each caught.
- Phase 5 incident (fixed): `src/bondengine/pricing.py` had been overwritten with a copy of `bench.py` (circular import: pricing imported batch, batch imported pricing). Restored from git, `_prepare` made public as `prepare_legs` (alias `_prepare` kept). If `python -m bondengine` ever shows a circular import again, check that pricing.py starts with the 'Reference bond pricing engine' docstring.
- Files added in Phase 1: src/bondengine/{daycount,calendars,bond,schedule}.py, tests/test_{daycount,calendars,schedule}.py
- Files added in Phase 2: src/bondengine/pricing.py, tests/test_pricing.py; __main__.py now also prints pricing, risk and a yield round-trip
- Files added in Phase 3: src/bondengine/{market,elasticity,sample_data}.py, tests/test_{market,elasticity}.py; __main__.py now also shows curve pricing, elasticity fit and optimal quote (SYNTHETIC data)
- Files added/changed in Phase 4: NEW src/bondengine/{batch,bench}.py, tests/test_{batch,bench}.py; CHANGED pricing.py (added public prepare_legs), sample_data.py (added random_bonds), __main__.py (batch demo), Makefile (bench target)
- BENCHMARK NUMBERS: these are the user's REAL numbers from his own machine (screenshot of `python -m bondengine.bench`, 2026-12-05): Windows 11, AMD64 Family 25 Model 116 (16 logical cores), Python 3.14.3 / NumPy 2.5.5, single-threaded, 5000 synthetic bonds (seed 2026), padded shape 5000 x 356. Latency: Decimal reference ONE bond p50 1.389 ms / p95 6.802 / p99 15.406; batch price-only WHOLE batch of 5000 p50 24.144 ms / p95 27.761 / p99 28.958. Throughput: reference 415 bonds/s; batch compile 3,857/s; batch price-only 207,093/s; end-to-end 3,786/s; scenario grid 5000 bonds x 100 yields = 500,000 valuations in 2321.3 ms (215,398/s); batch yield solver 4,036/s. Speedup 499x price-only, 9.1x end-to-end. Max relative price error batch vs exact Decimal (first 400 bonds) 1.56e-14; max absolute yield round-trip error 1.01e-13. Re-run `benchmarks/results.md` right before the freeze and paste THOSE numbers if they differ. The old sandbox numbers (720 bonds/s etc.) must NOT be quoted.
- Next action: PHASE 9 (freeze and submit), tonight. (1) User opens CI #3 and confirms both jobs are green. (2) User downloads the repo as a ZIP (Code > Download ZIP) and shares it so the agent can run the final criteria audit against Yubi's PDF (structure, pins, word count, benchmark numbers vs benchmarks/results.md, clean-room run with only the Dockerfile's files). (3) Fix anything found. (4) SHA procedure: SUBMISSION.md already names code commit b2eefdd (docs-only commits after it); the Google Form gets the FINAL commit SHA (`git rev-parse HEAD` after the last push); if ANY code file changes, update the SHA in SUBMISSION.md. (5) Submit the Google Form https://forms.gle/AP76f8NLWVNmRV6F9 and message the campus coordinator (name, roll no, problem 1 title, repo URL, SHA). Deadline: email says Sun 6 Dec 2:00 PM (PDF says 5:00 PM IST): treat 2:00 PM as real. (6) No pushes after submitting.
- QuantLib (test-only): `requirements-parity.txt` = `-r requirements.txt` + `QuantLib==1.44`. To re-run: `.venv\Scripts\pip install -r requirements-parity.txt` then `.venv\Scripts\python -m pytest tests/test_quantlib_parity.py -o addopts="" -rs`. NOTE: pyproject already sets `addopts = "-q"`; passing another `-q` hides the summary line, use `-o addopts=""` to see counts.
- Files added in Phase 6: src/bondengine/api.py, src/bondengine/static/index.html, tests/test_api.py, .dockerignore, .github/workflows/ci.yml, requirements-additions-phase6.txt (append to requirements.txt, then it can be deleted). API limits: 20,000 bonds per batch call, 500 yields per scenario, 10,000 elasticity observations. No auth or rate limiting (out of scope for the challenge; mention under 10x scale).
- Files added in Phase 5: requirements-parity.txt, tests/test_invariants.py, tests/test_oracle_parity.py, tests/test_quantlib_parity.py, tests/test_adversarial.py, tests/test_determinism.py; CHANGED src/bondengine/pricing.py (restored, prepare_legs public)
- Pricing API (all prices per 100 face, Decimal): dirty_price/clean_price/accrued_interest(bond, settlement[, yld]), risk_measures -> Risk(macaulay, modified, convexity, dv01), yield_from_price(bond, settlement, price, clean=True)
- Phase 3 API: Quote(bid,ask); ZeroCurve.from_pairs([(tenor_years, cont_zero_rate)]) with .zero_rate/.discount_factor/.shifted(bp); curve_prices(bond, settle, curve)->(dirty, clean); fit_constant_elasticity(obs)->ElasticityFit(elasticity signed E, CI via seeded bootstrap); optimal_price(c, E)=c*E/(1+E) needs E<-1; optimal_quote(bond, settle, fair_clean, fit); yield_elasticity(E, modDur, y)
- Phase 4 API: compile_bonds(bonds, settlements)->CompiledBatch (read-only padded arrays); dirty_prices/clean_prices(batch, yields (N,) or (N,S)); risk_measures_batch; yields_from_prices(batch, prices, clean=True). Batch reuses the reference timing logic (pricing.prepare_legs) so parity isolates numerical evaluation.
- Known limitations: ACCRUED INTEREST FOR ACT/360 AND ACT/365F differs from the textbook definition (rate * actual days / 360 or 365). Here accrued = regular coupon * (day-count fraction elapsed / day-count fraction of the period), so accrued reaches exactly one full coupon at the end of every period and works for stubs and any day count; QuantLib/Bloomberg-style ACT/365F accrues rate*days/365, which differs by roughly 0.5-1% of a coupon. That is why the QuantLib grid (which PASSES) is restricted to 30/360 US and 30E/360, where both definitions coincide; the ACT conventions are checked against the independent oracle instead. Be ready to defend this (decision #5) and to switch if asked; batch is float64 (parity ~1e-14 vs Decimal); compile (Decimal schedule generation) is the end-to-end bottleneck; padding to longest bond wastes work (bucket by length at scale); ZeroCurve does not check for arbitrage (negative forward rates from a sharply inverted curve are accepted); elasticity model is constant-elasticity (log-log) and assumes the observed (price, quantity) pairs are demand points, not confounded by supply/time effects; "price elasticity of demand" is OUR interpretation of the brief and must be stated as such in SUBMISSION.md; long first stubs unsupported; regular coupons = face*rate/freq (day count only used for stubs and accrued interest); no real holiday calendars shipped (Calendar takes a holiday set)
- Known issues / open questions: deadline conflict (2 PM vs 5 PM); tournament/exchange API not relevant to Problem 1

## 6. Demo notes: "explain it like a demo" (append one entry per milestone)
_Format: **What we built** (1–2 lines) · **Why this way** · **Trade-off** · **Likely question + short answer**_

**Milestone 0: repo skeleton**
- *What we built:* the required Yubi repo layout, with pinned dependencies, a Makefile (`make run`, `make test`), a Dockerfile, and passing smoke tests.
- *Why this way:* Yubi disqualifies unpinned or non-reproducible builds, so reproducibility was set up first. Packages live in `src/bondengine/` so tests import the real package, not loose scripts.
- *Trade-off:* the Dockerfile pins an exact Python image tag for reproducibility instead of using `latest`, so it needs manual bumps later.
- *Likely question:* "How do you guarantee reproducible builds?" Answer: every dependency, including transitive ones, is pinned with `==`, the Docker base image tag is pinned, and `make run` creates a fresh venv from `requirements.txt`.

**Milestone 1: dates and cash flows**
- *What we built:* five day-count conventions (exact Decimal), business-day calendars with 4 adjustment rules, a validated immutable `Bond` term sheet, and a schedule generator that builds coupon dates backwards from maturity, handles short first stubs, end-of-month and day-31 clamping, and zero-coupon bonds.
- *Why this way:* every price is just discounted cash flows, so if dates or coupons are wrong everything downstream is wrong. Decimal avoids binary float error, which is what makes the engine deterministic. Coupon dates are built backwards from maturity because that is how the market defines the grid.
- *Trade-off:* Decimal is slower than float; the Phase 4 vectorized NumPy path will be the fast one and will be tested for parity against this exact reference path.
- *Proof:* Hypothesis property tests check that ACT conventions are additive across any split date, and that every generated schedule has contiguous periods, exactly one principal repayment equal to face, and at most one stub. A mutation check (deliberately breaking the Feb rule) made the tests fail, so they do catch bugs.
- *Likely questions:* "Why is ACT/ACT ISDA additive but 30/360 isn't?" (30/360 rounds months to 30 days, so splitting a period can change the total). "What if maturity is Feb 28?" (the end_of_month flag decides between Aug 28 and Aug 31; it is validated so you can't set it for a mid-month maturity). "Why are regular coupons not computed by day count?" (bonds pay a fixed face*rate/freq; day count only matters for stubs and accrued interest).

**Milestone 2: pricing math**
- *What we built:* `pricing.py`: dirty/clean price from a yield, accrued interest, closed-form Macaulay/modified duration, convexity and DV01, and a yield-to-maturity solver.
- *Why this way:* a bond's price is the sum of its cash flows discounted at (1 + y/m)^-t, where t counts coupon periods from settlement. Accrued interest is the current coupon times the fraction of the period elapsed, and clean price = dirty - accrued. Duration and convexity are the first and second derivatives of price in yield, written in closed form so they are fast and exact.
- *Solver:* price is strictly decreasing in yield, so there is exactly one root inside a bracket. Newton's method is fast but can overshoot, so we keep a bracket and fall back to bisection. That guarantees convergence, even for extreme or negative yields.
- *Determinism:* every public function runs in its own fixed 40-digit Decimal context, so results do not depend on the caller's global settings. A test proves this.
- *Decisions:* cash flows with accrual_end > settlement are the buyer's; unadjusted dates drive the maths (business-day payment delays do not change the price); zero-coupon bonds use annual compounding.
- *Proof:* 78 tests: hand-computed values checked against exact Fractions, closed-form risk measures checked against numerical finite differences, pull-to-par, and Hypothesis properties (price<->yield round trip, price strictly decreasing in yield, accrued in [0, coupon], Macaulay duration <= remaining life). Three deliberate bugs (wrong convexity term, wrong accrued, time off by one) were each caught.
- *Likely questions:* "Why not just use Newton?" (can leave the valid region and diverge; bracket + bisection guarantees convergence). "Why Decimal and not float?" (exact, deterministic, auditable; the NumPy path in Phase 4 is checked for parity against it). "What is DV01?" (price change for a 1bp yield move; here per 100 face).

**Milestone 3: market data and price elasticity of demand**
- *What we built:* (1) `market.py`: validated bid/ask quotes and a zero-rate curve (linear interpolation, flat extrapolation, discount factors exp(-z t)), plus pricing a bond directly off the curve. (2) `elasticity.py`: estimates how demand for a bond reacts to its price, and turns that into a quote.
- *Our interpretation:* the brief just says "price elasticity of demand". We read it as: if the price goes up 1%, by what % does investor demand fall? E = dlnQ/dlnP (e.g. E = -60 means a 1% price rise cuts demand about 60%; bonds are very elastic because buyers can switch to near-identical bonds).
- *Model:* constant elasticity, Q = A * P^E. Take logs, ordinary least squares, the slope is E. The confidence interval is a seeded bootstrap (resample the observations 2000 times), so it needs no normality assumption and is exactly reproducible.
- *Using it:* a dealer with fair value c who sells at price P earns (P - c) * Q(P). For E < -1 the maximum is P* = c * E / (1 + E). If demand is not elastic (E >= -1) profit rises forever with price, so there is no finite answer and the code refuses to invent one. Fair value c comes from the engine (priced off the zero curve), and the quote is converted back to the buyer's yield with the solver.
- *Link to risk:* elasticity of demand w.r.t. yield = E * (-ModDur * y), which we check against a numerical derivative.
- *Honest limits (say them first, before they ask):* the demo data is SYNTHETIC; log-log OLS assumes the observed pairs trace a demand curve (no confounding from time or supply); the curve has no arbitrage check.
- *Proof:* 129 tests total. Exact power-law data gives the exact E; scale invariance (rescale price or quantity, E unchanged); bootstrap reproducible; optimal price checked against a brute-force grid search; curve interpolation exact at nodes; upward-sloping non-negative curves give decreasing discount factors; higher curve means lower price. Five deliberate bugs (wrong optimal-price formula, wrong sign, bad interpolation, bad OLS slope, swapped CI bounds) were each caught.
- *Likely questions:* "Why bootstrap, not t-intervals?" (small data, no distribution assumption, reproducible with a seed). "What if E is -0.8?" (inelastic: no finite optimal price; we raise an error). "Why is the markup so small?" (bonds are extremely elastic, and the Lerner markup is 1/(|E|-1)).

**Milestone 4: speed**
- *What we built:* a vectorised NumPy engine and a benchmark. Pricing is split into COMPILE (turn each bond into a padded row of times and cash flows, once) and PRICE (one NumPy expression over the whole matrix, very fast). The batch path reuses the reference engine's schedule and timing code, so the only thing that differs is how the sum is evaluated.
- *Why this split:* the discounting maths is cheap once the cash flows exist, and a compiled schedule does not depend on yield, so it is reused across yield scenarios, solver iterations and repeat runs. The honest result: price-only is hundreds of times faster than the Decimal path; end-to-end (compile included) is a smaller multiple because schedule generation dominates. Say both numbers.
- *Also built:* scenario grids (N bonds x S yields in one call), batch risk measures, and a vectorised safeguarded Newton solver (bracket + bisection, same logic as the reference).
- *Proof:* batch equals the exact Decimal engine to about 1e-14 relative on 5000 bonds; a bond's price does not change when other bonds share its batch or when the batch order is shuffled; compiled arrays are read-only; validation of shapes, NaN, yield <= -m, out-of-range prices. Four deliberate bugs (clean sign, duration, cash-flow scale, solver fallback) were each caught.
- *Benchmark method:* perf_counter_ns, warm-up, 100 repeats, p50/p95/p99, environment and assumptions written into benchmarks/results.md by the script itself.
- *Trade-off:* float64 instead of Decimal in the fast path (1e-14 error, far below a tick) in exchange for speed; the Decimal path stays the audited reference.
- *Likely questions:* "What breaks at 10x?" (compile time and padding memory; fix: cache schedules by bond, bucket by length, multiprocess the compile, or vectorise date arithmetic). "Why not numba/Rust?" (not needed to show the design; would be the next step if compile stays the bottleneck). "How do you know float64 is accurate enough?" (parity test against the 40-digit reference on thousands of bonds).

**Milestone 5: proof (invariants, oracle parity, adversarial, determinism)**
- *What we built:* five test files. (1) `test_invariants.py`: eight named headline invariants I1-I8, each a Hypothesis property over random bonds (all 5 day counts, 4 frequencies, mid-period settlements): price<->yield round trip, price strictly decreasing in yield, par identity on every coupon date, pull-to-par, zero-coupon closed form, price increasing in coupon, batch = exact Decimal on unseen seeds, batch result independent of order. (2) `test_oracle_parity.py`: 370 grid points against an independent oracle that shares no code with the engine. (3) `test_quantlib_parity.py`: QuantLib 1.44 comparison of clean price and accrued interest (30/360 US and 30E/360, 192 cases, all pass; optional and skipped if QuantLib is absent). (4) `test_adversarial.py`: 76 hostile cases. (5) `test_determinism.py`: byte-identical output in one process, under a hostile Decimal context, and across processes with different PYTHONHASHSEEDs.
- *Why this way:* the brief says correctness is proven, not claimed, and that solutions are run on unseen data. Properties hold for every generated bond, not hand-picked ones; the oracle means a bug cannot hide by being shared between engine and test; the adversarial file checks the engine either answers correctly or raises a clear ValueError, never hangs or returns NaN.
- *Trade-off:* the oracle uses the same street formula as the engine, so it proves the code implements the formula correctly, not that the formula is the only valid convention. QuantLib is optional and test-only (pinned in requirements-parity.txt) so the one-command run never depends on it. Honest scope: QuantLib agreement covers 30/360 only.
- *Proof of the proof:* five deliberate engine bugs (time off by one period, accrued uses 1-elapsed, clean = dirty + accrued, y used instead of y/m, face scaling dropped) were each caught; the restored engine passes everything.
- *Things the adversarial tests found about OUR OWN assumptions (good stories):* a CLEAN price can legitimately be negative at a 4000% yield (dirty < accrued), so the solver works on dirty = clean + accrued; a price of 1e30 is reachable (yield just above -m), so 'unreachable' needs a far larger number; clean price 0 is solvable when accrued > 0.
- *Likely questions:* "How do you know your tests aren't just mirroring your code?" (independent oracle + mutation checks). "Why is business-day adjustment not in the price?" (decision #5: unadjusted dates drive the maths; test shows 4 conventions and a holiday-heavy calendar give identical prices; payment delay would be a separate discounting choice). "Why does your ACT/365F accrued differ from QuantLib?" (see Known limitations: ratio-of-day-counts accrual, defended, switchable). "What does 'deterministic' mean here?" (same input -> byte-identical output, proven across processes and hash seeds).

**Milestone 6: service and dashboard**
- *What we built:* a FastAPI service and a one-page dashboard. The dashboard takes a term sheet plus either a yield or a clean price, and shows clean/dirty price, accrued interest, duration, convexity, DV01, the cash-flow table and a price-vs-yield chart (its bend is the convexity). It also has a button that runs the synthetic elasticity demo.
- *Design choices to defend:* (1) single-bond endpoints run on the exact Decimal engine and send money as decimal STRINGS, so nothing is rounded by JSON floats; the batch and chart endpoints use the fast float64 engine, and each response says which engine produced it. (2) Every engine error becomes HTTP 422 with the engine's own message, never a 500; unknown fields are rejected; request sizes are capped. (3) The dashboard is one self-contained file with no CDN or external request (a test enforces this), so it works offline and inside Docker. (4) The percent-to-fraction conversion in the UI moves the decimal point as text ("4.5" -> "0.045"), so no float noise reaches the Decimal engine. (5) The API adds no stricter rule than the engine: one source of truth.
- *Proof:* 38 API tests: responses equal the reference engine character for character, dirty = clean + accrued, price->yield round trip over HTTP, 12 bad-request cases each returning a specific 422, garbage bodies never give a 500, batch parity vs reference (1e-11), caps enforced, deterministic responses. Five deliberate bugs (wrong clean price, removed validation, errors turned into 500, wrong batch clean price, external CDN script added) were each caught. The real page was also driven in jsdom against a live server.
- *Likely questions:* "Why strings for money?" (JSON numbers are binary floats). "Why both engines?" (exact for one-off pricing and audit; fast for portfolios and charts; parity tested). "What breaks at 10x?" (single process and compile time; fix: workers behind a load balancer, cached compiled schedules, queue for big batches, rate limiting and auth).
- *Dashboard v2 (after the user's feedback that it was plain and unexplained):* hero explainer, a 60-second bond guide, six ready-made examples (premium, discount, zero-coupon, monthly month-end, find-yield-from-price), a plain-English sentence under the result, a one-line hint under every number, a price-yield chart with a par line, a dashed duration tangent (the gap between it and the curve IS the convexity) and a hover readout, and an elasticity panel that auto-runs and shows its result as labelled cards with a plain-English conclusion.
- *Honest limits:* the user confirmed the dashboard in a real browser on his machine (v1 screenshots); v2 verified in jsdom including every preset and the error path, but not yet by the user; no auth or rate limiting; one worker.

## 7. AI Assistance Audit Log (for SUBMISSION.md section 8)
- Tools used: Claude (claude.ai) for planning and code generation
- Flawed-output cases (record real ones only; what the AI got wrong, how it was diagnosed, how it was fixed):
  - Phase 2: the AI's own tests were wrong, not the engine. (1) It assumed 5 years from 2025-01-01 is 1825 days, but 2028 is a leap year, so 1826. The failing assert showed an error of exactly 1/365 = 0.00274, which pointed to one missing day; fix: use 1826. (2) It compared `clean == dirty - accrued` with exact equality, but the engine computes in a 40-digit context and the test's own subtraction used the default 28 digits, so only digits 29+ differed; fix: compare with a tolerance. Lesson: validate expected values independently (here with exact Fractions) before blaming the engine.
  - Phase 3: the same mistake repeated. A zero-coupon test asserted equality to 1e-30 while the test's own arithmetic ran in 28 digits (error 4.7e-27); fixed with a tolerance and a comment. Also, the AI's first optimal-price test used an obscure index trick over a coarse grid that could have hidden a bug; I replaced it with a plain 400k-point argmax comparison.
  - Phase 4: two more AI-generated flaws, both in tests/glue. (1) The AI converted a NumPy float to Decimal with `repr(x)`; under NumPy 2 that prints `np.float64(0.0437)`, which raised decimal.InvalidOperation. Diagnosis: the traceback showed ConversionSyntax; I inspected repr and saw the new NumPy 2 format. Fix: `repr(float(x))`, and I scanned the source for the same pattern (none in production code). (2) A Hypothesis strategy let the issue date drift 400 days past a 1-year bond's maturity, so Bond() rightly rejected it. The strategy was wrong, not the validation; bounded it to 300 days.
  - Phase 5: three more real flaws, again in the AI's own tests. (1) The AI's first oracle test divided `30*j / 180` in the test body, i.e. in Python's default 28-digit Decimal context, and then compared against the engine at 1e-30; the mismatch was exactly ~1.2e-28 for non-terminating fractions (1/6) and ~0 for 1/2. Diagnosis: the error appeared only for fractions that do not terminate. Fix: pass numerator/denominator and divide inside the oracle's own 50-digit context. (2) The same 28-digit mistake in `clean == dirty - accrued`: the subtraction rounded the result to 28 digits (~1e-26). Fix: a `gap()` helper that subtracts in 60 digits. This 28-digit-context mistake has now appeared four times across Phases 2, 3 and 5 (always in the AI's test arithmetic, never in the engine); lesson: do tolerance-level comparisons in a wider context than the code under test. (3) Wrong mental model of the solver: the AI asserted that clean price 0, 1e9 and 1e30 are 'unreachable'. They are reachable (accrued interest > 0 makes dirty = accrued solvable; yields near -m make prices astronomically large), and a clean price is negative at a 4000% yield. The engine was right and the tests were wrong; fixed by testing genuinely unreachable values (1e100, negative dirty prices) and asserting the reachable ones return legal finite yields.
  - Phase 5 note (not a flaw, but worth being candid in the defense): the QuantLib parity test was written without QuantLib installed (no network in the build sandbox), so its API usage was unverified; it passed on the user's machine on the first run with QuantLib 1.44.
  - Phase 5 incident (not an AI-logic bug; confirm how it happened before claiming a cause): pricing.py was overwritten with a copy of bench.py during Phase 4 file handling. Diagnosis from the traceback: `ImportError: cannot import name 'clean_prices' from partially initialized module 'bondengine.batch'` with pricing.py line 25 importing from batch, which is bench.py's import line. A byte comparison confirmed pricing.py == bench.py; fixed by restoring from git and re-adding the public `prepare_legs`.
  - Phase 6: three flaws, found before the user saw them. (1) The AI's test assumed an API call with clean price 0 would return 422; it returns 200 because the engine solves on dirty = clean + accrued and dirty = accrued > 0 is reachable. Same wrong mental model as Phase 5 flaw 3. The engine was right; I replaced the case with a genuinely invalid price (-1000) and added a test that documents the 200 on purpose. (2) The dashboard's display helper TRUNCATED to 6 decimals instead of rounding, so the page showed clean price 101.936646 while the CLI printed 101.936647. Caught only because I drove the real page in jsdom and compared against the CLI; fixed with Number(x).toFixed(n). (3) My first cash-flow table header used a convoluted `insertCell().outerHTML` trick that would have misbehaved; caught in review before running and rewritten with createElement.
  - Phase 6 (user feedback): the AI's first dashboard was technically correct but poor as a product: no explanation of what the site does, and the elasticity result appeared as two lines of tiny text right above the button, so the user (reasonably) thought the button did nothing. The functionality worked (his own screenshot showed the result) but a defense audience would have had the same reaction. Fix: dashboard v2 (see Milestone 6). Lesson: verify the experience a first-time viewer has, not only that the code runs.

  - Phase 9 (agent estimation error, caught from CI evidence before submission): the agent wrote "641 tests" in SUBMISSION.md by assuming the 1 skipped item in a plain run was a single test. The CI job `quantlib-parity` (QuantLib installed, nothing skipped) printed `832 passed`: the skipped item is a whole module of 192 parametrised QuantLib cases (640 + 192 = 832). SUBMISSION.md corrected to 832. Lesson: quote counts straight from a run log, never infer them.

## 8. Decision log
| # | Decision | Reason | Date |
|---|----------|--------|------|
| 1 | Problem 1 (Bond Pricing), Python | Well-defined, provable, benchmarkable in 2 days | 2026-12-04 |
| 3 | Regular coupon = face*rate/freq; stub coupon pro-rated by day count | Matches market practice for fixed-rate bonds | 2026-12-04 |
| 4 | end_of_month is an explicit validated flag, not auto-detected | Auto-detecting would silently change coupon dates for a bond that truly pays on the 28th | 2026-12-04 |
| 5 | Accrual-end (unadjusted) decides which flows remain; elapsed = ratio of day-count fractions; own 40-digit Decimal context per call | Matches street yield formula; works for stubs and any day count; caller-independent determinism | 2026-12-04 |
| 6 | Elasticity: constant-elasticity log-log OLS, seeded bootstrap CI, Lerner optimal markup, refuse when E >= -1 | Simple, explainable, testable; honest about when no optimum exists | 2026-12-04 |
| 7 | Zero curve: continuous compounding, linear in zero rate, flat extrapolation | Standard, transparent; no arbitrage check (documented) | 2026-12-04 |
| 8 | Batch engine: float64, compile/price split, padded matrix, reuses Decimal timing logic | Fast, parity isolates numerics; compile is the documented bottleneck | 2026-12-04 |
| 2 | src-layout package `bondengine`, pytest pythonpath=src | Tests import the real package; clean for Docker | 2026-12-04 |
| 9 | Proof strategy: named invariants I1-I8 (Hypothesis) + independent Decimal oracle grid + adversarial file + determinism across processes; mutation checks as evidence the tests bite | Maps directly to the 35% correctness criterion and the 'invariant tests' mandate | 2026-12-05 |
| 10 | QuantLib parity limited to 30/360 US and 30E/360, optional and skipped if absent; ACT conventions verified against the independent oracle | QuantLib accrues rate*yearfraction for ACT conventions; this engine accrues by ratio of day-count fractions, so a mismatch there is a convention difference, not a bug | 2026-12-05 |
| 11 | API: Decimal money as strings on single-bond endpoints, float64 only on batch/scenario, every ValueError -> 422 with the engine message, request caps, self-contained dashboard (no CDN) | Exactness where it matters, speed where it matters, no 500s, works offline in Docker | 2026-12-05 |
| 12 | GitHub Actions workflow builds and times the Docker image from scratch and runs pytest in the container | The user has no local Docker; a failing container is an instant disqualification, so we verify on a clean Linux machine | 2026-12-05 |