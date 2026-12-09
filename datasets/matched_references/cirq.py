"""Native references using explicit zero-based Cirq LineQubits."""

from math import acos, pi, sqrt

import cirq
import numpy as np


def generate_quantum_state_qubit3():
    q = cirq.LineQubit.range(3)
    return cirq.Circuit(cirq.H(q[2]), cirq.X(q[1]), cirq.CNOT(q[2], q[1]),
                        cirq.CNOT(q[1], q[0]), cirq.Z(q[2]), cirq.measure(*q))


def Bell_State():
    q = cirq.LineQubit.range(2)
    return cirq.Circuit(cirq.H(q[0]), cirq.CNOT(*q), cirq.measure(*q))


def GHZ():
    q = cirq.LineQubit.range(3)
    return cirq.Circuit(cirq.H(q[0]), cirq.CNOT(q[0], q[1]), cirq.CNOT(q[1], q[2]), cirq.measure(*q))


def generate_quantum_state_qubit5():
    q = cirq.LineQubit.range(5)
    return cirq.Circuit(cirq.X(q[2]), cirq.H(q[3]), cirq.CNOT(q[3], q[4]),
                        cirq.X(q[4]), cirq.measure(*q))


def W_State_4():
    q = cirq.LineQubit.range(4)
    circuit = cirq.Circuit(cirq.X(q[0]))
    for wire in range(3):
        angle = acos(1 / sqrt(4 - wire))
        c, s = np.cos(angle), np.sin(angle)
        circuit.append(cirq.MatrixGate(np.array([[1, 0, 0, 0], [0, c, s, 0],
                                                 [0, -s, c, 0], [0, 0, 0, 1]]))
                       .on(q[wire], q[wire + 1]))
    circuit.append(cirq.measure(*q))
    return circuit


def reverse_state_preparation_bell():
    q = cirq.LineQubit.range(2)
    return cirq.Circuit(cirq.CNOT(*q), cirq.H(q[0]), cirq.measure(*q))


def decompose_CNOT():
    a, b = cirq.LineQubit.range(2)
    return cirq.Circuit(cirq.H(b), cirq.CZ(a, b), cirq.H(b))


def U_gate_decompose(theta, phi, lam):
    q = cirq.LineQubit(0)
    sx = cirq.X**0.5
    return cirq.Circuit(cirq.rz(lam)(q), sx(q), cirq.rz(theta + pi)(q), sx(q), cirq.rz(phi + pi)(q))


def Toffoli_gate_decompose():
    a, b, c = cirq.LineQubit.range(3)
    sx = cirq.X**0.5
    h = [cirq.rz(pi / 2)(c), sx(c), cirq.rz(pi / 2)(c)]
    return cirq.Circuit(
        h, cirq.CNOT(b, c), cirq.rz(-pi / 4)(c), cirq.CNOT(a, c),
        cirq.rz(pi / 4)(c), cirq.CNOT(b, c), cirq.rz(-pi / 4)(c), cirq.CNOT(a, c),
        cirq.rz(pi / 4)(b), cirq.rz(pi / 4)(c), h, cirq.CNOT(a, b),
        cirq.rz(pi / 4)(a), cirq.rz(-pi / 4)(b), cirq.CNOT(a, b),
    )
