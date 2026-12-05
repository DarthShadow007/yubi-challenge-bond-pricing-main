from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from bondengine.api import MAX_BATCH, app
from bondengine.bond import Bond
from bondengine.calendars import BusinessDayConvention as B
from bondengine.pricing import accrued_interest, clean_price, dirty_price, risk_measures
from bondengine.sample_data import random_bonds, synthetic_demand

client = TestClient(app)

BOND = {
    "face": "100", "coupon_rate": "0.05", "frequency": 2,
    "issue_date": "2025-06-15", "maturity_date": "2030-06-15",
    "day_count": "30/360 US", "bdc": "Unadjusted",
}
SETTLE = "2026-02-20"


def ref_bond():
    return Bond(D(100), D("0.05"), 2, date(2025, 6, 15), date(2030, 6, 15), bdc=B.UNADJUSTED)


def price(**kw):
    return client.post("/price", json={"bond": BOND, "settlement": SETTLE, **kw})


# ---- basics -----------------------------------------------------------------
def test_health_and_openapi():
    assert client.get("/health").json()["status"] == "ok"
    assert "/price" in client.get("/openapi.json").json()["paths"]


def test_dashboard_is_self_contained():
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "<title>bondengine" in r.text
    assert "http://" not in r.text and "https://" not in r.text  # no CDN, works offline


def test_dashboard_explains_itself():
    html = client.get("/").text
    for phrase in ("New to bonds?", "Clean vs dirty price", "Price it", "elasticity demo", "/docs"):
        assert phrase in html
    assert "Premium bond" in html and "Zero-coupon" in html  # ready-made examples


def test_cashflows_endpoint():
    flows = client.post("/cashflows", json=BOND).json()["cashflows"]
    assert len(flows) == 10
    assert flows[-1]["principal"] == "100.000000" and flows[0]["coupon"] == "2.500000"


def test_holidays_shift_payment_dates():
    bond = {**BOND, "issue_date": "2029-06-17", "maturity_date": "2030-06-17", "frequency": 1,
            "bdc": "Following", "holidays": ["2030-06-17"]}  # maturity day itself is a holiday
    flow = client.post("/cashflows", json=bond).json()["cashflows"][-1]
    assert flow["accrual_end"] == "2030-06-17" and flow["payment_date"] == "2030-06-18"


# ---- single-bond pricing: exact Decimal engine through the wire -------------
def test_price_matches_reference_engine_exactly():
    y = D("0.0437")
    r = price(**{"yield": "0.0437"}).json()
    b, s = ref_bond(), date(2026, 2, 20)
    assert r["dirty_price"] == f"{dirty_price(b, s, y):.10f}"
    assert r["clean_price"] == f"{clean_price(b, s, y):.10f}"
    assert r["accrued_interest"] == f"{accrued_interest(b, s):.10f}"
    assert r["modified_duration"] == f"{risk_measures(b, s, y).modified_duration:.10f}"
    assert r["engine"] == "decimal-reference"


def test_dirty_equals_clean_plus_accrued():
    r = price(**{"yield": "0.05"}).json()
    assert abs(D(r["dirty_price"]) - D(r["clean_price"]) - D(r["accrued_interest"])) < D("1e-9")


def test_price_to_yield_roundtrip_over_http():
    r1 = price(**{"yield": "0.0437"}).json()
    r2 = price(price=r1["clean_price"]).json()
    assert abs(D(r2["yield"]) - D("0.0437")) < D("1e-8")


def test_zero_coupon_over_http():
    zc = {**BOND, "coupon_rate": "0", "frequency": 0, "day_count": "ACT/365F"}
    r = client.post("/price", json={"bond": zc, "settlement": SETTLE, "yield": "0.05"}).json()
    assert D(r["clean_price"]) < 100 and D(r["accrued_interest"]) == 0


def test_clean_price_zero_is_accepted_when_accrued_is_positive():
    # The engine solves on dirty = clean + accrued, and dirty = accrued > 0 is reachable.
    # The API deliberately adds no stricter rule than the engine (one source of truth).
    r = price(price="0")
    assert r.status_code == 200 and D(r.json()["yield"]) > 1


def test_deterministic_responses():
    a, b = price(**{"yield": "0.043"}), price(**{"yield": "0.043"})
    assert a.content == b.content


# ---- input validation: always a clear 422, never a 500 ----------------------
@pytest.mark.parametrize(
    "payload,needle",
    [
        ({"bond": BOND, "settlement": SETTLE}, "exactly one"),
        ({"bond": BOND, "settlement": SETTLE, "yield": "0.05", "price": "99"}, "exactly one"),
        ({"bond": {**BOND, "maturity_date": "2025-01-01"}, "settlement": SETTLE, "yield": "0.05"}, "maturity_date must be after"),
        ({"bond": BOND, "settlement": "2030-06-15", "yield": "0.05"}, "no cash flows remain"),
        ({"bond": BOND, "settlement": "2025-01-01", "yield": "0.05"}, "before the issue date"),
        ({"bond": BOND, "settlement": SETTLE, "yield": "-2"}, "discount base"),
        ({"bond": BOND, "settlement": SETTLE, "price": "-1000"}, "price must be positive"),
        ({"bond": {**BOND, "frequency": 3}, "settlement": SETTLE, "yield": "0.05"}, ""),
        ({"bond": {**BOND, "coupon_rate": "-0.01"}, "settlement": SETTLE, "yield": "0.05"}, ""),
        ({"bond": {**BOND, "coupon_rate": "0"}, "settlement": SETTLE, "yield": "0.05"}, "zero-coupon"),
        ({"bond": {**BOND, "day_count": "ACT/999"}, "settlement": SETTLE, "yield": "0.05"}, ""),
        ({"bond": {**BOND, "surprise": 1}, "settlement": SETTLE, "yield": "0.05"}, ""),
    ],
)
def test_bad_requests_get_clear_422(payload, needle):
    r = client.post("/price", json=payload)
    assert r.status_code == 422
    assert needle in str(r.json()["detail"])


