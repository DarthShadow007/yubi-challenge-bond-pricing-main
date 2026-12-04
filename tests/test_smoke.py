import numpy as np

import bondengine


def test_package_imports():
    assert bondengine.__version__ == "0.1.0"


def test_numpy_available():
    assert float(np.float64(1.0) + 1.0) == 2.0
