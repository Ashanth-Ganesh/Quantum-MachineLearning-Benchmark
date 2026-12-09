"""Aggregate saved evaluation records with explicit eligibility and denominators."""

from collections import Counter, defaultdict
from itertools import combinations
from statistics import mean
from typing import Iterable

import numpy as np

from .io import Row
from .metrics import pass_at_k, task_interval


def group(rows: Iterable[Row], *fields: str) -> dict[tuple, list[Row]]:
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[field] for field in fields)].append(row)
    return dict(sorted(groups.items()))


def task_scores(rows: list[Row], expected: set[str], field: str, planned: int) -> list[Row]:
    by_task = group(rows, "task_id")
    scores = []
    for task_id in sorted(expected):
        samples = by_task.get((task_id,), [])
        valid = [row for row in samples if row["comparable"] and row.get(field) is not None]
        n, c = len(valid), sum(bool(row[field]) for row in valid)
        first_five = {row["sample_index"]: row[field] for row in valid if 0 <= row["sample_index"] < 5}
        scores.append({
            "task_id": task_id, "n_attempted": len(samples), "n_scored": n, "n_correct": c,
            "n_excluded": len(samples) - n, "complete": n >= planned,
            "n_planned": planned, "pass_at_1": pass_at_k(n, c, 1), "pass_at_5": pass_at_k(n, c, 5),
            "solved_within_five": any(first_five.values()) if len(first_five) == 5 else None,
        })
    return scores


def summarize(scores: list[Row], seed: int) -> Row:
    data: Row = {
        "n_tasks_expected": len(scores),
        "n_tasks_attempted": sum(row["n_attempted"] > 0 for row in scores),
        "n_tasks_complete": sum(row["complete"] for row in scores),
        "n_samples_attempted": sum(row["n_attempted"] for row in scores),
        "n_samples_scored": sum(row["n_scored"] for row in scores),
        "n_samples_excluded": sum(row["n_excluded"] for row in scores),
        "n_samples_planned": sum(row["n_planned"] for row in scores),
        "n_tasks_solved_within_five": sum(row["solved_within_five"] is True for row in scores),
    }
    for k in (1, 5):
        field = f"pass_at_{k}"
        values = [row[field] for row in scores if row[field] is not None]
        low, high = task_interval(values, seed)
        data.update({field: mean(values) if values else None, f"n_tasks_at_{k}": len(values),
                     f"{field}_ci_low": low, f"{field}_ci_high": high})
        if len(values) < len(scores) and values:
            data[f"{field}_expected_denominator_lower_bound"] = sum(values) / len(scores)
    return data


def distribution(rows: list[Row], field: str) -> Row:
    values = [r[field] for r in rows if r.get(field) is not None]
    return {"n_samples": len(rows), "n_valid": len(values), "n_excluded": len(rows) - len(values),
            "mean": float(np.mean(values)) if values else None,
            "median": float(np.median(values)) if values else None,
            "q25": float(np.quantile(values, 0.25)) if values else None,
            "q75": float(np.quantile(values, 0.75)) if values else None}


def cross_consistency(coverage: list[Row], frameworks: list[str], expected: set[str]) -> list[Row]:
    result = []
    for (model,), rows in group(coverage, "model").items():
        flags = {(r["task_id"], r["framework"]): r["solved_within_five"] for r in rows}
        eligible = {task for task in expected if all(flags.get((task, f)) is not None for f in frameworks)}
        sets = {f: {task for task in eligible if flags[(task, f)]} for f in frameworks}
        every = len(set.intersection(*sets.values()))
        any_one = len(set.union(*sets.values()))
        counts: Row = {
            "model": model, "n_tasks_expected": len(expected), "n_tasks_paired": len(eligible),
            "all_frameworks_tasks": every, "any_framework_tasks": any_one,
            "all_frameworks_rate": every / len(eligible) if eligible else None,
            "any_framework_rate": any_one / len(eligible) if eligible else None,
        }
        for left, right in combinations(frameworks, 2):
            intersection = len(sets[left] & sets[right])
            union = len(sets[left] | sets[right])
            counts[f"{left}_{right}_intersection"] = intersection
            counts[f"{left}_{right}_union"] = union
            counts[f"{left}_{right}_jaccard"] = intersection / union if union else None
        result.append(counts)
    return result


