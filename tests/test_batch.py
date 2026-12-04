from datetime import date, timedelta
from decimal import Decimal as D

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st

from bondengine.batch import (
    clean_prices,
    compile_bonds,
    dirty_prices,
    risk_measures_batch,
    yields_from_prices,
)
from bondengine.bond import Bond
from bondengine.calendars import BusinessDayConvention as B
from bondengine.daycount import DayCount
from bondengine.pricing import accrued_interest, clean_price, dirty_price, risk_measures, yield_from_price
from bondengine.sample_data import random_bonds

REL = 1e-11  # float64 vs 40-digit Decimal: observed ~1e-14, allow headroom


@pytest.fixture(scope="module")
def portfolio():
    bonds, settle, ys = random_bonds(150, seed=11)
    yf = np.array([float(y) for y in ys])
    return bonds, settle, ys, yf, compile_bonds(bonds, settle)


def rel_err(a: float, b: D) -> float:
    return abs(a - float(b)) / abs(float(b))


# ---- parity with the Decimal reference -------------------------------------
def test_dirty_clean_accrued_parity(portfolio):
    bonds, settle, ys, yf, cb = portfolio
    dirty, clean = dirty_prices(cb, yf), clean_prices(cb, yf)
    for i, (b, s, y) in enumerate(zip(bonds, settle, ys)):
        assert rel_err(dirty[i], dirty_price(b, s, y)) < REL
        assert rel_err(clean[i], clean_price(b, s, y)) < REL
        assert abs(cb.accrued[i] - float(accrued_interest(b, s))) < 1e-12


def test_risk_parity(portfolio):
    bonds, settle, ys, yf, cb = portfolio
    r = risk_measures_batch(cb, yf)
    for i, (b, s, y) in enumerate(zip(bonds, settle, ys)):
        ref = risk_measures(b, s, y)
        assert rel_err(r.macaulay_duration[i], ref.macaulay_duration) < REL
        assert rel_err(r.modified_duration[i], ref.modified_duration) < REL
        assert rel_err(r.convexity[i], ref.convexity) < REL
        assert rel_err(r.dv01[i], ref.dv01) < REL


def test_solver_parity_and_roundtrip(portfolio):
    bonds, settle, ys, yf, cb = portfolio
    clean = clean_prices(cb, yf)
    got = yields_from_prices(cb, clean)
    assert np.abs(got - yf).max() < 1e-9
    for i in range(0, len(bonds), 10):  # reference solver is slow; sample
        ref = yield_from_price(bonds[i], settle[i], D(repr(float(clean[i]))))
        assert abs(got[i] - float(ref)) < 1e-9
    dirty = dirty_prices(cb, yf)
    assert np.abs(yields_from_prices(cb, dirty, clean=False) - yf).max() < 1e-9


# ---- structural invariants --------------------------------------------------
def test_result_independent_of_batch_composition(portfolio):
    """A bond's price must not change when other (longer/shorter) bonds share the batch."""
    bonds, settle, ys, yf, cb = portfolio
    full = dirty_prices(cb, yf)
    for i in (0, 37, 99, 149):
        alone = dirty_prices(compile_bonds([bonds[i]], [settle[i]]), yf[i : i + 1])
        assert abs(alone[0] - full[i]) <= 1e-12 * abs(full[i])


def test_batch_order_independence(portfolio):
    bonds, settle, ys, yf, cb = portfolio
    perm = np.random.default_rng(3).permutation(len(bonds))
    cb2 = compile_bonds([bonds[i] for i in perm], [settle[i] for i in perm])
    shuffled = dirty_prices(cb2, yf[perm])
    assert np.allclose(shuffled, dirty_prices(cb, yf)[perm], rtol=1e-13, atol=0)


def test_scenario_matrix_matches_column_by_column(portfolio):
    bonds, settle, ys, yf, cb = portfolio
    shifts = np.linspace(-0.01, 0.02, 7)
    grid = yf[:, None] + shifts[None, :]
    got = dirty_prices(cb, grid)
    assert got.shape == (cb.n, 7)
    for s in range(7):
        assert np.allclose(got[:, s], dirty_prices(cb, grid[:, s]), rtol=1e-13, atol=0)
    assert np.all(np.diff(got, axis=1) < 0)  # price strictly falls as yield rises


def test_deterministic(portfolio):
    _, _, _, yf, cb = portfolio
    assert np.array_equal(dirty_prices(cb, yf), dirty_prices(cb, yf))


def test_compiled_arrays_are_read_only(portfolio):
    cb = portfolio[4]
    for a in (cb.t, cb.cf, cb.accrued, cb.m):
        with pytest.raises(ValueError):
            a[0] = 1.0


# ---- validation -------------------------------------------------------------
def test_input_validation(portfolio):
    bonds, settle, ys, yf, cb = portfolio
    with pytest.raises(ValueError):
        compile_bonds([], [])
    with pytest.raises(ValueError):
        compile_bonds(bonds[:2], settle[:1])
    with pytest.raises(ValueError):
        dirty_prices(cb, yf[:-1])                      # wrong length
    with pytest.raises(ValueError):
        dirty_prices(cb, np.where(np.arange(cb.n) == 0, np.nan, yf))
    bad = yf.copy()
    bad[5] = -cb.m[5]                                  # yield == -m
    with pytest.raises(ValueError):
        dirty_prices(cb, bad)
    with pytest.raises(ValueError):
        yields_from_prices(cb, np.zeros(cb.n))         # non-positive prices
    with pytest.raises(ValueError):
        yields_from_prices(cb, np.full(cb.n, 1e-60))   # below solvable range
    with pytest.raises(ValueError):
        risk_measures_batch(cb, np.tile(yf[:, None], (1, 2)))


def test_bad_settlement_propagates_from_reference_logic():
    b = Bond(D(100), D("0.05"), 2, date(2025, 6, 15), date(2030, 6, 15), bdc=B.UNADJUSTED)
    with pytest.raises(ValueError):
        compile_bonds([b], [date(2025, 1, 1)])         # before issue
    with pytest.raises(ValueError):
        compile_bonds([b], [date(2030, 6, 15)])        # at maturity


# ---- property-based parity on arbitrary bonds -------------------------------
bond_strategy = st.builds(
    lambda freq, years, cpn, dc, bdc, off, issue_off: (
        Bond(
            D(100), D(cpn) / 10000, freq,
            date(2025, 6, 15) + timedelta(days=issue_off),
            date(2025 + years, 6, 15), dc, bdc,
        ),
        off,
    ),
    freq=st.sampled_from([1, 2, 4, 12]),
    years=st.integers(1, 25),
    cpn=st.integers(50, 1200),
    dc=st.sampled_from(list(DayCount)),
    bdc=st.sampled_from(list(B)),
    off=st.floats(0, 1),
    issue_off=st.integers(0, 300),
)


@settings(max_examples=120, deadline=None)
@given(items=st.lists(bond_strategy, min_size=1, max_size=6), yb=st.integers(-200, 2500))
def test_parity_on_random_bonds(items, yb):
    bonds = [b for b, _ in items]
    sett = [b.issue_date + timedelta(days=int(((b.maturity_date - b.issue_date).days - 1) * off)) for b, off in items]
    y = D(yb) / 10000
    got = dirty_prices(compile_bonds(bonds, sett), np.full(len(bonds), float(y)))
    for g, b, s in zip(got, bonds, sett):
        assert rel_err(g, dirty_price(b, s, y)) < REL