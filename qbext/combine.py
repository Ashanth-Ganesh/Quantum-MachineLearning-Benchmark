"""Combine disjoint models' matched results without rerunning either arm."""

from .experiment import directories, initialize, save_evaluations, write_raw
from .io import Row, read_json, read_jsonl, sha256, write_json


def combine_matched(run_id: str, input_ids: list[str]) -> None:
    if len(set(input_ids)) < 2 or len(set(input_ids)) != len(input_ids) or run_id in input_ids:
        raise ValueError("Supply at least two unique input runs and a different output run ID.")
    sources: list[Row] = []
    collected: list[tuple[list[Row], list[Row]]] = []
    distinct_models: set[str] = set()
    configs = []
    first = None
    for input_id in input_ids:
        folder, _ = directories(input_id)
        meta_path = folder / "manifest.json"
        meta = read_json(meta_path)
        if meta["mode"] != "multiframework":
            raise ValueError(f"{input_id} is not a generated matched-framework run.")
        config = meta["configuration"]
        runtime = {name: (image["python"], image["packages"]) for name, image in meta["images"].items()}
        signature = (meta["matched_signature"], meta["provenance"]["dataset_sha256"], config["seed"],
                     config["temperature"], config["samples_per_task"], set(config["frameworks"]),
                     config["generation"]["max_output_tokens"], runtime)
        if first is None:
            first = signature
        elif signature != first:
            raise ValueError(f"{input_id} uses different matched tasks, sampling settings or runtime packages.")
        raw_file = folder / "raw_generations/samples.jsonl"
        eval_file = folder / "evaluations/multiframework.jsonl"
        for name, path in (("raw_generations", raw_file), ("evaluation/multiframework", eval_file)):
            if meta["artifact_hashes"][name] != sha256(path):
                raise ValueError(f"Hash mismatch for {path}.")
        raw, evaluations = read_jsonl(raw_file), read_jsonl(eval_file)
        models = {row["model"] for row in raw}
        if models & distinct_models:
            raise ValueError("The input runs contain duplicate model IDs.")
        distinct_models.update(models)
        collected.append((raw, evaluations))
        configs.append(config)
        sources.append({"run_id": input_id, "manifest_sha256": sha256(meta_path), "images": meta["images"],
                        "artifact_hashes": meta["artifact_hashes"], "models": sorted(models)})
    combined = {**configs[0], "generation": {**configs[0]["generation"],
                 "models": [model for item in configs for model in item["generation"]["models"]],
                 "max_api_spend_usd": sum(item["generation"]["max_api_spend_usd"] for item in configs)}}
    manifest = initialize(run_id, "multiframework", combined)
    if manifest.get("combined_sources", sources) != sources:
        raise ValueError("Combined outputs are tied to their recorded source runs.")
    first_folder, _ = directories(input_ids[0])
    original = read_json(first_folder / "manifest.json")
    manifest.update(combined_sources=sources, matched_tasks=original["matched_tasks"],
                    matched_signature=original["matched_signature"])
    new_raw, new_eval = [], []
    for input_id, (raw, scores) in zip(input_ids, collected):
        new_raw.extend({**row, "run_id": run_id, "source_run_id": input_id} for row in raw)
        for row in scores:
            path = row.get("diagnostic_path")
            new_eval.append({**row, "run_id": run_id, "source_run_id": input_id,
                             "diagnostic_path": f"../{input_id}/{path}" if path else None})
    manifest["artifact_hashes"]["raw_generations"] = sha256(write_raw(run_id, new_raw))
    save_evaluations(manifest, "multiframework", new_eval)
