"""Registered preparation targets and the additional ideal-state diagnostic."""

import numpy as np

from .metrics import process_fidelity, reverse_qubit_axes, state_fidelity
from .qiskit_diagnostics import UnsupportedCircuit, ideal_core, load_entry

STATE_SPECS = {
    "02": {"num_qubits": 3, "target": {"110": 1, "001": -1},
           "goal": "Prepare (|110⟩ − |001⟩)/√2, in the declared q0-first logical basis.",
           "note": "Original Qiskit ket labels |011⟩ and |100⟩ use q2 first."},
    "16": {"num_qubits": 2, "target": {"00": 1, "11": 1},
           "goal": "Prepare the Bell state (|00⟩ + |11⟩)/√2."},
    "17": {"num_qubits": 3, "target": {"000": 1, "111": 1},
           "goal": "Prepare the three-qubit GHZ state (|000⟩ + |111⟩)/√2."},
    "19": {"num_qubits": 5, "target": {"00110": 1, "00101": 1},
           "native_prompt_target": {"01100": 1, "10100": 1},
           "goal": "Prepare (|00110⟩ + |00101⟩)/√2, in the declared q0-first logical basis.",
           "note": "Original canonical circuit reverses the classical measurement mapping. Its physical state "
                   "matches the written labels in q0-first order. A separate diagnostic interprets those labels "
                   "in Qiskit's native q4-first order."},
    "24": {"num_qubits": 4, "target": {"1000": 1, "0100": 1, "0010": 1, "0001": 1},
           "goal": "Prepare the positive four-qubit W state with equal amplitudes on all one-excitation strings."},
    "36": {"num_qubits": 2, "initial": {"00": 1, "11": 1}, "target": {"00": 1},
           "goal": "Uncompute a supplied Bell state (|00⟩ + |11⟩)/√2 to |00⟩. "
                   "The evaluator supplies the initial state."},
}


def vector(qubits: int, coefficients: dict[str, int] | None = None) -> np.ndarray:
    values = np.zeros(2**qubits, dtype=complex)
    for bits, amplitude in (coefficients or {"0" * qubits: 1}).items():
        if len(bits) != qubits:
            raise ValueError("Basis bitstring has the wrong width.")
        values[int(bits, 2)] = amplitude
    return values / np.linalg.norm(values)


def distribution_similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.clip(1 - 0.5 * np.abs(abs(a)**2 - abs(b)**2).sum(), 0, 1))


def qiskit_state(circuit, inputs: np.ndarray, qubits: int, limit: int) -> tuple[np.ndarray, bool]:
    from qiskit.quantum_info import Statevector

    core, removed = ideal_core(circuit, limit)
    if core.num_qubits != qubits:
        raise UnsupportedCircuit("qubit_count_mismatch")
    initial = Statevector(reverse_qubit_axes(inputs, qubits))
    output = initial.evolve(core).data
    return reverse_qubit_axes(output, qubits), removed


def evaluate_state(payload: dict) -> dict:
    problem = payload["problem"]
    spec = STATE_SPECS[problem["task_id"]]
    n = spec["num_qubits"]
    limit = payload["max_exact_qubits"]
    initial = vector(n, spec.get("initial"))
    target = vector(n, spec["target"])
    name = problem["entry_point"]
    try:
        reference, _ = qiskit_state(load_entry(problem["canonical_solution"], name)(), initial, n, limit)
        reference_score = state_fidelity(target, reference)
        if reference_score < 1 - 1e-8:
            return {"state_status": "reference_mismatch", "canonical_target_fidelity": reference_score}
    except Exception as exc:
        return {"state_status": "reference_extraction_failure", "state_detail": str(exc)[:320]}
    try:
        state, removed = qiskit_state(load_entry(payload["code"], name)(), initial, n, limit)
        score = state_fidelity(target, state)
    except UnsupportedCircuit as exc:
        return {"state_status": str(exc)}
    except Exception as exc:
        return {"state_status": "state_extraction_failure", "state_detail": f"{type(exc).__name__}: {str(exc)[:320]}"}
    result = {"state_status": "ok_terminal_removed" if removed else "ok",
              "state_fidelity": score, "canonical_target_fidelity": reference_score,
              "measurement_distribution_similarity": distribution_similarity(target, state)}
    if spec.get("native_prompt_target"):
        result["qiskit_literal_prompt_state_fidelity"] = state_fidelity(vector(n, spec["native_prompt_target"]), state)
    return result


