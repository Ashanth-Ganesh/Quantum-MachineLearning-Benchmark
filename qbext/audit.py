"""Verify the public release and inventory the benchmark before execution."""

import ast
import re
import subprocess
import warnings
from collections import Counter
from pathlib import Path

from .io import ROOT, Row, atomic_text, digest, read_jsonl, sha256

UPSTREAM = ROOT / "upstream" / "Quanbench"
HEAD = "562b6ee545dd32823c84cb173bd88e710533f2dc"
HISTORICAL = "e21b192dba2fab5c14f7d830249bee235cf42373"
PLUS_HEAD = "2dfd1a863b13d3762a734ed96742adb39e65e34b"
CORRECTED = UPSTREAM / "QuanBench44.jsonl"
PACKAGED = UPSTREAM / "Quanbench_eval/problem_sets/quanbench44/QuanBench44.jsonl"
OLD = ROOT / "datasets" / "QuanBench44-historical-public.jsonl"
SAMPLES = UPSTREAM / "Quanbench_eval/generated/quanbench44"
EXPANDED = UPSTREAM / "Quanbench_eval/generated/quanbench117/results_gpt-4o.jsonl"
STATE = {"02", "16", "17", "19", "24", "36"}
GATES = {"27", "37", "42", "43", "44"}
SPECIAL = {
    "03": "Tweedledum-backed Qiskit Boolean oracle.",
    "04": "COBYLA optimization. Explicit simulator seed 10 in objective, 10,000 shots.",
    "05": "Corrected acceptance checks the best feasible measured bitstring.",
    "06": "Takes a one-qubit |+> circuit.",
    "10": "Linear-system task uses SciPy matrix exponentials.",
    "18": "Canonical uses deferred measurement. Submitted circuits may use classical control.",
    "19": "Canonical reverses measurement mapping. See State Fidelity audit.",
    "27": "Prompt asks for no measurements. Canonical and original test use measurements.",
    "28": "Ancilla-based controlled operation grouped with algorithms as in QuanBench+. Prompt requests target measurement but canonical measures the ancilla.",
    "29": "Original test uses inputs (1,1) and (1,0).",
    "33": "Iterative phase estimation includes intermediate measurement and classical control.",
    "34": "Iterative phase estimation includes intermediate measurement and classical control.",
    "36": "Uncomputes a supplied Bell input. Test prepends Bell preparation.",
    "37": "Controlled-Hadamard decomposition. Task category is inferred.",
    "38": "PennyLane QCL, CPU PyTorch and checksum-verified MNIST. Fixed training RNG 42.",
    "39": "Grouped with algorithms as a variational eigensolver ansatz used in an energy test.",
    "40": "Parameterized VQE ansatz tested via SciPy COBYLA.",
    "41": "Parameterized VQE ansatz tested via SciPy COBYLA.",
    "42": "Three randomized angle tuples in original test.",
}


def git(*args: str, path: Path = UPSTREAM) -> bytes:
    return subprocess.check_output(["git", "-C", str(path), *args])


def category(task_id: str) -> str:
    if task_id in STATE:
        return "quantum_state_preparation"
    if task_id in GATES:
        return "gate_decomposition"
    if task_id == "38":
        return "quantum_machine_learning"
    return "quantum_algorithm"


def dataset(variant: str) -> Path:
    return {"current_corrected": CORRECTED, "historical_public": OLD}[variant]


def load_tasks(variant: str) -> dict[str, Row]:
    rows = read_jsonl(dataset(variant))
    ids = [row["task_id"] for row in rows]
    if sorted(ids) != [f"{i:02d}" for i in range(1, 45)]:
        raise ValueError("Expected exactly the 44 original task IDs.")
    for row in rows:
        for field in ("complete_prompt", "entry_point", "canonical_solution", "test"):
            if not isinstance(row[field], str) or not row[field].strip():
                raise ValueError(f"Missing {field} in task {row['task_id']}")
    return {row["task_id"]: row for row in rows}


def syntax_status(source: str) -> str:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            ast.parse(source)
        return "ok"
    except SyntaxError as exc:
        return f"{type(exc).__name__} at line {exc.lineno}: {exc.msg}"


