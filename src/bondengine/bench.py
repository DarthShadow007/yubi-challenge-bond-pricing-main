"""Benchmark: Decimal reference engine vs vectorised batch engine.

Run:  python -m bondengine.bench            (full)
      python -m bondengine.bench --quick    (small sizes, a few seconds)

Writes a Markdown report (default: benchmarks/results.md) containing the numbers,
the environment and every assumption, so the figures in SUBMISSION.md can be
traced to a real run on the machine that produced them.
"""

from __future__ import annotations

import argparse
import os
import platform
import statistics
import sys
import time
from decimal import Decimal
from pathlib import Path

import numpy as np

from bondengine import __version__
from bondengine.batch import clean_prices, compile_bonds, dirty_prices, yields_from_prices
from bondengine.pricing import dirty_price
from bondengine.sample_data import random_bonds

SEED = 2026


def _cpu_name() -> str:
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def _pct(samples_ns: list[int], q: float) -> float:
    return float(np.percentile(np.array(samples_ns) / 1e6, q))  # ms


def _time_ns(fn) -> int:
    t0 = time.perf_counter_ns()
    fn()
    return time.perf_counter_ns() - t0


def run(quick: bool = False) -> dict:
    n_ref, n_batch, reps, n_scen = (60, 400, 20, 20) if quick else (400, 5000, 100, 100)
    bonds, settle, ys = random_bonds(n_batch, seed=SEED)
    yf = np.array([float(y) for y in ys])
    out: dict = {"n_ref": n_ref, "n_batch": n_batch, "reps": reps, "n_scen": n_scen}

    # 1) Reference engine: single-bond latency distribution (Decimal path)
    ref_lat = [
        _time_ns(lambda i=i: dirty_price(bonds[i], settle[i], ys[i])) for i in range(n_ref)
    ]
    out["ref_ms"] = {q: _pct(ref_lat, q) for q in (50, 95, 99)}
    out["ref_bonds_per_s"] = 1e9 / statistics.fmean(ref_lat)

    # 2) Batch: compile (schedule generation) end-to-end, a few repeats
    comp = [_time_ns(lambda: compile_bonds(bonds, settle)) for _ in range(3)]
    batch = compile_bonds(bonds, settle)
    out["compile_s"] = min(comp) / 1e9
    out["compile_bonds_per_s"] = n_batch / out["compile_s"]
    out["padded_shape"] = tuple(batch.t.shape)

    # 3) Batch: price-only latency for the whole compiled batch
    dirty_prices(batch, yf)  # warm-up
    lat = [_time_ns(lambda: dirty_prices(batch, yf)) for _ in range(reps)]
    out["batch_ms"] = {q: _pct(lat, q) for q in (50, 95, 99)}
    out["price_bonds_per_s"] = n_batch / (statistics.median(lat) / 1e9)

    # 4) Scenario grid: every bond at n_scen yields (e.g. stress ladder)
    grid = yf[:, None] + np.linspace(-0.01, 0.02, n_scen)[None, :]
    sc = [_time_ns(lambda: dirty_prices(batch, grid)) for _ in range(max(3, reps // 10))]
    out["scenario_valuations"] = n_batch * n_scen
    out["scenario_s"] = statistics.median(sc) / 1e9
    out["scenario_vals_per_s"] = out["scenario_valuations"] / out["scenario_s"]

    # 5) Vectorised yield solve
    clean = clean_prices(batch, yf)
    sl = [_time_ns(lambda: yields_from_prices(batch, clean)) for _ in range(5)]
    out["solve_s"] = statistics.median(sl) / 1e9
    out["solve_bonds_per_s"] = n_batch / out["solve_s"]
    out["solve_max_err"] = float(np.abs(yields_from_prices(batch, clean) - yf).max())

    # 6) Parity: batch vs exact Decimal reference on the first n_ref bonds
    got = dirty_prices(batch, yf)[:n_ref]
    ref = [dirty_price(bonds[i], settle[i], ys[i]) for i in range(n_ref)]
    out["max_rel_err"] = max(abs(g - float(r)) / float(r) for g, r in zip(got, ref))

    # 7) Speedups (honest: compile included and excluded)
    out["speedup_price_only"] = out["price_bonds_per_s"] / out["ref_bonds_per_s"]
    e2e = 1.0 / (1.0 / out["compile_bonds_per_s"] + 1.0 / out["price_bonds_per_s"])
    out["end_to_end_bonds_per_s"] = e2e
    out["speedup_end_to_end"] = e2e / out["ref_bonds_per_s"]
    return out


def render(r: dict) -> str:
    return f"""# Benchmark results (bondengine v{__version__})

## Environment
| item | value |
|---|---|
| OS | {platform.platform()} |
| CPU | {_cpu_name()} ({os.cpu_count()} logical cores) |
| Python / NumPy | {platform.python_version()} / {np.__version__} |
| Threads | single-threaded (no multiprocessing) |
| Data | SYNTHETIC seeded portfolio (seed {SEED}): {r['n_batch']} bonds, freq 1/2/4/12 per year, 1-30y maturities, all day counts, coupons 0.5-12%, yields 0.5-12% |
| Padded batch shape | {r['padded_shape'][0]} x {r['padded_shape'][1]} (bonds x max cash flows) |
| Timer | time.perf_counter_ns; price-only runs = {r['reps']} repeats after 1 warm-up |

## Latency (milliseconds)
| operation | p50 | p95 | p99 |
|---|---|---|---|
| Reference (Decimal): ONE bond | {r['ref_ms'][50]:.3f} | {r['ref_ms'][95]:.3f} | {r['ref_ms'][99]:.3f} |
| Batch price-only: WHOLE batch of {r['n_batch']} | {r['batch_ms'][50]:.3f} | {r['batch_ms'][95]:.3f} | {r['batch_ms'][99]:.3f} |

## Throughput
| path | bonds (or valuations) per second |
|---|---|
| Reference Decimal pricer | {r['ref_bonds_per_s']:,.0f} |
| Batch compile (schedule generation, once per bond+settlement) | {r['compile_bonds_per_s']:,.0f} |
| Batch price-only (compiled) | {r['price_bonds_per_s']:,.0f} |
| Batch end-to-end (compile + price) | {r['end_to_end_bonds_per_s']:,.0f} |
| Scenario grid: {r['n_batch']} bonds x {r['n_scen']} yields = {r['scenario_valuations']:,} valuations in {r['scenario_s']*1000:.1f} ms | {r['scenario_vals_per_s']:,.0f} |
| Batch yield solver (price to yield) | {r['solve_bonds_per_s']:,.0f} |

**Speedup vs reference:** {r['speedup_price_only']:.0f}x price-only, {r['speedup_end_to_end']:.1f}x end-to-end (compile included).

## Correctness under test
* Max relative price error, batch vs exact Decimal reference (first {r['n_ref']} bonds): **{r['max_rel_err']:.2e}**
* Max absolute yield error, price to yield round trip: **{r['solve_max_err']:.2e}**

## Reading these numbers honestly
* Schedule generation (compile) is the end-to-end bottleneck, not the maths; compiled schedules do not depend on yield and are reusable across scenarios, solver iterations and repeated runs.
* Padding to the longest bond wastes work when maturities and frequencies are mixed.
* One machine, one process, synthetic data: treat as relative evidence, not a production SLA.
"""


def main(argv: list[str] | None = None) -> dict:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default="benchmarks/results.md")
    args = ap.parse_args(argv)
    results = run(quick=args.quick)
    report = render(results)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"[written to {out}]", file=sys.stderr)
    return results


if __name__ == "__main__":
    main()