@pytest.mark.parametrize("body", [{}, [], "text", {"bond": 5}, {"bond": BOND}])
def test_garbage_bodies_never_500(body):
    assert client.post("/price", json=body).status_code == 422


# ---- scenario endpoint ------------------------------------------------------
def test_scenario_curve_is_decreasing_and_matches_reference():
    ys = [0.01 * k for k in range(1, 11)]
    r = client.post("/scenario", json={"bond": BOND, "settlement": SETTLE, "yields": ys}).json()
    assert all(a > b for a, b in zip(r["clean"], r["clean"][1:]))
    ref = clean_price(ref_bond(), date(2026, 2, 20), D("0.05"))
    assert abs(r["clean"][4] - float(ref)) / float(ref) < 1e-11


def test_scenario_limits():
    too_many = {"bond": BOND, "settlement": SETTLE, "yields": [0.05] * 501}
    assert client.post("/scenario", json=too_many).status_code == 422
    assert client.post("/scenario", json={"bond": BOND, "settlement": SETTLE, "yields": []}).status_code == 422
    assert client.post("/scenario", json={"bond": BOND, "settlement": SETTLE, "yields": [-5.0]}).status_code == 422


# ---- batch endpoint ---------------------------------------------------------
def item(b, s, y):
    return {
        "bond": {
            "face": str(b.face), "coupon_rate": str(b.coupon_rate), "frequency": b.frequency,
            "issue_date": b.issue_date.isoformat(), "maturity_date": b.maturity_date.isoformat(),
            "day_count": b.day_count.value, "bdc": b.bdc.value,
        },
        "settlement": s.isoformat(), "yield": float(y),
    }


def test_batch_matches_reference_engine():
    bonds, sett, ys = random_bonds(40, seed=5)
    r = client.post("/batch/price", json={"items": [item(b, s, y) for b, s, y in zip(bonds, sett, ys)]}).json()
    assert r["count"] == 40 and r["engine"] == "numpy-float64-batch"
    for i, (b, s, y) in enumerate(zip(bonds, sett, ys)):
        ref = float(dirty_price(b, s, y))
        assert abs(r["dirty"][i] - ref) / ref < 1e-11
        assert abs(r["clean"][i] - (r["dirty"][i] - r["accrued"][i])) < 1e-12
    assert r["timing_ms"]["compile"] >= 0 and r["timing_ms"]["price"] >= 0


def test_batch_rejects_bad_item_and_oversize():
    bonds, sett, ys = random_bonds(2, seed=5)
    bad = item(bonds[0], bonds[0].issue_date.replace(year=2000), ys[0])  # settlement before issue
    assert client.post("/batch/price", json={"items": [bad]}).status_code == 422
    assert client.post("/batch/price", json={"items": []}).status_code == 422
    one = item(bonds[1], sett[1], ys[1])
    assert client.post("/batch/price", json={"items": [one] * (MAX_BATCH + 1)}).status_code == 422


# ---- elasticity endpoints ---------------------------------------------------
def obs_json(obs):
    return [{"price": o.price, "quantity": o.quantity} for o in obs]


def test_elasticity_fit_recovers_truth():
    r = client.post("/elasticity/fit", json={"observations": obs_json(synthetic_demand(-60.0))}).json()
    assert abs(r["elasticity"] + 60) < 5 and r["ci_low"] < -60 < r["ci_high"]
    assert r["classification"] == "elastic" and r["quote"] is None


def test_elasticity_with_quote():
    fair = clean_price(ref_bond(), date(2026, 2, 20), D("0.045"))
    r = client.post(
        "/elasticity/fit",
        json={"observations": obs_json(synthetic_demand(-60.0)), "bond": BOND,
              "settlement": SETTLE, "fair_clean_price": str(fair)},
    ).json()
    assert D(r["quote"]["price"]) > D(r["quote"]["fair_clean_price"])
    assert D(r["quote"]["buyer_yield"]) < D("0.045")


def test_inelastic_demand_gives_note_not_quote():
    obs = [{"price": p, "quantity": 1000 * p ** -0.5} for p in (90, 95, 100, 105, 110)]
    fair = str(clean_price(ref_bond(), date(2026, 2, 20), D("0.045")))
    r = client.post("/elasticity/fit", json={"observations": obs, "bond": BOND, "settlement": SETTLE,
                                             "fair_clean_price": fair}).json()
    assert r["quote"] is None and "no finite optimum" in r["quote_note"]


@pytest.mark.parametrize(
    "body",
    [
        {"observations": [{"price": 1, "quantity": 1}] * 2},                           # too few
        {"observations": [{"price": -1, "quantity": 1}] * 3},                          # negative price
        {"observations": [{"price": 100, "quantity": 5}] * 3},                         # one distinct price
        {"observations": obs_json(synthetic_demand())[:5], "bond": BOND},              # partial quote args
    ],
)
def test_elasticity_bad_inputs(body):
    assert client.post("/elasticity/fit", json=body).status_code == 422


def test_demo_elasticity_endpoint():
    r = client.get("/demo/elasticity").json()
    assert r["synthetic"] is True and r["elasticity"] < -1
    assert D(r["quote"]["price"]) > D(r["quote"]["fair_clean_price"])