def inspect_release(variant: str) -> Row:
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise ValueError(f"Check out the pinned QuanBench commit {HEAD}.")
    for path in [CORRECTED, PACKAGED, EXPANDED, *SAMPLES.glob("*.jsonl"),
                 *(UPSTREAM / "Quanbench_eval").glob("*.py")]:
        relative = path.relative_to(UPSTREAM).as_posix()
        pinned = git("show", f"{HEAD}:{relative}")
        if path.read_bytes().replace(b"\r\n", b"\n") != pinned:
            raise ValueError(f"Local upstream file differs from the pinned commit: {relative}")
    OLD.write_bytes(git("show", f"{HISTORICAL}:QuanBench44.jsonl"))
    current = load_tasks("current_corrected")
    historical = load_tasks("historical_public")
    packaged = {row["task_id"]: row for row in read_jsonl(PACKAGED)}
    tasks = load_tasks(variant)
    inventory = []
    for file in sorted(SAMPLES.glob("*.jsonl")):
        rows = read_jsonl(file)
        if any(set(row) != {"task_id", "solution"} or not isinstance(row["solution"], str)
               or row["task_id"] not in current for row in rows):
            raise ValueError(f"Unexpected released sample schema: {file.name}")
        counts = Counter(row["task_id"] for row in rows)
        match = re.fullmatch(r"results_(.+)_T([0-9.]+)\.jsonl", file.name)
        inventory.append({
            "file": file.relative_to(ROOT).as_posix(), "sha256": sha256(file),
            "model": match[1] if match else file.stem, "provider_snapshot": None,
            "temperature_label": float(match[2]) if match else None,
            "rows": len(rows), "per_task": dict(counts),
            "five_per_task": len(counts) == 44 and set(counts.values()) == {5},
            "schema": ["task_id", "solution"],
        })
    registry = []
    for task_id, row in sorted(tasks.items()):
        reference = row["canonical_solution"]
        test = row["test"]
        registry.append({
            "task_id": task_id, "category": category(task_id),
            "dataset_variant": variant, "entry_point": row["entry_point"],
            "prompt_text": row["complete_prompt"], "prompt_sha256": digest(row["complete_prompt"]),
            "canonical_present": bool(reference), "test_available": bool(test),
            "canonical_syntax": syntax_status(reference), "test_syntax": syntax_status(test),
            "canonical_sha256": digest(reference), "test_sha256": digest(test),
            "test_methods": re.findall(r"def (test_\w+)\(", test),
            "explicit_shots": sorted({int(s) for s in re.findall(r"shots\s*=\s*(\d+)", test + reference)}),
            "uses_measurements": ".measure" in reference,
            "dynamic_or_mid_circuit": task_id in {"33", "34"},
            "runtime_notes": SPECIAL.get(task_id, "Qiskit 0.46 / Aer on CPU."),
            "native_framework": "pennylane" if task_id == "38" else "qiskit",
            "canonical_status": "pending",
        })
    sources = {
        "paper": {"title": "QuanBench: Benchmarking Quantum Code Generation with Large Language Models",
                  "authors": ["Xiaoyu Guo", "Minggu Wang", "Jianjun Zhao"], "year": 2025,
                  "doi": "10.1109/ASE63991.2025.00218", "arxiv": "2510.16779v1",
                  "sha256": sha256(ROOT / "Quanbench.pdf")},
        "quanbench": {"url": "https://github.com/GuoXiaoYu1125/Quanbench", "commit": HEAD,
                      "historical_commit": HISTORICAL, "retrieved": "2026-12-02"},
        "quanbench_plus": {"url": "https://github.com/JawadKotaichh/quanbench-plus", "commit": PLUS_HEAD,
                          "arxiv": "2604.08570v2", "retrieved": "2026-12-02",
                          "usage": "Related-work inspection. No code or tasks copied."},
    }
    provenance = {
        "sources": sources, "dataset_variant": variant, "dataset_sha256": sha256(dataset(variant)),
        "dataset_files": {name: {"path": path.relative_to(ROOT).as_posix(), "sha256": sha256(path)}
                          for name, path in (("corrected", CORRECTED), ("packaged", PACKAGED),
                                             ("historical_public", OLD))},
        "corrected_vs_packaged": differences(current, packaged),
        "corrected_vs_historical": differences(current, historical),
        "released_samples": inventory,
        "out_of_scope_samples": [{
            "file": EXPANDED.relative_to(ROOT).as_posix(), "sha256": sha256(EXPANDED),
            "model": "gpt-4o", "rows": len(read_jsonl(EXPANDED)),
            "reason": "Released for the expanded 117-task benchmark.",
        }],
        "categories": dict(Counter(row["category"] for row in registry)),
        "tasks": registry,
    }
    return provenance


def differences(left: dict[str, Row], right: dict[str, Row]) -> Row:
    changes = {}
    for key in sorted(set(left) | set(right)):
        if key not in left or key not in right:
            changes[key] = ["task_missing"]
        else:
            fields = set(left[key]) | set(right[key])
            changed = sorted(field for field in fields if left[key].get(field) != right[key].get(field))
            if changed:
                changes[key] = changed
    return changes


