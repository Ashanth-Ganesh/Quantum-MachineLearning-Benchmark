"""Container-only entry point. No experiment credentials are passed to this worker."""

import contextlib
import json
import os
import random
import re
import sys
import time
from collections import Counter
from importlib import metadata
from pathlib import Path

SHOT_LOG = Path("/tmp/qbext-shots.jsonl")


def versions() -> dict:
    return {"python": sys.version.split()[0],
            "packages": dict(sorted((dist.metadata["Name"], dist.version)
                                   for dist in metadata.distributions()))}


def seed_original(seed: int, task_id: str) -> None:
    import numpy as np
    from qiskit_aer.backends.aerbackend import AerBackend

    random.seed(seed)
    np.random.seed(seed)
    stream = np.random.default_rng(seed)
    original_run = AerBackend.run

    def run(self, circuits, *args, **kwargs):
        explicit = kwargs.get("seed_simulator")
        if explicit is None:
            kwargs["seed_simulator"] = int(stream.integers(0, 2**31))
        shots = kwargs.get("shots")
        if shots is None:
            shots = getattr(self.options, "shots", None)
        frame = sys._getframe(1)
        method = "module_setup"
        while frame is not None:
            name = frame.f_code.co_name
            if frame.f_code.co_filename == "<string>" and (name.startswith("test_") or name.startswith("setUp")):
                method = name
                break
            frame = frame.f_back
        with SHOT_LOG.open("a", encoding="utf-8") as log:
            record = [method, str(self.name), shots, "derived" if explicit is None else "explicit",
                      None if explicit is None else int(explicit)]
            log.write(json.dumps(record) + "\n")
        return original_run(self, circuits, *args, **kwargs)

    AerBackend.run = run
    if task_id == "38":
        from torchvision.datasets import MNIST

        original_init = MNIST.__init__

        def init(self, root, *args, **kwargs):
            original_init(self, "/opt/mnist", *args, **kwargs)

        MNIST.__init__ = init


def error_class(details: str) -> tuple[str, str | None, str]:
    patterns = {
        "deprecated_api": r"no attribute ['\"](?:cu1|cu3|u1|u2|u3|cnot|mct)|"
                          r"cannot import name ['\"](?:execute|Aer|BasicAer)",
        "structural_circuit": r"duplicate qubit|qubit.{0,20}out of range|"
                              r"bit index|qubit arguments|register name",
        "gate_misuse": r"assertTrue\(is_gate_count_subset|assertEqual\(.+count_ops",
        "semantic_logic": r"assertTrue\(0\s*<=\s*KL|assertAlmostEqual|assertTrue\(check\(",
    }
    found = [name for name, pattern in patterns.items() if re.search(pattern, details, re.I)]
    if len(found) > 1:
        label = "multiple"
    else:
        label = found[0] if found else "unclassified"
    exceptions = re.findall(r"(?:\\n|[.\s]|^)([A-Z]\w*(?:Error|Exception))(?=[:(\s'\"]|$)", details)
    actionable = [name for name in exceptions if name != "AssertionError"]
    error = actionable[-1] if actionable else exceptions[-1] if exceptions else None
    return label, error, "heuristic" if found else "unclassified"


def original(payload: dict, result: dict) -> None:
    from Quanbench_eval.execution import check_correctness
    from .qiskit_diagnostics import original_process

    problem, code = payload["problem"], payload["code"]
    seed_original(payload["seed"], problem["task_id"])
    outcome = check_correctness(problem, code, payload["timeout"])
    result["original_functional_pass"] = outcome["passed"]
    observations = Counter(tuple(json.loads(line)) for line in SHOT_LOG.read_text().splitlines()) if SHOT_LOG.exists() else {}
    result["shots"] = sorted({key[2] for key in observations if key[2] is not None}) or None
    result["shot_settings"] = [
        {"test": test, "backend": backend, "shots": shots, "seed_kind": kind, "explicit_seed": explicit,
         "calls": count}
        for (test, backend, shots, kind, explicit), count in sorted(observations.items(), key=str)
    ]
    details = outcome["result"]
    if details == "timed out":
        result.update(runtime_status="timeout", error_category="timeout",
                      process_status="functional_timeout")
        return
    if outcome["passed"]:
        result["runtime_status"] = "passed"
    else:
        trace = "\n".join(details.values()) if isinstance(details, dict) else str(details)
        label, exception, confidence = error_class(trace)
        result.update(runtime_status="test_failure" if exception == "AssertionError" else "runtime_error",
                      error_category=label, exception_type=exception, error_confidence=confidence,
                      diagnostic=trace[-12000:])
    result.update(original_process(problem, code, payload["max_exact_qubits"]))


def execute(payload: dict) -> dict:
    start = time.monotonic()
    result = {"compile_status": "not_attempted", "runtime_status": "not_attempted",
              "error_category": None, "error_confidence": None, "exception_type": None}
    try:
        try:
            compile(payload["code"], "<candidate>", "exec")
        except SyntaxError as exc:
            result.update(compile_status="syntax_error", runtime_status="syntax_error",
                          error_category="api_or_syntax", error_confidence="direct",
                          exception_type=type(exc).__name__, diagnostic=str(exc))
            if payload["mode"] == "original":
                result["original_functional_pass"] = False
            if payload["mode"] == "multiframework":
                result["matched_semantic_pass"] = False
            return result
        result["compile_status"] = "ok"
        if payload["mode"] == "original":
            original(payload, result)
        elif payload["mode"] == "state-extension":
            from .state_fidelity import evaluate_state

            result.update(evaluate_state(payload))
        elif payload["mode"] == "multiframework":
            from .frameworks import evaluate_matched

            result.update(evaluate_matched(payload))
        else:
            raise ValueError(f"Unknown worker mode {payload['mode']}")
    except Exception as exc:
        result.update(runtime_status="worker_error", error_category="infrastructure",
                      exception_type=type(exc).__name__, diagnostic=str(exc)[:2000])
    finally:
        result["elapsed_seconds"] = round(time.monotonic() - start, 4)
    return result


def main() -> None:
    if sys.argv[1:] == ["versions"]:
        print(json.dumps(versions(), allow_nan=False))
        return
    payload = json.load(sys.stdin)
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        if payload["mode"] == "wire-probe":
            from .frameworks import wire_probe

            result = wire_probe(payload["framework"])
        elif payload["mode"] == "ghz":
            from .state_fidelity import ghz_demo

            result = ghz_demo()
        else:
            result = execute(payload)
    print("QBEXT_RESULT " + json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
