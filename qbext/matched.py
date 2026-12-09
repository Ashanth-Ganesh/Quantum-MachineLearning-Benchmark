"""Select, validate and evaluate the matched tasks."""

from itertools import product

from .audit import category, load_tasks
from .experiment import directories, evaluate, initialize, raw_row, write_raw
from .io import ROOT, Row, digest, encode, read_json, sha256, write_json
from .isolated_runner import run_worker
from .state_fidelity import STATE_SPECS

FRAMEWORKS = ("qiskit", "cirq", "pennylane")
SPEC_FILE = ROOT / "datasets/matched_tasks.json"
REFERENCE_DIR = ROOT / "datasets/matched_references"
VALIDATION = ROOT / "datasets/matched_validation.json"

CONTRACTS = {
    "qiskit": ("Qiskit 0.46", "from qiskit import QuantumCircuit", "QuantumCircuit",
               "Allocate n classical bits and measure q[i] into c[i] at the end for all i."),
    "cirq": ("Cirq 1.5", "import cirq", "cirq.Circuit",
             "Use one terminal cirq.measure(*q) operation over q = cirq.LineQubit.range(n), in that order."),
    "pennylane": ("PennyLane 0.42", "import pennylane as qml", "qml.tape.QuantumScript",
                  "Return exactly one terminal qml.probs(wires=list(range(n))) measurement."),
}


def specs(config: Row) -> list[Row]:
    tasks = load_tasks(config["dataset_variant"])
    settings = read_json(SPEC_FILE)
    states = set(STATE_SPECS)
    result = []
    for task_id in settings["task_ids"]:
        task = tasks[task_id]
        spec = STATE_SPECS[task_id] if task_id in states else settings["unitary_tasks"][task_id]
        is_state = task_id in states
        qubits = spec["num_qubits"]
        result.append({
            **spec, "task_id": task_id, "category": category(task_id), "entry_point": task["entry_point"],
            "output_kind": "state" if is_state else "unitary", "wire_order": list(range(qubits)),
            "initial_state": spec.get("initial", {"0" * qubits: 1}) if is_state else None,
            "cases": spec.get("cases", [[]]),
            "acceptance": {"metric": "state_fidelity" if is_state else "process_fidelity",
                           "threshold": config["state_threshold"] if is_state else 1 - 1e-8},
            "frameworks": {framework: {"reference_path": f"datasets/matched_references/{framework}.py",
                                        "reference_sha256": sha256(REFERENCE_DIR / f"{framework}.py"),
                                        "prompt": prompt(spec, task["entry_point"], framework, is_state)}
                           for framework in FRAMEWORKS},
            "verified_equivalence": False,
        })
    return result


def prompt(spec: Row, name: str, framework: str, is_state: bool) -> str:
    library, imports, result, measured = CONTRACTS[framework]
    ordering = ("Wire labels are integers 0 to n−1. The displayed logical basis orders them q0, q1, …, "
                "with q0 the most significant position.")
    state = " Inputs start at all zeros." if is_state and "initial" not in spec else ""
    result_contract = f" {measured}" if is_state else " Include no measurements."
    if framework == "cirq" and not is_state:
        result_contract += " Use cirq.LineQubit indices."
    shifts = (" Use only unitary quantum operations before measurement." if is_state else "")
    return f'''{imports}

def {name}({spec.get("signature", "")}) -> {result}:
    """
    Use {library} with n = {spec["num_qubits"]} qubits.
    {spec["goal"]}{state}
    {ordering}
    Return a native {result}.{result_contract}{shifts}
    """
'''


def validation_signature(tasks: list[Row]) -> str:
    return digest(encode({
        "tasks": [{**task, "verified_equivalence": False} for task in tasks],
        "framework_adapter": sha256(ROOT / "qbext/frameworks.py"),
        "qiskit_diagnostics": sha256(ROOT / "qbext/qiskit_diagnostics.py"),
        "metrics": sha256(ROOT / "qbext/metrics.py"),
    }))


def validated_specs(config: Row) -> list[Row]:
    tasks = specs(config)
    validation = read_json(VALIDATION)
    if validation["signature"] != validation_signature(tasks) or not validation["passed"]:
        raise ValueError("Run validate-frameworks for the current matched tasks and adapters first.")
    for task in tasks:
        task["verified_equivalence"] = True
    return tasks


