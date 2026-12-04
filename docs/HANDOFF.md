# HANDOFF.md — Yubi Engineering Campus Challenge

> **If you are a new AI agent reading this: read this whole file first, then continue from the first unchecked item in the checklist.**

## 0. Instructions to the AI agent (READ FIRST)
1. The user is **Mohd Bashar** (final-year B.Tech CSE, VIT Bhopal, Reg. 23BCG10082). He communicates casually and directly, wants honest assessments, and prefers **targeted fixes over full rewrites**. When code changes, give him only the changed file(s) (full content or exact paste-able snippet), not a re-zip of the whole project.
2. He must **defend this project live** with Yubi platform engineers. So **while building, explain each step in plain language**: what we are doing, why, and the trade-off. Add a short "Explain it like a demo" note after each milestone (see section 6).
3. **Update this file every time a checklist item is completed**: tick the box, update "Current state", add decisions to the log, and list changed files. Give him the updated file after each milestone.
4. Never hardcode results or lookup tables (disqualification risk). Pin every dependency. Keep the one-command run under 3 minutes.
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
Python 3.12 · NumPy · Hypothesis + pytest · FastAPI + Uvicorn · (QuantLib for test-only parity) · Docker · Makefile. **Pinned (Phase 0):** Python 3.12 · numpy==2.5.5 · pytest==9.2.0 · hypothesis==6.170.28 (+ transitive pins in requirements.txt). FastAPI/uvicorn/QuantLib to be added and pinned in the phase that needs them. Docker base image: python:3.12.7-slim-bookworm.

## 4. CHECKLIST
Tick items as done. Never skip the handoff update.

### Phase 0 — Setup
- [x] Confirm problem choice with user
- [x] Create repo `yubi-challenge-bond-pricing`, skeleton (README, SUBMISSION, Dockerfile, src, tests, Makefile)
- [x] Pin Python + dependency versions (lockfile / requirements with `==`)
- [x] `make test` and `make run` stubs working (verified in a clean venv; Docker build NOT yet tested, no Docker in build sandbox, verify on user's machine)
- [x] **HANDOFF UPDATE #0**

### Phase 1 — Domain core (dates & cash flows)
- [ ] Day-count conventions: 30/360 (US), 30E/360, ACT/360, ACT/365F, ACT/ACT (ISDA)
- [ ] Business-day adjustment + holiday calendar abstraction
- [ ] Bond term-sheet model (face, coupon, frequency, maturity, day-count, convention)
- [ ] Cash-flow schedule generator (incl. stub periods, end-of-month edge cases)
- [ ] Unit tests for each convention (known textbook values)
- [ ] **HANDOFF UPDATE #1**

### Phase 2 — Pricing math
- [ ] Price from yield (clean & dirty), accrued interest
- [ ] YTM solver (Newton + bisection fallback, guaranteed convergence)
- [ ] Macaulay/modified duration, convexity, DV01
- [ ] Zero / negative yield, last coupon period, settlement-on-coupon-date edge cases
- [ ] **HANDOFF UPDATE #2**

### Phase 3 — Market data & elasticity
- [ ] Market data input layer (yield curve / quotes, validated)
- [ ] Price elasticity of demand module (define model, formula, assumptions)
- [ ] Tests for the module
- [ ] **HANDOFF UPDATE #3**

### Phase 4 — Throughput
- [ ] Vectorized batch pricer (NumPy)
- [ ] Parity test: batch vs scalar reference
- [ ] Benchmark script → results table (p50/p95/p99, bonds/sec, hardware noted)
- [ ] **HANDOFF UPDATE #4**

### Phase 5 — Proof (invariants)
- [ ] Hypothesis property tests (round-trip, monotonicity, pull-to-par, par-bond identity)
- [ ] QuantLib parity grid test
- [ ] Adversarial / out-of-sample tests (weird calendars, extreme yields, tiny/huge notionals)
- [ ] Determinism test (same input → byte-identical output)
- [ ] **HANDOFF UPDATE #5**

### Phase 6 — Service & UI
- [ ] FastAPI endpoints (price, yield, risk, batch)
- [ ] Simple dashboard (input a bond → price, cash-flow table, risk numbers)
- [ ] **HANDOFF UPDATE #6**

### Phase 7 — Reproducibility
- [ ] Dockerfile builds clean from scratch
- [ ] `make run` / `docker run` runs end-to-end on sample data in < 3 min (timed)
- [ ] Fresh-clone test
- [ ] **HANDOFF UPDATE #7**

### Phase 8 — Documents
- [ ] README (architecture flow + run command)
- [ ] SUBMISSION.md ≤ 800 words (count it), all 8 sections, real numbers
- [ ] AI Audit Log with a genuine bug story
- [ ] **HANDOFF UPDATE #8**

### Phase 9 — Freeze & submit (target: done by Sun 6 Dec, 12:00 PM)
- [ ] Final test run green, Docker build green
- [ ] Record commit SHA, paste into SUBMISSION.md, commit again, record the FINAL SHA
- [ ] Submit Google Form + message campus coordinator
- [ ] No pushes after deadline
- [ ] Demo prep: read section 6, rehearse the 10 likely questions

### Suggested timeline
- **Fri 4 Dec:** Phases 0–3
- **Sat 5 Dec:** Phases 4–7
- **Sun 6 Dec morning:** Phases 8–9, submit by noon

## 5. Current state (update every milestone)
- Last completed milestone: **Phase 0 (setup)**
- Files created: README.md, SUBMISSION.md (stub), Dockerfile, Makefile, requirements.txt, pyproject.toml, .gitignore, src/bondengine/{__init__,__main__}.py, tests/test_smoke.py, docs/HANDOFF.md
- Next action: Phase 1 (day-count conventions in src/bondengine/daycount.py + tests/test_daycount.py)
- Known issues / open questions: deadline conflict (2 PM vs 5 PM); tournament/exchange API not relevant to Problem 1

## 6. Demo notes: "explain it like a demo" (append one entry per milestone)
_Format: **What we built** (1–2 lines) · **Why this way** · **Trade-off** · **Likely question + short answer**_

**Milestone 0: repo skeleton**
- *What we built:* the required Yubi repo layout, with pinned dependencies, a Makefile (`make run`, `make test`), a Dockerfile, and passing smoke tests.
- *Why this way:* Yubi disqualifies unpinned or non-reproducible builds, so reproducibility was set up first. Packages live in `src/bondengine/` so tests import the real package, not loose scripts.
- *Trade-off:* the Dockerfile pins an exact Python image tag for reproducibility instead of using `latest`, so it needs manual bumps later.
- *Likely question:* "How do you guarantee reproducible builds?" Answer: every dependency, including transitive ones, is pinned with `==`, the Docker base image tag is pinned, and `make run` creates a fresh venv from `requirements.txt`.

## 7. AI Assistance Audit Log (for SUBMISSION.md section 8)
- Tools used: Claude (claude.ai) for planning and code generation
- Flawed-output cases (record real ones only; what the AI got wrong, how it was diagnosed, how it was fixed):
  - (none yet)

## 8. Decision log
| # | Decision | Reason | Date |
|---|----------|--------|------|
| 1 | Problem 1 (Bond Pricing), Python | Well-defined, provable, benchmarkable in 2 days | 2026-12-04 |
| 2 | src-layout package `bondengine`, pytest pythonpath=src | Tests import the real package; clean for Docker | 2026-12-04 |
