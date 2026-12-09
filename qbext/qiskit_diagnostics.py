"""Implementation-independent ideal-circuit diagnostics for the original arm."""

import numpy as np

from .metrics import process_fidelity


class UnsupportedCircuit(ValueError):
    pass


def check_nested(circuit, *, top_level: bool = False) -> None:
    for item in circuit.data:
        gate = item.operation
        if gate.condition is not None or gate.name in {"if_else", "while_loop", "for_loop", "switch_case"}:
            raise UnsupportedCircuit("dynamic_classical_control")
        if gate.name in {"reset", "initialize", "kraus", "superop", "quantum_channel"}:
            raise UnsupportedCircuit("reset_or_channel")
        if gate.name == "measure" and not top_level:
            raise UnsupportedCircuit("mid_circuit_measurement")
        if gate.definition is not None:
            check_nested(gate.definition)


def ideal_core(circuit, max_qubits: int):
    from qiskit import QuantumCircuit

    if not isinstance(circuit, QuantumCircuit):
        raise UnsupportedCircuit("not_quantum_circuit")
    if circuit.num_qubits > max_qubits:
        raise UnsupportedCircuit("max_exact_qubits")
    if circuit.num_parameters:
        raise UnsupportedCircuit("unbound_parameters")
    check_nested(circuit, top_level=True)
    core = circuit.remove_final_measurements(inplace=False)
    for item in core.data:
        name = item.operation.name
        if name == "measure":
            raise UnsupportedCircuit("mid_circuit_measurement")
    return core, len(core.data) != len(circuit.data)


def circuit_args(task_id: str) -> list[tuple]:
    if task_id == "04":
        import networkx as nx

        graph = nx.Graph([(0, 3), (0, 4), (1, 3), (1, 4), (2, 3), (2, 4)])
        return [(graph, np.array([0.81069872, 2.2067517, 0.83830696, 2.15579759, 0.37060699]),
                 np.array([2.42068091, 6.1575306, 2.2453419, 3.85060091, 6.137845]))]
    if task_id == "06":
        from qiskit import QuantumCircuit

        plus = QuantumCircuit(1)
        plus.h(0)
        return [(plus,)]
    if task_id == "29":
        return [(1, 1), (1, 0)]
    if task_id in {"39", "40", "41"}:
        return [(np.ones(2 if task_id == "39" else 8),)]
    if task_id == "42":
        return [(0.4, 0.8, 1.2), (1.1, -0.6, 0.25), (2.7, 0.15, -1.0)]
    return [()]


def load_entry(code: str, name: str):
    namespace = {"__name__": "__qbext_candidate__"}
    exec(compile(code, "<candidate>", "exec"), namespace)
    return namespace[name]


def original_process(problem: dict, code: str, limit: int) -> dict:
    from qiskit.quantum_info import Operator

    task = problem["task_id"]
    if task == "38":
        return {"process_status": "pennylane_ml_callable"}
    try:
        reference = load_entry(problem["canonical_solution"], problem["entry_point"])
        candidate = load_entry(code, problem["entry_point"])
        scores = []
        stripped = False
        for ref_args, gen_args in zip(circuit_args(task), circuit_args(task)):
            ref, ref_stripped = ideal_core(reference(*ref_args), limit)
            gen, gen_stripped = ideal_core(candidate(*gen_args), limit)
            if ref.num_qubits != gen.num_qubits:
                raise UnsupportedCircuit("qubit_count_mismatch")
            a, b = (Operator(circuit) for circuit in (ref, gen))
            if not a.is_unitary() or not b.is_unitary():
                raise UnsupportedCircuit("nonunitary_operator")
            scores.append(process_fidelity(a.data, b.data))
            stripped |= ref_stripped or gen_stripped
    except UnsupportedCircuit as exc:
        return {"process_status": str(exc)}
    except Exception as exc:
        return {"process_status": "process_extraction_failure",
                "process_detail": f"{type(exc).__name__}: {str(exc)[:320]}"}
    return {"process_status": "ok_unitary_core" if stripped else "ok_unitary",
            "process_fidelity": float(np.mean(scores)), "process_cases": len(scores)}
