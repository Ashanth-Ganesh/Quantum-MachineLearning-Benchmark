from math import comb

import numpy as np
import pytest

from qbext.metrics import pass_at_k, process_fidelity, reverse_qubit_axes, state_fidelity
from qbext.state_fidelity import distribution_similarity, vector


def test_pass_at_k_matches_combinatorial_estimator():
    for n in range(1, 20):
        for c in range(n + 1):
            for k in range(1, n + 1):
                assert pass_at_k(n, c, k) == pytest.approx(1 - comb(n - c, k) / comb(n, k))
    assert pass_at_k(4, 4, 5) is None
    assert pass_at_k(5, 1, 5) == 1
    assert pass_at_k(5, 0, 5) == 0
    with pytest.raises(ValueError):
        pass_at_k(5, 6, 1)


def test_state_metrics_are_phase_aware():
    plus = vector(2, {"00": 1, "11": 1})
    minus = vector(2, {"00": 1, "11": -1})
    assert state_fidelity(plus, plus) == pytest.approx(1)
    assert state_fidelity(plus, 1j * plus) == pytest.approx(1)
    assert state_fidelity(plus, minus) == pytest.approx(0, abs=1e-14)
    assert distribution_similarity(plus, minus) == 1
    with pytest.raises(ValueError):
        state_fidelity(plus, vector(3))
    with pytest.raises(ValueError):
        state_fidelity(plus, 2 * minus)


def test_process_fidelity_is_global_phase_invariant():
    assert process_fidelity(np.eye(4), 1j * np.eye(4)) == pytest.approx(1)
    assert process_fidelity(np.eye(2), np.diag([1, -1])) == pytest.approx(0)
    with pytest.raises(ValueError):
        process_fidelity(np.eye(4), np.eye(2))


def test_explicit_qiskit_bit_order():
    assert np.array_equal(reverse_qubit_axes(vector(3, {"001": 1}), 3), vector(3, {"100": 1}))
    assert np.array_equal(reverse_qubit_axes(vector(3, {"100": 1}), 3), vector(3, {"001": 1}))
    native_cx = np.eye(4)[:, [0, 3, 2, 1]]
    logical_cx = reverse_qubit_axes(native_cx, 2)
    assert np.array_equal(logical_cx @ vector(2, {"10": 1}), vector(2, {"11": 1}))
    assert np.array_equal(logical_cx @ vector(2, {"01": 1}), vector(2, {"01": 1}))
