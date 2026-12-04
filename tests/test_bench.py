from bondengine.bench import main


def test_quick_benchmark_runs_and_is_correct(tmp_path):
    r = main(["--quick", "--out", str(tmp_path / "results.md")])
    assert (tmp_path / "results.md").read_text(encoding="utf-8").startswith("# Benchmark results")
    assert r["max_rel_err"] < 1e-11
    assert r["solve_max_err"] < 1e-9
    assert r["ref_ms"][50] <= r["ref_ms"][95] <= r["ref_ms"][99]
    assert r["batch_ms"][50] <= r["batch_ms"][95] <= r["batch_ms"][99]
    assert r["speedup_price_only"] > 1  # batch must actually be faster than the reference