def ghz_demo() -> dict:
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Operator, Statevector

    chain, star = QuantumCircuit(4), QuantumCircuit(4)
    for circuit, controls in ((chain, [0, 1, 2]), (star, [0, 0, 0])):
        circuit.h(0)
        for control, target in zip(controls, range(1, 4)):
            circuit.cx(control, target)
    bell_plus = vector(2, {"00": 1, "11": 1})
    bell_minus = vector(2, {"00": 1, "11": -1})
    return {
        "kind": "controlled_demonstration", "qubits": 4,
        "state_fidelity": state_fidelity(Statevector.from_instruction(chain).data,
                                         Statevector.from_instruction(star).data),
        "process_fidelity": process_fidelity(Operator(chain).data, Operator(star).data),
        "bell_opposite_phase_state_fidelity": state_fidelity(bell_plus, bell_minus),
        "bell_measurement_similarity": distribution_similarity(bell_plus, bell_minus),
    }


def extend_run(run_id: str, parent_id: str, config: dict) -> None:
    from .audit import load_tasks
    from .experiment import directories, evaluate, initialize, save_evaluations, write_raw
    from .io import read_json, read_jsonl, sha256, write_json
    from .isolated_runner import image_metadata, require_image, run_worker

    parent, _ = directories(parent_id)
    old_manifest = read_json(parent / "manifest.json")
    if old_manifest["mode"] not in {"upstream-replay", "fresh-baseline", "fixture-smoke"}:
        raise ValueError("State extension needs a parent run with original outcomes.")
    carried = {"dataset_variant", "samples_per_task", "seed", "temperature"}
    config = {**config, **{key: old_manifest["configuration"][key] for key in carried}}
    manifest = initialize(run_id, "state-extension", config, parent=parent_id)
    tasks = load_tasks(config["dataset_variant"])
    parent_raw = parent / "raw_generations/samples.jsonl"
    parent_scores = parent / "evaluations/original.jsonl"
    hashes = {"raw_generations": sha256(parent_raw), "evaluation/original": sha256(parent_scores)}
    if any(old_manifest["artifact_hashes"][key] != value for key, value in hashes.items()):
        raise ValueError("The parent raw or original-evaluation artifact has changed.")
    if manifest.get("parent_hashes", hashes) != hashes:
        raise ValueError("The parent run differs from the original state-extension input.")
    manifest["parent_hashes"] = hashes
    manifest["state_specs"] = STATE_SPECS
    manifest["fixture"] = old_manifest["mode"] == "fixture-smoke"
    selected = [{**row, "run_id": run_id, "parent_run": parent_id}
                for row in read_jsonl(parent_raw) if row["task_id"] in STATE_SPECS]
    if not selected:
        raise ValueError("The saved parent has no preparation task samples.")
    write_raw(run_id, selected)
    key = lambda row: (row["model"], row["framework"], row["task_id"], row["sample_index"])
    by_key = {key(row): row for row in read_jsonl(parent_scores)}
    diagnostics = evaluate(manifest, selected, "state-extension", lambda row: {"problem": tasks[row["task_id"]]},
                           publish=False)
    merged = []
    for state in diagnostics:
        original = by_key[key(state)]
        status = state["state_status"]
        if status == "not_evaluated":
            status = state["runtime_status"]
        if status == "not_attempted":
            status = "generation_error" if state["generation_status"] != "ok" else "extraction_not_attempted"
        joined = {**original, "run_id": run_id, "parent_run": parent_id,
                  "state_status": status, "state_fidelity": state["state_fidelity"],
                  "state_evaluation_seconds": state["elapsed_seconds"], "state_seed": state["seed"],
                  "state_container_seconds": state.get("container_elapsed_seconds"),
                  "original_diagnostic_path": original.get("diagnostic_path"),
                  "diagnostic_path": state.get("diagnostic_path"),
                  "canonical_target_fidelity": state.get("canonical_target_fidelity"),
                  "qiskit_literal_prompt_state_fidelity": state.get("qiskit_literal_prompt_state_fidelity"),
                  "measurement_distribution_similarity": state.get("measurement_distribution_similarity")}
        merged.append(joined)
    run, _ = directories(run_id)
    ghz_path = run / "evaluations/ghz.json"
    if not ghz_path.exists():
        if "qiskit" not in manifest["images"]:
            manifest["images"]["qiskit"] = image_metadata(config["images"]["qiskit"])
        ghz = run_worker(require_image(manifest["images"]["qiskit"]), {"mode": "ghz", "timeout": 25})
        for field, expected in (("state_fidelity", 1), ("process_fidelity", 0.0625),
                                ("bell_opposite_phase_state_fidelity", 0), ("bell_measurement_similarity", 1)):
            if field not in ghz or not np.isclose(ghz[field], expected, atol=1e-12):
                raise RuntimeError(f"Controlled demonstration failed: {ghz}")
        write_json(ghz_path, ghz)
    manifest["artifact_hashes"]["ghz"] = sha256(ghz_path)
    save_evaluations(manifest, "state-extension", merged)
