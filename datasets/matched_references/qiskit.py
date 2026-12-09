"""Native reference circuits for the registered matched-Qiskit tasks."""

from math import acos, pi, sqrt

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit.library import UnitaryGate


def measure(circuit):
    circuit.measure(range(circuit.num_qubits), range(circuit.num_qubits))
    return circuit


def generate_quantum_state_qubit3():
    qc = QuantumCircuit(3, 3)
    qc.h(2)
    qc.x(1)
    qc.cx(2, 1)
    qc.cx(1, 0)
    qc.z(2)
    return measure(qc)


def Bell_State():
    qc = QuantumCircuit(2, 2)
    qc.h(0)
    qc.cx(0, 1)
    return measure(qc)


def GHZ():
    qc = QuantumCircuit(3, 3)
    qc.h(0)
    qc.cx(0, 1)
    qc.cx(1, 2)
    return measure(qc)


def generate_quantum_state_qubit5():
    qc = QuantumCircuit(5, 5)
    qc.x(2)
    qc.h(3)
    qc.cx(3, 4)
    qc.x(4)
    return measure(qc)


def W_State_4():
    qc = QuantumCircuit(4, 4)
    qc.x(0)
    for wire in range(3):
        angle = acos(1 / sqrt(4 - wire))
        c, s = np.cos(angle), np.sin(angle)
        qc.append(UnitaryGate([[1, 0, 0, 0], [0, c, -s, 0],
                               [0, s, c, 0], [0, 0, 0, 1]]), [wire, wire + 1])
    return measure(qc)


def reverse_state_preparation_bell():
    qc = QuantumCircuit(2, 2)
    qc.cx(0, 1)
    qc.h(0)
    return measure(qc)


def decompose_CNOT():
    qc = QuantumCircuit(2)
    qc.h(1)
    qc.cz(0, 1)
    qc.h(1)
    return qc


def U_gate_decompose(theta, phi, lam):
    qc = QuantumCircuit(1)
    qc.rz(lam, 0)
    qc.sx(0)
    qc.rz(theta + pi, 0)
    qc.sx(0)
    qc.rz(phi + pi, 0)
    return qc


def Toffoli_gate_decompose():
    qc = QuantumCircuit(3)
    h = lambda: (qc.rz(pi / 2, 2), qc.sx(2), qc.rz(pi / 2, 2))
    h()
    qc.cx(1, 2)
    qc.rz(-pi / 4, 2)
    qc.cx(0, 2)
    qc.rz(pi / 4, 2)
    qc.cx(1, 2)
    qc.rz(-pi / 4, 2)
    qc.cx(0, 2)
    qc.rz(pi / 4, 1)
    qc.rz(pi / 4, 2)
    h()
    qc.cx(0, 1)
    qc.rz(pi / 4, 0)
    qc.rz(-pi / 4, 1)
    qc.cx(0, 1)
    return qc
