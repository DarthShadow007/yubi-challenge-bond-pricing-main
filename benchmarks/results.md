# Benchmark results (bondengine v0.1.0)

## Environment
| item | value |
|---|---|
| OS | Windows-11-10.0.26300-SP0 |
| CPU | AMD64 Family 25 Model 116 Stepping 1, AuthenticAMD (16 logical cores) |
| Python / NumPy | 3.14.3 / 2.5.5 |
| Threads | single-threaded (no multiprocessing) |
| Data | SYNTHETIC seeded portfolio (seed 2026): 5000 bonds, freq 1/2/4/12 per year, 1-30y maturities, all day counts, coupons 0.5-12%, yields 0.5-12% |
| Padded batch shape | 5000 x 356 (bonds x max cash flows) |
| Timer | time.perf_counter_ns; price-only runs = 100 repeats after 1 warm-up |

## Latency (milliseconds)
| operation | p50 | p95 | p99 |
|---|---|---|---|
| Reference (Decimal): ONE bond | 1.389 | 6.802 | 15.406 |
| Batch price-only: WHOLE batch of 5000 | 24.144 | 27.761 | 28.958 |

## Throughput
| path | bonds (or valuations) per second |
|---|---|
| Reference Decimal pricer | 415 |
| Batch compile (schedule generation, once per bond+settlement) | 3,857 |
| Batch price-only (compiled) | 207,093 |
| Batch end-to-end (compile + price) | 3,786 |
| Scenario grid: 5000 bonds x 100 yields = 500,000 valuations in 2321.3 ms | 215,398 |
| Batch yield solver (price to yield) | 4,036 |

**Speedup vs reference:** 499x price-only, 9.1x end-to-end (compile included).

## Correctness under test
* Max relative price error, batch vs exact Decimal reference (first 400 bonds): **1.56e-14**
* Max absolute yield error, price to yield round trip: **1.01e-13**

## Reading these numbers honestly
* Schedule generation (compile) is the end-to-end bottleneck, not the maths; compiled schedules do not depend on yield and are reusable across scenarios, solver iterations and repeated runs.
* Padding to the longest bond wastes work when maturities and frequencies are mixed.
* One machine, one process, synthetic data: treat as relative evidence, not a production SLA.
