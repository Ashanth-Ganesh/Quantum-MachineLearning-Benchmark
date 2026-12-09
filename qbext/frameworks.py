"""Native circuit contracts and shared mathematical targets for three libraries."""

from collections import Counter
from math import cos, sin

import numpy as np

from .metrics import process_fidelity, reverse_qubit_axes, state_fidelity
from .qiskit_diagnostics import UnsupportedCircuit, ideal_core, load_entry
from .state_fidelity import distribution_similarity, vector


def qiskit_operator(circuit, qubits: int, measured: bool) -> tuple[np.ndarray, list[str]]:
    from qiskit.quantum_info import Operator

    core, _ = ideal_core(circuit, qubits)
    if core.num_qubits != qubits:
        raise UnsupportedCircuit("qubit_count_mismatch")
    mapping = sorted((circuit.find_bit(item.qubits[0]).index, circuit.find_bit(item.clbits[0]).index)
                     for item in circuit.data if item.operation.name == "measure")
    required = [(i, i) for i in range(qubits)] if measured else []
    if mapping != required or (measured and circuit.num_clbits != qubits):
        raise UnsupportedCircuit("measurement_contract")
    matrix = reverse_qubit_axes(Operator(core).data, qubits)
    return matrix, [item.operation.name for item in core.data if item.operation.name != "barrier"]


def cirq_gate_name(operation) -> str:
    import cirq

    gate = operation.gate
    if isinstance(gate, cirq.HPowGate) and np.isclose(gate.exponent % 2, 1):
        return "h"
    if isinstance(gate, cirq.CZPowGate) and np.isclose(gate.exponent % 2, 1):
        return "cz"
    if isinstance(gate, cirq.CXPowGate) and np.isclose(gate.exponent % 2, 1):
        return "cx"
    if isinstance(gate, cirq.XPowGate) and np.isclose(gate.exponent % 2, 0.5):
        return "sx"
    if isinstance(gate, cirq.Rz):
        return "rz"
    return str(gate)


def cirq_operator(circuit, qubits: int, measured: bool) -> tuple[np.ndarray, list[str]]:
    import cirq

    if not isinstance(circuit, cirq.AbstractCircuit):
        raise UnsupportedCircuit("expected_cirq_circuit")
    wires = list(cirq.LineQubit.range(qubits))
    if circuit.all_qubits() - set(wires):
        raise UnsupportedCircuit("invalid_wire_index")
    if cirq.is_parameterized(circuit):
        raise UnsupportedCircuit("unbound_parameters")
    if not circuit.are_all_measurements_terminal():
        raise UnsupportedCircuit("mid_circuit_measurement")
    measurements, gates = [], []
    for op in circuit.all_operations():
        if cirq.is_measurement(op):
            measurements.append(op)
        else:
            gates.append(op)
    if measured:
        if (len(measurements) != 1 or list(measurements[0].qubits) != wires
                or not isinstance(measurements[0].gate, cirq.MeasurementGate)
                or any(measurements[0].gate.invert_mask) or measurements[0].gate.confusion_map):
            raise UnsupportedCircuit("measurement_contract")
    elif measurements:
        raise UnsupportedCircuit("measurement_contract")
    if any(not cirq.has_unitary(op) for op in gates):
        raise UnsupportedCircuit("nonunitary_operation")
    ideal = cirq.Circuit(gates)
    return ideal.unitary(qubit_order=wires), [cirq_gate_name(op) for op in gates]


def pennylane_operator(circuit, qubits: int, measured: bool) -> tuple[np.ndarray, list[str]]:
    import pennylane as qml
    from pennylane.measurements import ProbabilityMP

    if not isinstance(circuit, qml.tape.QuantumScript):
        raise UnsupportedCircuit("expected_pennylane_quantumscript")
    wires = list(range(qubits))
    if set(circuit.wires) - set(wires):
        raise UnsupportedCircuit("invalid_wire_index")
    if measured:
        measurements = circuit.measurements
        if (len(measurements) != 1 or not isinstance(measurements[0], ProbabilityMP)
                or list(measurements[0].wires) != wires or measurements[0].obs is not None):
            raise UnsupportedCircuit("measurement_contract")
    elif circuit.measurements:
        raise UnsupportedCircuit("measurement_contract")
    if any(isinstance(op, qml.operation.Channel) or op.name in {"MidMeasureMP", "Reset", "StatePrep", "BasisState"}
           for op in circuit.operations):
        raise UnsupportedCircuit("nonunitary_operation")
    types = {"Hadamard": "h", "CZ": "cz", "CNOT": "cx", "SX": "sx", "RZ": "rz"}
    core = qml.tape.QuantumScript(circuit.operations)
    matrix = qml.matrix(core, wire_order=wires) if circuit.operations else np.eye(2**qubits)
    return np.asarray(matrix), [types.get(op.name, op.name) for op in circuit.operations]


