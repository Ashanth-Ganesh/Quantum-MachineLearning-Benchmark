import os
import subprocess

import pytest

from qbext.audit import load_tasks
from qbext.isolated_runner import RESTRICTIONS, docker_env, image_metadata, run_worker
from qbext.worker import error_class, execute

DOCKER = pytest.mark.skipif(os.getenv("QBEXT_TEST_DOCKER") != "1", reason="Set QBEXT_TEST_DOCKER=1 for worker tests.")


def test_invalid_candidate_is_captured_before_execution():
    result = execute({"mode": "original", "code": "def broken(:"})
    assert result["original_functional_pass"] is False
    assert result["compile_status"] == "syntax_error"
    assert result["exception_type"] == "SyntaxError"


def test_nested_upstream_exception_trace_is_classified():
    details = "AssertionError: [('test', 'Traceback\\nAttributeError: missing attribute\\n')]"
    assert error_class(details)[1] == "AttributeError"


@DOCKER
def test_ghz_and_only_terminal_measurements_are_removed():
    image = image_metadata("qbext-qiskit:1")
    result = run_worker(image["retained_tag"], {"mode": "ghz", "timeout": 20})
    assert result["state_fidelity"] == pytest.approx(1)
    assert result["process_fidelity"] == pytest.approx(0.0625)
    assert result["bell_opposite_phase_state_fidelity"] == pytest.approx(0, abs=1e-14)
    source = """
from qiskit import QuantumCircuit
from qbext.qiskit_diagnostics import UnsupportedCircuit, ideal_core

circuit = QuantumCircuit(1, 1)
circuit.h(0)
circuit.measure(0, 0)
copy, removed = ideal_core(circuit, 5)
assert removed and len(copy.data) == 1 and len(circuit.data) == 2
circuit.x(0)
try:
    ideal_core(circuit, 5)
except UnsupportedCircuit as error:
    assert str(error) == 'mid_circuit_measurement'
else:
    raise AssertionError('Mid-circuit operation was removed')
reset = QuantumCircuit(1)
child = QuantumCircuit(1)
child.reset(0)
reset.append(child.to_instruction(), [0])
try:
    ideal_core(reset, 5)
except UnsupportedCircuit as error:
    assert str(error) == 'reset_or_channel'
else:
    raise AssertionError('Nested reset was accepted')
"""
    subprocess.run(["docker", "run", "--rm", "-i", *RESTRICTIONS, "--entrypoint", "python",
                    image["retained_tag"], "-"], input=source, text=True, check=True,
                   timeout=25, env=docker_env(), capture_output=True)


@DOCKER
@pytest.mark.parametrize(("framework", "tag"), [("qiskit", "qbext-qiskit:1"), ("cirq", "qbext-frameworks:1"),
                                                ("pennylane", "qbext-frameworks:1")])
def test_native_wire_order_probes(framework, tag):
    image = image_metadata(tag)
    evidence = run_worker(image["retained_tag"], {"mode": "wire-probe", "framework": framework, "timeout": 20})
    assert len(evidence["tests"]) == 4
    assert all(test["fidelity"] == pytest.approx(1) for test in evidence["tests"])


@DOCKER
def test_original_worker_reports_timeout():
    image = image_metadata("qbext-qiskit:1")
    result = run_worker(image["retained_tag"], {
        "mode": "original", "code": "def f():\n    while True: pass", "seed": 1, "timeout": 2,
        "max_exact_qubits": 4, "problem": {"task_id": "01", "entry_point": "f",
          "canonical_solution": "def f(): return 1",
          "test": "from unittest import TestCase\nclass Test(TestCase):\n"
                  "    def test_function(self):\n        self.assertEqual(cir_generated(), 1)"},
    })
    assert result["runtime_status"] == "timeout"
    assert result.get("original_functional_pass") in (False, None)


@DOCKER
def test_original_worker_records_observed_shots():
    image = image_metadata("qbext-qiskit:1")
    problem = load_tasks("current_corrected")["16"]
    result = run_worker(image["retained_tag"], {
        "mode": "original", "code": problem["canonical_solution"], "problem": problem,
        "seed": 1642, "timeout": 25, "max_exact_qubits": 8,
    })
    assert result["original_functional_pass"] is True
    assert result["shots"] == [10000]
    assert {row["test"] for row in result["shot_settings"]} == {"test_statical_assert", "test_functional_equality"}
