from pathlib import Path

import yaml

from .io import ROOT, Row


def config_values(path: Path, ancestry: tuple[Path, ...] = ()) -> Row:
    path = path.resolve()
    if path in ancestry:
        raise ValueError("Configuration inheritance cycle.")
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    parent = config.pop("extends", None)
    if parent:
        config = {**config_values(path.parent / parent, (*ancestry, path)), **config}
    return config


def load_config(path: str | Path) -> Row:
    config = config_values(Path(path))
    if config["samples_per_task"] < 1 or config["workers"] < 1 or config["timeout_seconds"] <= 0:
        raise ValueError("Sample count, workers and timeout must be positive.")
    if not 0 <= config["state_threshold"] <= 1 or not 1 <= config["max_exact_qubits"] <= 10:
        raise ValueError("Invalid state threshold or exact qubit limit.")
    if not 0 <= config["temperature"] <= 2 or not 0 <= config["seed"] < 2**32:
        raise ValueError("Invalid temperature or seed.")
    if not config["frameworks"] or set(config["frameworks"]) - {"qiskit", "cirq", "pennylane"}:
        raise ValueError("Invalid framework list.")
    return config


def default_config(name: str) -> Path:
    return ROOT / "configs" / f"{name}.yaml"