def target_operator(target: str, args: list[float]) -> np.ndarray:
    if target == "cx":
        return np.eye(4)[:, [0, 1, 3, 2]]
    if target == "ccx":
        return np.eye(8)[:, [0, 1, 2, 3, 4, 5, 7, 6]]
    if target == "u":
        theta, phi, lam = args
        return np.array([[cos(theta / 2), -np.exp(1j * lam) * sin(theta / 2)],
                         [np.exp(1j * phi) * sin(theta / 2), np.exp(1j * (phi + lam)) * cos(theta / 2)]])
    raise ValueError(f"Unknown mathematical target {target}.")


ADAPTERS = {"qiskit": qiskit_operator, "cirq": cirq_operator, "pennylane": pennylane_operator}


def evaluate_matched(payload: dict) -> dict:
    spec = payload["matched"]
    n = spec["num_qubits"]
    is_state = spec["output_kind"] == "state"
    metric = "state" if is_state else "process"
    status = metric + "_status"
    metric_field = metric + "_fidelity"
    if n > payload["max_exact_qubits"]:
        return {"runtime_status": "worker_error", status: "max_exact_qubits",
                "error_category": "infrastructure", "error_confidence": "direct"}
    scores, similarities, unexpected_gates = [], [], Counter()
    if is_state:
        initial, target = vector(n, spec.get("initial")), vector(n, spec["target"])
    try:
        adapter = ADAPTERS[payload["framework"]]
        entry = load_entry(payload["code"], spec["entry_point"])
        for args in spec["cases"]:
            matrix, gates = adapter(entry(*args), n, is_state)
            if matrix.shape != (2**n, 2**n) or not np.allclose(
                    matrix.conj().T @ matrix, np.eye(2**n), rtol=0, atol=1e-6):
                raise UnsupportedCircuit("nonunitary_operator")
            if is_state:
                output = matrix @ initial
                scores.append(state_fidelity(target, output))
                similarities.append(distribution_similarity(target, output))
            else:
                scores.append(process_fidelity(target_operator(spec["target_gate"], args), matrix))
                unexpected_gates.update(name for name in gates if name not in spec["allowed_gates"])
    except UnsupportedCircuit as exc:
        return {"matched_semantic_pass": False, "runtime_status": "test_failure", status: str(exc),
                "error_category": "invalid_circuit", "error_confidence": "direct"}
    except Exception as exc:
        label = "api_or_syntax" if isinstance(exc, (NameError, AttributeError, ImportError, TypeError)) else "runtime_error"
        return {"matched_semantic_pass": False, "runtime_status": "runtime_error",
                status: "extraction_failure", "error_category": label, "error_confidence": "heuristic",
                "exception_type": type(exc).__name__, "diagnostic": str(exc)[:2000]}
    passes = min(scores) >= spec["acceptance"]["threshold"] and not unexpected_gates
    result = {"matched_semantic_pass": passes, "runtime_status": "passed" if passes else "test_failure",
              metric_field: float(np.mean(scores)), status: "ok", "minimum_case_fidelity": min(scores),
              "fidelity_cases": len(scores)}
    if is_state:
        result["measurement_distribution_similarity"] = float(np.mean(similarities))
        result["process_status"] = "state_only_task"
    else:
        result["state_status"] = "not_applicable"
    if not passes:
        result["error_category"] = "gate_misuse" if unexpected_gates else "incorrect_semantics"
        result["error_confidence"] = "direct"
        if unexpected_gates:
            result["diagnostic"] = f"Disallowed native gates: {dict(unexpected_gates)}"
    return result


def wire_probe(framework: str) -> dict:
    """Three asymmetric cases catch reversed vector or operator conventions."""
    if framework == "qiskit":
        from qiskit import QuantumCircuit

        q0, q2, cx = QuantumCircuit(3), QuantumCircuit(3), QuantumCircuit(3)
        q0.x(0)
        q2.x(2)
        cx.cx(0, 2)
    elif framework == "cirq":
        import cirq

        a, _, c = cirq.LineQubit.range(3)
        q0, q2, cx = (cirq.Circuit(gate) for gate in (cirq.X(a), cirq.X(c), cirq.CNOT(a, c)))
    else:
        import pennylane as qml

        q0, q2, cx = (qml.tape.QuantumScript([gate]) for gate in (qml.PauliX(0), qml.PauliX(2), qml.CNOT([0, 2])))
    adapter = ADAPTERS[framework]
    tests = []
    for circuit, initial, target in ((q0, "000", "100"), (q2, "000", "001"),
                                     (cx, "100", "101"), (cx, "001", "001")):
        matrix, _ = adapter(circuit, 3, False)
        output = matrix @ vector(3, {initial: 1})
        tests.append({"initial": initial, "expected": target,
                      "fidelity": state_fidelity(vector(3, {target: 1}), output)})
    return {"framework": framework, "tests": tests}