def paper_comparison(baseline: list[Row], processes: list[Row], mode: str) -> list[Row]:
    # Sections V-A, Tables III–V of arXiv:2510.16779v1. Rounded percentages.
    references = [
        ("gpt-4.1", "pass_at_1", 0.35, "Table IV, T=0.8"),
        ("gpt-4.1", "pass_at_5", 0.38, "Table V, T=0.8"),
        ("gpt-4.1", "process_mean", 0.47, "Table III"),
        ("deepseek-r1", "pass_at_1", 0.38, "Section V-A"),
        ("deepseek-r1", "pass_at_5", 0.50, "Section V-A, 22/44"),
        ("gemini-2.5-flash", "pass_at_1", 0.38, "Table IV, T=0.8"),
        ("gemini-2.5-flash", "pass_at_5", 0.50, "Section V-A, 22/44"),
    ]
    measured = {r["model"]: r for r in baseline} if mode in {"upstream-replay", "fresh-baseline"} else {}
    process = {r["model"]: r for r in processes if r["original_pass_group"] == "all"}
    out = []
    for model, metric, value, source in references:
        row = measured.get(model, {})
        process_row = process.get(model, {}) if row else {}
        score = process_row.get("mean") if metric == "process_mean" else row.get(metric)
        n = (process_row.get("n_valid", 0) if metric == "process_mean"
             else row.get(f"n_tasks_at_{metric[-1]}", 0))
        out.append({"model": model, "metric": metric, "paper_reported": value, "paper_location": source,
                    "measured": score, "paper_n_tasks": 44, "measured_denominator": n,
                    "measured_denominator_kind": "valid_samples" if metric == "process_mean" else "tasks",
                    "measured_minus_paper": score - value if score is not None and n == 44
                    and metric != "process_mean" else None,
                    "comparison_note": "Adjusted ideal-circuit eligibility" if metric == "process_mean"
                    else "Paper dataset and model snapshot identity unverified"})
    return out