def evaluate_matched_run(manifest: Row, raw: list[Row], *, validating: bool = False) -> list[Row]:
    if manifest["mode"] not in {"multiframework", "framework-fixture-smoke", "framework-validation"}:
        raise ValueError("Matched evaluation requires a matched generation run.")
    config = manifest["configuration"]
    tasks = specs(config) if validating else validated_specs(config)
    pairs = {task["task_id"]: task for task in tasks}
    if set(config["frameworks"]) != set(FRAMEWORKS):
        raise ValueError("Matched comparison requires Qiskit, Cirq and PennyLane.")
    manifest["matched_tasks"] = tasks
    manifest["matched_signature"] = validation_signature(tasks)
    return evaluate(manifest, raw, "multiframework",
                    lambda row: {"matched": pairs[row["task_id"]], "framework": row["framework"]})


def wrong_program(spec: Row, framework: str) -> str:
    n = spec["num_qubits"]
    name = spec["entry_point"]
    args = spec.get("signature", "")
    is_state = spec["output_kind"] == "state"
    imports = CONTRACTS[framework][1]
    if framework == "qiskit":
        body = [f"c = QuantumCircuit({n}, {n if is_state else 0})"]
        if is_state:
            body.append(f"c.measure(range({n}), range({n}))")
        body.append("return c")
    elif framework == "cirq":
        body = [f"return cirq.Circuit(cirq.measure(*cirq.LineQubit.range({n})))"
                if is_state else "return cirq.Circuit()"]
    else:
        body = [f"return qml.tape.QuantumScript([], [qml.probs(wires=list(range({n})))])"
                if is_state else "return qml.tape.QuantumScript()"]
    return imports + f"\ndef {name}({args}):\n    " + "\n    ".join(body)


def fixture_run(run_id: str, config: Row, *, canonical: bool) -> None:
    mode = "framework-validation" if canonical else "framework-fixture-smoke"
    manifest = initialize(run_id, mode, config)
    problems = load_tasks(config["dataset_variant"])
    tasks = specs(config) if canonical else validated_specs(config)
    failure_groups = {"qiskit": {"02", "42"}, "cirq": {"19", "43"}, "pennylane": {"24", "27"}}
    references = {framework: (REFERENCE_DIR / f"{framework}.py").read_text(encoding="utf-8")
                  for framework in FRAMEWORKS}
    raw = []
    for task, framework in product(tasks, FRAMEWORKS):
        task_id = task["task_id"]
        name = task["entry_point"]
        ref = references[framework]
        wrong = wrong_program(task, framework)
        deliberately_unsolved = task_id in failure_groups[framework]
        versions = [(ref, True)] if canonical else [
            (wrong if deliberately_unsolved else ref, not deliberately_unsolved),
            (wrong if deliberately_unsolved else ref + "\n# Equivalent smoke sample.\n", not deliberately_unsolved),
            (f"def {name}(:", False),
            (f"def {name}(*args):\n    raise ValueError('fixture error')", False),
            (wrong, False),
        ]
        for index, (code, expected) in enumerate(versions):
            raw.append({**raw_row(run_id, problems[task_id], config, code, index,
                                  "canonical references" if canonical else "handwritten fixture",
                                  framework=framework, source="canonical" if canonical else "fixture"),
                        "matched_prompt": task["frameworks"][framework]["prompt"], "expected": expected})
    write_raw(run_id, raw)
    rows = evaluate_matched_run(manifest, raw, validating=canonical)
    mismatches = [(r["task_id"], r["framework"], r["sample_index"],
                   r["runtime_status"], r["state_status"], r["process_status"])
                  for sample, r in zip(raw, rows) if r["matched_semantic_pass"] is not sample["expected"]]
    if mismatches:
        raise RuntimeError(f"Matched outcome differed from fixture expectations: {mismatches}")
    if canonical:
        proofs = [run_worker(manifest["images"][framework]["id"],
                             {"mode": "wire-probe", "framework": framework, "timeout": 25})
                  for framework in FRAMEWORKS]
        if any(len(proof.get("tests", [])) != 4
               or any(test["fidelity"] < 1 - 1e-8 for test in proof["tests"]) for proof in proofs):
            raise RuntimeError(f"Wire order check failed: {proofs}")
        signature = manifest["matched_signature"]
        write_json(VALIDATION, {"run_id": run_id, "signature": signature, "passed": True,
                                "tasks": sorted(t["task_id"] for t in tasks), "wire_probes": proofs,
                                "n_reference_checks": len(rows),
                                "evaluation_sha256": manifest["artifact_hashes"]["evaluation/multiframework"]})
        for task in manifest["matched_tasks"]:
            task["verified_equivalence"] = True
        run, _ = directories(run_id)
        write_json(run / "manifest.json", manifest)
