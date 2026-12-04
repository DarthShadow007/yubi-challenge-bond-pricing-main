import math
from datetime import date
from decimal import Decimal as D

import numpy as np
import pytest

from bondengine.bond import Bond
from bondengine.calendars import BusinessDayConvention as B
from bondengine.elasticity import (
    DemandObservation as Obs,
    arc_elasticity,
    classify,
    demand,
    fit_constant_elasticity,
    optimal_price,
    optimal_quote,
    point_elasticity,
    yield_elasticity,
)
from bondengine.pricing import clean_price, dirty_price, risk_measures
from bondengine.sample_data import synthetic_demand


def exact_obs(e=-2.0, a=1000.0, prices=(90, 95, 100, 105, 110)):
    return [Obs(p, a * p**e) for p in prices]


# ---- estimation -------------------------------------------------------------
def test_recovers_exact_power_law():
    fit = fit_constant_elasticity(exact_obs(-2.0, 1000.0))
    assert abs(fit.elasticity - (-2.0)) < 1e-9
    assert abs(fit.scale / 1000.0 - 1) < 1e-9
    assert fit.r_squared > 1 - 1e-12 and fit.std_error < 1e-8


def test_noisy_data_recovers_truth_and_ci_covers_it():
    fit = fit_constant_elasticity(synthetic_demand(true_elasticity=-60.0))
    assert abs(fit.elasticity - (-60.0)) < 5
    assert fit.ci_low < -60.0 < fit.ci_high
    assert fit.ci_low < fit.elasticity < fit.ci_high
    assert 0.9 < fit.r_squared <= 1.0


def test_scale_invariance():
    base = fit_constant_elasticity(exact_obs())
    qty_x7 = fit_constant_elasticity([Obs(o.price, o.quantity * 7) for o in exact_obs()])
    price_x3 = fit_constant_elasticity([Obs(o.price * 3, o.quantity) for o in exact_obs()])
    assert abs(qty_x7.elasticity - base.elasticity) < 1e-9
    assert abs(qty_x7.scale / base.scale - 7) < 1e-9
    assert abs(price_x3.elasticity - base.elasticity) < 1e-9


def test_order_of_observations_does_not_matter():
    obs = synthetic_demand()
    a = fit_constant_elasticity(obs, bootstrap=500)
    b = fit_constant_elasticity(list(reversed(obs)), bootstrap=500)
    assert abs(a.elasticity - b.elasticity) < 1e-9


def test_bootstrap_is_reproducible_and_seed_sensitive():
    obs = synthetic_demand()
    a = fit_constant_elasticity(obs, seed=1)
    assert a == fit_constant_elasticity(obs, seed=1)
    assert a.ci_low != fit_constant_elasticity(obs, seed=2).ci_low


def test_upward_sloping_data_is_flagged_anomalous():
    fit = fit_constant_elasticity([Obs(p, p**1.5) for p in (90, 95, 100, 105)])
    assert fit.elasticity > 0 and "anomalous" in classify(fit.elasticity)


@pytest.mark.parametrize(
    "obs",
    [
        [Obs(100, 5), Obs(101, 4)],                       # too few
        [Obs(100, 5)] * 3,                                # one distinct price
        [Obs(100, 5), Obs(101, 4), Obs(102, 0)],          # zero quantity
        [Obs(100, 5), Obs(-1, 4), Obs(102, 3)],           # negative price
        [Obs(100, 5), Obs(float("nan"), 4), Obs(102, 3)],
        [Obs(100, 5), Obs(float("inf"), 4), Obs(102, 3)],
    ],
)
def test_bad_observations_rejected(obs):
    with pytest.raises(ValueError):
        fit_constant_elasticity(obs)


def test_bad_parameters_rejected():
    with pytest.raises(ValueError):
        fit_constant_elasticity(exact_obs(), confidence=1.0)
    with pytest.raises(ValueError):
        fit_constant_elasticity(exact_obs(), bootstrap=10)


# ---- elasticity measures ----------------------------------------------------
def test_point_elasticity_of_power_law():
    assert abs(point_elasticity(lambda p: 100 * p**-2, 50.0) - (-2.0)) < 1e-6


def test_arc_elasticity_symmetric_and_close_to_point():
    f = lambda p: 100 * p**-2
    assert arc_elasticity(50, f(50), 50.01, f(50.01)) == pytest.approx(-2.0, abs=1e-3)
    assert arc_elasticity(50, f(50), 60, f(60)) == arc_elasticity(60, f(60), 50, f(50))


def test_classification():
    assert classify(-0.5) == "inelastic"
    assert classify(-1.0) == "unit elastic"
    assert classify(-3.0) == "elastic"


def test_demand_function():
    fit = fit_constant_elasticity(exact_obs(-2.0, 1000.0))
    assert demand(fit, 100.0) == pytest.approx(1000.0 * 100.0**-2.0, rel=1e-9)
    with pytest.raises(ValueError):
        demand(fit, 0)


# ---- optimal quote ----------------------------------------------------------
@pytest.mark.parametrize("c,e", [(100.0, -2.0), (98.5, -5.0), (103.2, -60.0)])
def test_optimal_price_beats_a_brute_force_search(c, e):
    p_star = optimal_price(c, e)
    assert p_star == pytest.approx(c * abs(e) / (abs(e) - 1))
    grid = np.linspace(c * 1.0001, c * 3, 400_001)
    profit = (grid - c) * grid**e
    assert abs(grid[np.argmax(profit)] - p_star) / p_star < 1e-4


@pytest.mark.parametrize("e", [-1.0, -0.5, 0.0, 1.2])
def test_no_optimum_unless_elastic(e):
    with pytest.raises(ValueError):
        optimal_price(100.0, e)


def test_optimal_price_markup_shrinks_as_demand_gets_more_elastic():
    markups = [optimal_price(100.0, e) - 100.0 for e in (-2, -5, -20, -100)]
    assert all(a > b > 0 for a, b in zip(markups, markups[1:]))


# ---- link to the pricing engine ---------------------------------------------
def make_bond():
    return Bond(D(100), D("0.05"), 2, date(2025, 6, 15), date(2030, 6, 15), bdc=B.UNADJUSTED)


def test_yield_elasticity_matches_numerical_derivative():
    b, s, y = make_bond(), date(2026, 2, 20), D("0.045")
    e = -3.0
    h = D("0.000001")
    num = e * (math.log(dirty_price(b, s, y + h)) - math.log(dirty_price(b, s, y - h))) / (
        math.log(float(y + h)) - math.log(float(y - h))
    )
    md = float(risk_measures(b, s, y).modified_duration)
    assert yield_elasticity(e, md, float(y)) == pytest.approx(num, rel=1e-4)
    assert yield_elasticity(e, md, float(y)) > 0  # higher yield -> more demand


def test_optimal_quote_end_to_end():
    b, s = make_bond(), date(2026, 2, 20)
    fair = clean_price(b, s, D("0.045"))
    fit = fit_constant_elasticity(synthetic_demand(-60.0))
    q = optimal_quote(b, s, fair, fit)
    assert q.price > fair and q.markup == q.price - fair
    assert q.buyer_yield < D("0.045")              # buyer pays more, so earns less
    assert abs(clean_price(b, s, q.buyer_yield) - q.price) < D("1e-9")


def test_optimal_quote_refuses_inelastic_fit():
    b, s = make_bond(), date(2026, 2, 20)
    fit = fit_constant_elasticity(exact_obs(-0.5))
    with pytest.raises(ValueError):
        optimal_quote(b, s, clean_price(b, s, D("0.045")), fit)