def write_audit(provenance: Row, config: Row, canonical: list[Row]) -> None:
    sources = provenance["sources"]
    canonical_by_id = {row["task_id"]: row for row in canonical}
    lines = [
        "# QuanBench provenance and canonical audit", "",
        "Guo, Wang, and Zhao, ASE 2025. The supplied manuscript is arXiv:2510.16779v1. "
        "[Paper](https://arxiv.org/abs/2510.16779v1) · [Proceedings](https://doi.org/10.1109/ASE63991.2025.00218)", "",
        f"- QuanBench commit `{HEAD}` and historical commit `{HISTORICAL}`, retrieved {sources['quanbench']['retrieved']}. "
        "[Author repository](https://github.com/GuoXiaoYu1125/Quanbench)",
        f"- QuanBench+ commit `{PLUS_HEAD}`, inspected as related work on {sources['quanbench_plus']['retrieved']}. "
        "[Paper](https://arxiv.org/abs/2604.08570v2) · [Repository](https://github.com/JawadKotaichh/quanbench-plus)",
        f"- Audited dataset variant `{provenance['dataset_variant']}`. Paper snapshot identity is unverified. "
        "The historical public root was committed September 2025, before the preprint release.",
        "- The README names the packaged file Quanbench.jsonl. At the pinned commit it is QuanBench44.jsonl. "
        "The parsed root and packaged datasets agree at this commit when the field diff below is empty.",
        "- Categories are a prompt/reference reconstruction. Task 36 is Bell-state uncomputation. "
        "Task 39 is a variational eigensolver ansatz. The five gate decomposition assignments agree with "
        "QuanBench+, which groups the ancilla-based controlled operation in task 28 with algorithms. "
        "Upstream supplies no per-task category field.",
        f"- Category counts {provenance['categories']}.",
        f"- Original test bodies, thresholds and upstream functional evaluator are reused. Python/NumPy and "
        f"otherwise-unseeded Aer simulations use a per-sample seed derived from {config['seed']}. Explicit test seeds are preserved. "
        "The upstream helper uses 10,000 shots. Direct calls retain their supplied or backend-default shots "
        "and original transpiler settings.",
        "- The published artifact's chat wrapper, RNG draws, response metadata and exact model snapshot are unavailable. "
        "Released solution strings are executed verbatim.",
        "- Upstream reports 44/44 canonical passes on its corrected macOS run. "
        "[Released canonical audit](https://github.com/GuoXiaoYu1125/Quanbench/tree/562b6ee545dd32823c84cb173bd88e710533f2dc/eval_reports/canonical44_final_20261020_160156)", "",
        "## File hashes", "",
        f"- Supplied PDF · `{sources['paper']['sha256']}`",
        *[f"- {name} · `{entry['path']}` · `{entry['sha256']}`"
          for name, entry in provenance["dataset_files"].items()],
        *[f"- {row['file']} · `{row['sha256']}` · {row['rows']} solutions, "
          f"five per task = {row['five_per_task']} · exact snapshot unreported"
          for row in provenance["released_samples"]],
        *[f"- {row['file']} · `{row['sha256']}` · {row['rows']} solutions. {row['reason']}"
          for row in provenance.get("out_of_scope_samples", [])],
        "", "## Field differences", "",
        f"- Corrected vs packaged · {provenance['corrected_vs_packaged'] or 'None'}.",
        f"- Corrected vs historical · {provenance['corrected_vs_historical'] or 'None'}.",
        "", "## Canonical execution", "",
        f"{sum(row.get('original_functional_pass') is True for row in canonical)}/{len(canonical)} observed "
        "canonical passes. See the run manifest and evaluation rows for detailed status and trace.",
        "Full prompts, source hashes, test names and runtime notes are in "
        "[the task registry](../datasets/task_registry.json).", "",
        "| ID | Category | Entry point | Compile | Canonical test | Seconds | Runtime details |",
        "|---|---|---|---|---|---:|---|",
    ]
    for item in provenance["tasks"]:
        row = canonical_by_id.get(item["task_id"], {})
        runtime = str(row.get("runtime_status", "pending"))
        if row.get("original_functional_pass") is not True and row.get("exception_type"):
            runtime += f" ({row['exception_type']})"
        lines.append(
            f"| {item['task_id']} | {item['category']} | `{item['entry_point']}` | "
            f"{row.get('compile_status', item['canonical_syntax'])} | {runtime} | "
            f"{row.get('elapsed_seconds', '')} | {item['runtime_notes']} |"
        )
    atomic_text(ROOT / "reports" / ("audit.md" if provenance["dataset_variant"] == "current_corrected"
                                  else "audit-historical.md"), "\n".join(lines) + "\n")
