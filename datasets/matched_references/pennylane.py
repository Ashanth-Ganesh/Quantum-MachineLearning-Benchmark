"""Native reference QuantumScripts with explicit ordered terminal probabilities."""

from math import acos, pi, sqrt

import numpy as np
import pennylane as qml


def measured(gates, qubits):
    return qml.tape.QuantumScript(gates, [qml.probs(wires=list(range(qubits)))])


def generate_quantum_state_qubit3():
    return measured([qml.Hadamard(2), qml.PauliX(1), qml.CNOT([2, 1]),
                     qml.CNOT([1, 0]), qml.PauliZ(2)], 3)


def Bell_State():
    return measured([qml.Hadamard(0), qml.CNOT([0, 1])], 2)


def GHZ():
    return measured([qml.Hadamard(0), qml.CNOT([0, 1]), qml.CNOT([1, 2])], 3)


def generate_quantum_state_qubit5():
    return measured([qml.PauliX(2), qml.Hadamard(3), qml.CNOT([3, 4]), qml.PauliX(4)], 5)


def W_State_4():
    gates = [qml.PauliX(0)]
    for wire in range(3):
        angle = acos(1 / sqrt(4 - wire))
        c, s = np.cos(angle), np.sin(angle)
        matrix = [[1, 0, 0, 0], [0, c, s, 0], [0, -s, c, 0], [0, 0, 0, 1]]
        gates.append(qml.QubitUnitary(np.asarray(matrix), [wire, wire + 1]))
    return measured(gates, 4)


def reverse_state_preparation_bell():
    return measured([qml.CNOT([0, 1]), qml.Hadamard(0)], 2)


def decompose_CNOT():
    return qml.tape.QuantumScript([qml.Hadamard(1), qml.CZ([0, 1]), qml.Hadamard(1)])


def U_gate_decompose(theta, phi, lam):
    return qml.tape.QuantumScript([qml.RZ(lam, 0), qml.SX(0), qml.RZ(theta + pi, 0),
                                   qml.SX(0), qml.RZ(phi + pi, 0)])


def Toffoli_gate_decompose():
    def h():
        return [qml.RZ(pi / 2, 2), qml.SX(2), qml.RZ(pi / 2, 2)]

    return qml.tape.QuantumScript([
        *h(), qml.CNOT([1, 2]), qml.RZ(-pi / 4, 2), qml.CNOT([0, 2]),
        qml.RZ(pi / 4, 2), qml.CNOT([1, 2]), qml.RZ(-pi / 4, 2), qml.CNOT([0, 2]),
        qml.RZ(pi / 4, 1), qml.RZ(pi / 4, 2), *h(), qml.CNOT([0, 1]),
        qml.RZ(pi / 4, 0), qml.RZ(-pi / 4, 1), qml.CNOT([0, 1]),
    ])