def aggregate(manifest: Row, rows: list[Row]) -> dict[str, list[Row]]:
    from .audit import STATE

    mode = manifest["mode"]
    config = manifest["configuration"]
    seed = config["seed"]
    planned = 1 if mode in {"canonical", "framework-validation"} else config["samples_per_task"]
    registry = {r["task_id"]: r for r in manifest["provenance"]["tasks"]}
    extensions = {r["task_id"]: r for r in manifest.get("matched_tasks", [])}
    observed = {r["task_id"] for r in rows}
    expected = (set(extensions) if extensions else set(STATE) if mode == "state-extension"
                else observed if mode == "fixture-smoke" else set(registry))
    uses_matched = mode in {"multiframework", "framework-fixture-smoke", "framework-validation"}
    field = "matched_semantic_pass" if uses_matched else "original_functional_pass"
    result: dict[str, list[Row]] = defaultdict(list)
    for (model, framework), samples in group(rows, "model", "framework").items():
        tags = {"model": model, "framework": framework}
        scores = task_scores(samples, expected, field, planned)
        summary = summarize(scores, seed)
        result["coverage"].extend({**tags, **row} for row in scores)
        if uses_matched:
            state = distribution([r for r in samples if r["category"] == "quantum_state_preparation"], "state_fidelity")
            proc = distribution([r for r in samples if r["task_id"] in extensions
                                 and extensions[r["task_id"]]["output_kind"] == "unitary"], "process_fidelity")
            compiled = sum(r["compile_status"] == "ok" for r in samples)
            ran = sum(r["runtime_status"] in {"passed", "test_failure"} for r in samples)
            runtime_failure = sum(r["runtime_status"] in {"runtime_error", "timeout", "worker_crash"} for r in samples)
            result["framework"].append({
                **tags, **summary,
                "n_compile_ok": compiled, "compile_success_rate": compiled / len(samples),
                "n_runtime_pass_or_semantic_failure": ran,
                "n_runtime_failure": runtime_failure, "runtime_failure_rate": runtime_failure / len(samples),
                "mean_state_fidelity": state["mean"], "n_state_valid": state["n_valid"],
                "n_state_excluded": state["n_excluded"], "mean_process_fidelity": proc["mean"],
                "n_process_valid": proc["n_valid"], "n_process_excluded": proc["n_excluded"],
                "n_process_state_only": len(samples) - proc["n_samples"],
            })
        elif mode != "state-extension":
            result["baseline"].append({**tags, **summary})
        for cat in sorted({registry[task]["category"] for task in expected}):
            selected = [s for s in scores if registry[s["task_id"]]["category"] == cat]
            result["category"].append({**tags, "category": cat, **summarize(selected, seed)})
        for status, subset in (("all", samples), ("pass", [r for r in samples if r.get(field) is True]),
                               ("fail", [r for r in samples if r.get(field) is False])):
            result["process"].append({**tags, "original_pass_group": status, "pass_metric": field,
                                      **distribution(subset, "process_fidelity"),
                                      "status_counts": dict(Counter(r["process_status"] for r in subset))})
        state_samples = [r for r in samples if r["task_id"] in STATE
                         and (r["state_status"] != "not_evaluated" or uses_matched)]
        if state_samples:
            for task_id in ["all", *sorted(STATE)]:
                subset = state_samples if task_id == "all" else [r for r in state_samples if r["task_id"] == task_id]
                subset_ids = expected & STATE if task_id == "all" else {task_id}
                fidelity = distribution(subset, "state_fidelity")
                diagnosed = [r for r in subset if r["state_fidelity"] is not None and r[field] is not None]
                cutoff = config["state_threshold"]
                result["state"].append({
                    **tags, "task_id": task_id, **fidelity,
                    "mean_process_fidelity": distribution(subset, "process_fidelity")["mean"],
                    "n_valid_process": sum(r["process_fidelity"] is not None for r in subset),
                    "n_valid_both": sum(r["state_fidelity"] is not None
                                        and r["process_fidelity"] is not None for r in subset),
                    "n_passing_high_state_low_process": sum(r[field] is True and r["state_fidelity"] >= cutoff
                        and r["process_fidelity"] is not None and r["process_fidelity"] < 0.5 for r in diagnosed),
                    "n_passing_below_state_threshold": sum(r[field] is True and r["state_fidelity"] < cutoff for r in diagnosed),
                    "n_failing_above_state_threshold": sum(r[field] is False and r["state_fidelity"] >= cutoff for r in diagnosed),
                    "state_threshold": cutoff, "pass_metric": field,
                    **summarize(task_scores(subset, subset_ids, field, planned), seed),
                })
        for (cat,), subset in group(samples, "category").items():
            errors = Counter((r["error_category"], r["error_confidence"]) for r in subset if r.get("error_category"))
            for (error, confidence), count in sorted(errors.items(), key=str):
                result["errors"].append({**tags, "category": cat, "error_category": error,
                                         "confidence": confidence, "count": count, "n_samples": len(subset)})
        state_only = mode == "state-extension"
        costs = [r["estimated_cost_usd"] for r in samples if not state_only and r["estimated_cost_usd"] is not None]
        durations = [r["latency_seconds"] for r in samples if not state_only and r["latency_seconds"] is not None]
        result["runtime"].append({
            **tags, "n_samples": len(samples), "n_tasks": len({r["task_id"] for r in samples}),
            "n_completed": sum(r["runtime_status"] in {"passed", "test_failure"} for r in samples),
            "n_timeouts": sum(r["runtime_status"] == "timeout" for r in samples),
            "n_invalid": sum(r["runtime_status"] in {"syntax_error", "runtime_error", "worker_crash",
                                                    "generation_error"} for r in samples),
            "n_excluded_noncomparable": sum(not r["comparable"] for r in samples),
            "n_skipped": summary["n_samples_planned"] - min(summary["n_samples_planned"], len(samples)),
            "status_counts": dict(Counter(r["runtime_status"] for r in samples)),
            "agent_api_estimated_cost_usd": sum(costs) if costs else
                (None if not state_only and any(r["source"] == "api" for r in samples) else 0.0),
            "n_samples_with_provider_cost": len(costs),
            "generation_latency_seconds_sum": sum(durations) if durations else None,
            "evaluation_seconds_sum": round(sum(r.get("state_evaluation_seconds", 0) if state_only
                                                else r["elapsed_seconds"] for r in samples), 3),
            "container_seconds_sum": round(sum((r.get("state_container_seconds") if state_only
                                               else r.get("container_elapsed_seconds")) or 0 for r in samples), 3),
        })
    if uses_matched and len(config["frameworks"]) > 1:
        result["consistency"] = cross_consistency(result["coverage"], config["frameworks"], expected)
    result["paper"] = paper_comparison(result["baseline"], result["process"], mode)
    result["manifest"] = [{**registry[task], "expected_in_run": task in expected,
                           "matched_frameworks": list(extensions[task]["frameworks"]) if task in extensions else [],
                           "verified_equivalence": extensions.get(task, {}).get("verified_equivalence")}
                          for task in sorted(registry)]
    return dict(result)
