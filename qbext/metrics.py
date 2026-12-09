"""Quantum fidelity and HumanEval-style estimates."""

from math import prod

import numpy as np
from numpy.typing import ArrayLike


def pass_at_k(n: int, c: int, k: int) -> float | None:
    if not 0 <= c <= n or k < 1:
        raise ValueError("Expected 0 <= c <= n and k >= 1.")
    if k > n:
        return None
    if n - c < k:
        return 1.0
    return 1.0 - prod(1.0 - k / i for i in range(n - c + 1, n + 1))


def state_fidelity(reference: ArrayLike, generated: ArrayLike) -> float:
    a, b = (np.asarray(value, dtype=complex) for value in (reference, generated))
    if a.shape != b.shape or a.ndim != 1 or not a.size:
        raise ValueError("Statevectors must have identical one-dimensional shapes.")
    if any(not np.isclose(np.linalg.norm(state), 1.0, rtol=0, atol=1e-6) for state in (a, b)):
        raise ValueError("Statevectors must be normalized.")
    return float(np.clip(abs(np.vdot(a, b)) ** 2, 0, 1))


def process_fidelity(reference: ArrayLike, generated: ArrayLike) -> float:
    a, b = (np.asarray(value, dtype=complex) for value in (reference, generated))
    if a.shape != b.shape or a.ndim != 2 or a.shape[0] != a.shape[1] or not a.size:
        raise ValueError("Operators must be square and have identical dimensions.")
    return float(np.clip(abs(np.vdot(a, b) / a.shape[0]) ** 2, 0, 1))


def reverse_qubit_axes(array: ArrayLike, qubits: int) -> np.ndarray:
    """Convert Qiskit's native basis to q0-first order for vectors or matrices."""
    value = np.asarray(array)
    if value.ndim not in (1, 2) or value.shape != (2**qubits,) * value.ndim:
        raise ValueError("Array shape does not match its qubit count.")
    axes = tuple(axis for side in range(value.ndim)
                 for axis in range((side + 1) * qubits - 1, side * qubits - 1, -1))
    return value.reshape((2,) * len(axes)).transpose(axes).reshape(value.shape)


def task_interval(values: list[float], seed: int) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    rng = np.random.default_rng(seed)
    means = rng.choice(values, size=(5000, len(values)), replace=True).mean(axis=1)
    low, high = np.quantile(means, [0.025, 0.975])
    return float(low), float(high)
