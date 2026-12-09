"""Run manifests, data ingestion and resumable evaluation."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import re
from typing import Callable

from .audit import category, dataset, inspect_release, load_tasks, write_audit
from .io import ROOT, Row, digest, read_json, read_jsonl, sha256, utc_now, write_csv, write_json, write_jsonl
from .isolated_runner import RESTRICTIONS, image_metadata, require_image, run_worker

EVALUATOR_VERSION = "qbext-1.0.0+upstream-execution-562b6ee"


def directories(run_id: str) -> tuple[Path, Path]:
    if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z_.-]{0,79}", run_id) or run_id.endswith("."):
        raise ValueError("Run ID must contain 1–80 letters, digits, underscores, dashes or dots.")
    return ROOT / "runs" / run_id, ROOT / "reports" / run_id


def initialize(run_id: str, mode: str, config: Row, *, parent: str | None = None) -> Row:
    run, _ = directories(run_id)
    path = run / "manifest.json"
    variant = config["dataset_variant"]
    if not path.exists():
        provenance = inspect_release(variant)
        canonical_path = ROOT / "runs" / ("canonical" if variant == "current_corrected"
                                         else "canonical-historical") / "evaluations/original.jsonl"
        canonical = read_jsonl(canonical_path) if canonical_path.exists() else []
        canonical_index = {row["task_id"]: row for row in canonical}
        for task in provenance["tasks"]:
            evaluated = canonical_index.get(task["task_id"])
            if evaluated:
                task["canonical_status"] = evaluated["runtime_status"]
                task["canonical_elapsed_seconds"] = evaluated["elapsed_seconds"]
        manifest = {
            "run_id": run_id, "created_utc": utc_now(), "mode": mode,
            "parent_run": parent, "configuration": config, "provenance": provenance,
            "evaluator_version": EVALUATOR_VERSION, "images": {}, "artifact_hashes": {},
            "implementation_source_hashes": {
                path.relative_to(ROOT).as_posix(): sha256(path)
                for path in sorted([*(ROOT / "qbext").glob("*.py"), *(ROOT / "docker").glob("*.lock.txt")])
            },
            "isolation": {"engine": "Docker", "arguments": RESTRICTIONS,
                          "one_container_per_completion": True, "bind_mounts": [], "secrets_forwarded": False},
        }
        write_json(path, manifest)
        if mode == "canonical":
            write_audit(provenance, config, canonical)
    else:
        manifest = read_json(path)
        if (manifest["mode"], manifest["configuration"], manifest.get("parent_run")) != (mode, config, parent):
            raise ValueError("Existing run uses different configuration or inputs. Choose a new run ID.")
        if manifest["provenance"]["dataset_sha256"] != sha256(dataset(variant)):
            raise ValueError("Run dataset differs from its recorded hash.")
    return manifest


def raw_row(run_id: str, task: Row, config: Row, code: str, index: int, model: str, *,
            framework: str = "qiskit", source: str, temperature: float | None = None,
            prompt: str | None = None) -> Row:
    return {
        "run_id": run_id, "task_id": task["task_id"], "dataset_version": config["dataset_variant"],
        "framework": framework, "model": model, "sample_index": index, "source": source,
        "provider": None, "provider_snapshot": None, "provider_response_id": None,
        "temperature_requested": temperature, "temperature_effective": None, "seed": None,
        "prompt_sha256": digest(prompt) if prompt is not None else None, "prompt_text": prompt,
        "benchmark_prompt_sha256": digest(task["complete_prompt"]),
        "benchmark_prompt_text": task["complete_prompt"],
        "raw_response": code, "extracted_code": code, "generation_status": "ok",
        "latency_seconds": None, "created_utc": None, "input_tokens": None,
        "output_tokens": None, "estimated_cost_usd": None, "parser_warning": None,
    }


def replay_rows(run_id: str, config: Row, samples: Path, tasks: dict[str, Row]) -> list[Row]:
    files = sorted(samples.glob("*.jsonl")) if samples.is_dir() else [samples]
    if not files:
        raise ValueError("No released JSONL samples found.")
    rows = []
    for file in files:
        parsed = read_jsonl(file)
        model_match = re.fullmatch(r"results_(.+)_T([0-9.]+)\.jsonl", file.name)
        model = model_match[1] if model_match else file.stem
        temperature = float(model_match[2]) if model_match else None
        counts: Counter = Counter()
        file_hash = sha256(file)
        for source in parsed:
            if set(source) != {"task_id", "solution"} or not isinstance(source["solution"], str):
                raise ValueError(f"Invalid released sample schema in {file}.")
            task_id = source["task_id"]
            idx = counts[task_id]
            counts[task_id] += 1
            rows.append({**raw_row(run_id, tasks[task_id], config, source["solution"], idx, model,
                                   source="author_release", temperature=temperature),
                         "source_file": str(file.resolve().relative_to(ROOT)) if file.resolve().is_relative_to(ROOT)
                         else file.name, "source_sha256": file_hash})
    return rows


def write_raw(run_id: str, rows: list[Row]) -> Path:
    run, _ = directories(run_id)
    path = run / "raw_generations/samples.jsonl"
    if path.exists():
        if read_jsonl(path) != rows:
            raise ValueError("Raw generations are immutable. Use a new run ID for changed inputs.")
    else:
        write_jsonl(path, rows)
    return path


def seed_for(row: Row, seed: int) -> int:
    return (seed + 100 * int(row["task_id"]) + row["sample_index"]) % 2**32


def evaluate(manifest: Row, rows: list[Row], mode: str, payload_for: Callable[[Row], Row],
             canonical: dict[str, Row] | None = None, *, publish: bool = True) -> list[Row]:
    run, _ = directories(manifest["run_id"])
    config = manifest["configuration"]
    identity = lambda row: (row["model"], row["framework"], row["task_id"], row["sample_index"])
    identities = [identity(row) for row in rows]
    if len(identities) != len(set(identities)):
        raise ValueError("Duplicate sample key.")
    image_key = lambda row: "ml" if row["task_id"] == "38" and mode == "original" else row["framework"]

    def get_paths(row: Row) -> tuple[Path, Path]:
        slug = digest(repr(identity(row)))[:20]
        return run / f"evaluations/cache/{mode}/{slug}.json", run / f"errors/{mode}/{slug}.json"

    images = {}
    for key in sorted({image_key(row) for row in rows
                       if row["generation_status"] == "ok" and not get_paths(row)[0].exists()}):
        if key not in manifest["images"]:
            manifest["images"][key] = image_metadata(config["images"][key])
        images[key] = require_image(manifest["images"][key])
    raw_hash = sha256(run / "raw_generations/samples.jsonl")
    previous = manifest["artifact_hashes"].get("raw_generations")
    if previous is not None and previous != raw_hash:
        raise ValueError("Raw generations changed after the run was initialized.")
    manifest["artifact_hashes"]["raw_generations"] = raw_hash
    write_json(run / "manifest.json", manifest)

    def evaluate_one(row: Row) -> Row:
        cache, error_path = get_paths(row)
        if cache.exists():
            return read_json(cache)
        task_id = row["task_id"]
        comparable = canonical is None or canonical.get(task_id, {}).get("original_functional_pass") is True
        seed = seed_for(row, config["seed"])
        result: Row = {
            "run_id": manifest["run_id"], "task_id": task_id, "category": category(task_id),
            "framework": row["framework"], "model": row["model"], "sample_index": row["sample_index"],
            "generation_status": row["generation_status"], "compile_status": "not_attempted",
            "runtime_status": "not_attempted", "original_functional_pass": None,
            "matched_semantic_pass": None, "process_fidelity": None, "process_status": "not_evaluated",
            "state_fidelity": None, "state_status": "not_evaluated", "error_category": None,
            "exception_type": None, "error_confidence": None, "elapsed_seconds": 0,
            "shots": None, "shot_settings": [],
            "seed": seed, "evaluator_version": EVALUATOR_VERSION,
            "reference_version": manifest["provenance"]["dataset_sha256"],
            "comparable": comparable, "source": row["source"],
            "latency_seconds": row["latency_seconds"], "estimated_cost_usd": row["estimated_cost_usd"],
        }
        if row["generation_status"] != "ok":
            result.update(runtime_status="generation_error", error_category="generation_error",
                          error_confidence="direct")
        else:
            payload = {**payload_for(row), "mode": mode, "code": row["extracted_code"], "seed": seed,
                       "timeout": config["timeout_seconds"], "max_exact_qubits": config["max_exact_qubits"]}
            result.update(run_worker(images[image_key(row)], payload))
        pass_field = "original_functional_pass" if mode == "original" else "matched_semantic_pass"
        if mode != "state-extension" and result[pass_field] is None:
            if result["runtime_status"] in {"worker_error", "infrastructure_error"}:
                result["comparable"] = False
            else:
                result[pass_field] = False
        details = {key: result.pop(key) for key in ("diagnostic", "process_detail", "state_detail") if key in result}
        if details:
            clean = {key: re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(value)) for key, value in details.items()}
            write_json(error_path, {**clean, "task_id": task_id, "identity": identity(row)})
            result["diagnostic_path"] = error_path.relative_to(run).as_posix()
        if result["runtime_status"] not in {"infrastructure_error", "worker_error"}:
            write_json(cache, result)
        return result

    collected = {}
    with ThreadPoolExecutor(max_workers=config["workers"]) as executor:
        futures = {executor.submit(evaluate_one, row): identity(row) for row in rows}
        for index, future in enumerate(as_completed(futures), 1):
            collected[futures[future]] = future.result()
            if index % 20 == 0 or index == len(rows):
                print(f"{manifest['run_id']} {mode} {index}/{len(rows)} complete", flush=True)
    ordered = [collected[key] for key in identities]
    if publish:
        save_evaluations(manifest, mode, ordered)
    return ordered


def save_evaluations(manifest: Row, mode: str, rows: list[Row]) -> None:
    run, _ = directories(manifest["run_id"])
    target = run / f"evaluations/{mode}.jsonl"
    write_jsonl(target, rows)
    write_csv(target.with_suffix(".csv"), rows)
    manifest["artifact_hashes"][f"evaluation/{mode}"] = sha256(target)
    write_json(run / "manifest.json", manifest)


def evaluate_original(manifest: Row, rows: list[Row], *, canonical_run: bool = False) -> list[Row]:
    variant = manifest["configuration"]["dataset_variant"]
    problems = load_tasks(variant)
    path = ROOT / "runs" / ("canonical" if variant == "current_corrected" else "canonical-historical")
    canonical = None
    if not canonical_run:
        source = path / "evaluations/original.jsonl"
        digest_value = sha256(source)
        if manifest.get("canonical_evaluation_sha256", digest_value) != digest_value:
            raise ValueError("The canonical audit changed after scoring began. Use a new run ID.")
        canonical = {row["task_id"]: row for row in read_jsonl(source)}
        if any(row["runtime_status"] in {"infrastructure_error", "worker_error"} for row in canonical.values()):
            raise RuntimeError("Resolve the incomplete canonical worker audit before replaying this dataset.")
        manifest["canonical_evaluation_sha256"] = digest_value
    return evaluate(manifest, rows, "original", lambda row: {"problem": problems[row["task_id"]]}, canonical)


def audit_run(config: Row) -> Row:
    variant = config["dataset_variant"]
    run_id = "canonical" if variant == "current_corrected" else "canonical-historical"
    manifest = initialize(run_id, "canonical", config)
    tasks = load_tasks(variant)
    raw = [raw_row(run_id, row, config, row["canonical_solution"], 0, "canonical", source="canonical")
           for row in tasks.values()]
    write_raw(run_id, raw)
    canonical = evaluate_original(manifest, raw, canonical_run=True)
    results = {row["task_id"]: row for row in canonical}
    manifest["provenance"] = inspect_release(variant)
    for task in manifest["provenance"]["tasks"]:
        row = results[task["task_id"]]
        task.update(canonical_status=row["runtime_status"], canonical_elapsed_seconds=row["elapsed_seconds"],
                    canonical_pass=row["original_functional_pass"], canonical_exception=row["exception_type"])
    run, _ = directories(run_id)
    write_json(run / "manifest.json", manifest)
    write_audit(manifest["provenance"], config, canonical)
    if variant == "current_corrected":
        write_json(ROOT / "datasets/task_registry.json",
                   {name: manifest["provenance"][name] for name in ("tasks", "categories")})
    return manifest
