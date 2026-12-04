"""Determinism: the same input must give byte-identical output.

Checked three ways:
1. twice in one process (no hidden state, no iteration-order dependence);
2. under a hostile global Decimal context (the engine owns its own 40-digit context);
3. in separate Python processes with different PYTHONHASHSEEDs, hashing every output.

The pipeline covers the exact Decimal engine, the NumPy batch engine, and the seeded
bootstrap in the elasticity module.
"""

import hashlib
import os
import subprocess
import sys
from decimal import ROUND_DOWN, Context, localcontext
from pathlib import Path

import numpy as np

from bondengine.batch import clean_prices, compile_bonds, dirty_prices, risk_measures_batch
from bondengine.elasticity import fit_constant_elasticity
from bondengine.pricing import accrued_interest, clean_price, dirty_price, risk_measures
from bondengine.sample_data import random_bonds, synthetic_demand

SRC = Path(__file__).resolve().parents[1] / "src"


def reference_strings(bonds, settle, ys) -> list[str]:
    out = []
    for b, s, y in zip(bonds, settle, ys):
        out += [str(dirty_price(b, s, y)), str(clean_price(b, s, y)), str(accrued_interest(b, s))]
        out.append(repr(risk_measures(b, s, y)))
    return out


def pipeline_digest() -> str:
    bonds, settle, ys = random_bonds(80, seed=3)
    h = hashlib.sha256()
    for line in reference_strings(bonds, settle, ys):
        h.update(line.encode())
    yf = np.array([float(y) for y in ys])
    cb = compile_bonds(bonds, settle)
    h.update(dirty_prices(cb, yf).tobytes())
    h.update(clean_prices(cb, yf).tobytes())
    r = risk_measures_batch(cb, yf)
    for arr in (r.macaulay_duration, r.modified_duration, r.convexity, r.dv01):
        h.update(arr.tobytes())
    h.update(repr(fit_constant_elasticity(synthetic_demand())).encode())
    return h.hexdigest()


def test_same_input_twice_in_one_process_is_byte_identical():
    assert pipeline_digest() == pipeline_digest()


def test_result_does_not_depend_on_callers_global_decimal_context():
    bonds, settle, ys = random_bonds(40, seed=5)  # inputs built under the normal context
    normal = reference_strings(bonds, settle, ys)
    with localcontext(Context(prec=5, rounding=ROUND_DOWN)):
        hostile = reference_strings(bonds, settle, ys)
    assert hostile == normal


def test_identical_across_processes_and_hash_seeds():
    here = pipeline_digest()
    for seed in ("0", "12345"):
        env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(SRC)}
        out = subprocess.run(
            [sys.executable, str(Path(__file__).resolve())],
            env=env, capture_output=True, text=True, check=True, timeout=120,
        ).stdout.strip()
        assert out == here, f"digest differs with PYTHONHASHSEED={seed}"


if __name__ == "__main__":
    print(pipeline_digest())    