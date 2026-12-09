"""Small deterministic fixture programs for the free pipeline smoke test."""

from .audit import load_tasks
from .experiment import raw_row
from .io import Row


def original_fixtures(run_id: str, config: Row) -> list[Row]:
    tasks = load_tasks(config["dataset_variant"])
    rows = []
    for task_id in ("02", "16", "17", "19", "24", "36"):
        task = tasks[task_id]
        reference = task["canonical_solution"]
        entry = task["entry_point"]
        versions = [
            ("reference", reference, True),
            ("second_reference", reference, True),
            ("invalid_syntax", f"def {entry}(:", False),
            ("runtime_error", f"def {entry}():\n    raise ValueError('fixture error')", False),
            ("wrong_output", f"from qiskit import QuantumCircuit\ndef {entry}():\n"
             "    qc = QuantumCircuit(1,1)\n    qc.measure(0,0)\n    return qc", False),
        ]
        if task_id == "16":
            opposite = reference.replace("    qc.measure(0,0)", "    qc.z(0)\n    qc.measure(0,0)")
            versions[1] = ("opposite_bell_phase", opposite, True)
        if task_id == "17":
            star = reference.replace("    qc.cx(1,2)", "    qc.cx(0,2)")
            versions[1] = ("star_ghz", star, True)
        for index, (label, code, expected) in enumerate(versions):
            rows.append({**raw_row(run_id, task, config, code, index, "handwritten fixture",
                                   source="fixture"), "fixture": label, "expected": expected})
    return rows


def check_original_fixture(raw: list[Row], scored: list[Row]) -> None:
    for sample, row in zip(raw, scored):
        if row["original_functional_pass"] is not sample["expected"]:
            raise RuntimeError(f"Smoke mismatch {sample['task_id']}/{sample['fixture']}: {row}")
