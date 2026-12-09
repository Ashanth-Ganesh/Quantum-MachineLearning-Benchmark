"""Build research tables, figures and Markdown from saved artifacts only."""

from pathlib import Path
from typing import Any

from .aggregate import aggregate, group
from .audit import STATE
from .experiment import directories
from .io import ROOT, Row, atomic_text, read_json, read_jsonl, sha256, write_csv, write_json
from .plots import write_figures

TABLES = {
    "baseline": ("01_baseline_passk", ["model", "framework", "pass_at_1", "pass_at_5", "n_tasks_expected"]),
    "category": ("02_category_performance", ["model", "framework", "category", "pass_at_1", "pass_at_5"]),
    "process": ("03_process_fidelity", ["model", "framework", "original_pass_group", "n_samples", "n_valid", "mean"]),
    "errors": ("04_error_breakdown", ["model", "framework", "category", "error_category", "confidence", "count"]),
    "state": ("05_state_fidelity", ["model", "framework", "task_id", "n_samples", "n_valid", "mean"]),
    "framework": ("06_framework_comparison", ["model", "framework", "n_tasks_expected", "pass_at_1", "pass_at_5"]),
    "consistency": ("07_cross_framework_consistency", ["model", "n_tasks_paired", "all_frameworks_rate", "any_framework_rate"]),
    "paper": ("08_paper_vs_replication", ["model", "metric", "paper_reported", "measured", "measured_denominator"]),
    "runtime": ("09_cost_runtime", ["model", "framework", "n_samples", "n_completed", "evaluation_seconds_sum"]),
    "manifest": ("10_task_manifest", ["task_id", "category", "entry_point", "canonical_status"]),
    "coverage": ("12_task_coverage", ["task_id", "model", "framework", "n_scored", "solved_within_five"]),
    "state_samples": ("13_state_fidelity_samples", ["task_id", "model", "sample_index", "original_functional_pass",
                       "state_fidelity", "state_status", "process_fidelity", "process_status",
                       "measurement_distribution_similarity", "error_category"]),
    "paired": ("14_framework_task_pairs", ["task_id", "model"]),
    "generations": ("15_generation_metadata", ["model", "framework", "n_attempted", "n_responses",
                    "n_output_limit", "n_errors", "n_with_usage", "input_tokens_sum", "output_tokens_sum"]),
}

LABELS = {
    "canonical": "Canonical integrity audit",
    "upstream-replay": "Replay of released GPT-4.1 samples",
    "fresh-baseline": "Fresh original-arm replication",
    "state-extension": "State Fidelity evaluation of saved completions",
    "multiframework": "Matched-framework LLM evaluation",
    "framework-validation": "Matched-framework reference validation",
    "fixture-smoke": "DEMO ONLY · Handwritten original-test fixtures",
    "framework-fixture-smoke": "DEMO ONLY · Handwritten matched-framework fixtures",
}


def number(value: Any, places: int = 4) -> str:
    return "Unavailable" if value is None else f"{value:.{places}f}"


def modes(manifest: Row) -> str:
    name = manifest["mode"]
    if name == "state-extension":
        return name
    if name in {"multiframework", "framework-validation", "framework-fixture-smoke"}:
        return "multiframework"
    return "original"


def report(run_id: str) -> Row:
    run, out = directories(run_id)
    manifest = read_json(run / "manifest.json")
    mode = modes(manifest)
    result_file = run / f"evaluations/{mode}.jsonl"
    for key, filename in ((f"evaluation/{mode}", result_file),
                          ("raw_generations", run / "raw_generations/samples.jsonl")):
        if sha256(filename) != manifest["artifact_hashes"][key]:
            raise ValueError(f"Artifact hash has changed for {filename}.")
    rows = read_jsonl(result_file)
    tables = aggregate(manifest, rows)
    tables["generations"] = generation_rows(read_jsonl(run / "raw_generations/samples.jsonl"))
    tables["state_samples"] = [row for row in rows if row["task_id"] in STATE
                              and (row["state_status"] != "not_evaluated" or mode == "multiframework")]
    tables["paired"] = paired_rows(tables.get("coverage", [])) if tables.get("framework") else []
    ghz_path = run / "evaluations/ghz.json"
    ghz = read_json(ghz_path) if ghz_path.exists() else None
    if ghz is not None and manifest["artifact_hashes"]["ghz"] != sha256(ghz_path):
        raise ValueError("The saved GHZ demonstration changed.")
    for key, (stem, fields) in TABLES.items():
        data = tables.get(key, [])
        write_csv(out / "tables" / f"{stem}.csv", data, fields)
        write_json(run / "metrics" / f"{stem}.json", data)
        write_csv(run / "metrics" / f"{stem}.csv", data, fields)
    missing = write_figures(out / "figures", tables, rows, ghz)
    missing_path = out / "figures/NOT_AVAILABLE.md"
    if missing:
        atomic_text(missing_path, "# Figures unavailable for this run\n\n"
                    + "".join(f"- `{key}` · {reason}\n" for key, reason in missing.items()))
    else:
        missing_path.unlink(missing_ok=True)
    console = [f"Run ID {run_id} · {manifest['provenance']['dataset_variant']} · {len(rows)} evaluation rows. "
               f"Dataset SHA-256 {manifest['provenance']['dataset_sha256']}."]
    for r in tables.get("baseline", []) + tables.get("framework", []):
        console.append(f"{r['model']} {r['framework']} · Pass@1 {number(r['pass_at_1'])} "
                       f"({r['n_tasks_at_1']} tasks), Pass@5 {number(r['pass_at_5'])} ({r['n_tasks_at_5']} tasks).")
    for r in tables.get("state", []):
        if r["task_id"] == "all":
            console.append(f"{r['model']} {r['framework']} · state mean {number(r['mean'])} "
                           f"({r['n_valid']}/{r['n_samples']} valid), process mean {number(r['mean_process_fidelity'])}.")
    for r in tables.get("runtime", []):
        console.append(f"{r['model']} {r['framework']} · {r['n_invalid']} invalid, {r['n_timeouts']} timeouts, "
                       f"{r['n_excluded_noncomparable']} noncomparable, {r['n_skipped']} unattempted. "
                       f"Evaluation {r['evaluation_seconds_sum']:.2f}s total worker time. "
                       f"New API USD {number(r['agent_api_estimated_cost_usd'], 2)}.")
    summary = {
        "run_id": run_id, "mode": manifest["mode"], "dataset_variant": manifest["provenance"]["dataset_variant"],
        "dataset_sha256": manifest["provenance"]["dataset_sha256"],
        "evaluated_models": sorted({row["model"] for row in rows}), "n_rows": len(rows), "ghz": ghz,
        "baseline": tables.get("baseline", []), "state": tables.get("state", []),
        "process": tables.get("process", []), "framework": tables.get("framework", []),
        "consistency": tables.get("consistency", []), "runtime": tables.get("runtime", []),
        "generations": tables["generations"],
        "paper": tables["paper"], "console": console, "report": f"reports/{run_id}/report.md",
        "tables": {key: f"tables/{stem}.csv" for key, (stem, _) in TABLES.items()},
        "figures": [path.name for path in sorted((out / "figures").glob("*.png"))],
    }
    write_json(out / "summary.json", summary)
    atomic_text(out / "report.md", markdown(manifest, summary, tables, result_file))
    return summary


def generation_rows(raw: list[Row]) -> list[Row]:
    rows = []
    for (model, framework), samples in group(raw, "model", "framework").items():
        with_usage = [row for row in samples if row["input_tokens"] is not None and row["output_tokens"] is not None]
        ok = sum(row["generation_status"] == "ok" for row in samples)
        rows.append({
            "model": model, "framework": framework, "n_attempted": len(samples), "n_responses": ok,
            "n_output_limit": sum(row.get("finish_reason") == "length" for row in samples),
            "n_errors": len(samples) - ok, "n_with_usage": len(with_usage),
            "input_tokens_sum": sum(row["input_tokens"] for row in with_usage) if with_usage else None,
            "output_tokens_sum": sum(row["output_tokens"] for row in with_usage) if with_usage else None,
            "source": sorted({row["source"] for row in samples}),
            "provider_models": sorted({row["provider_model"] for row in samples if row.get("provider_model")}),
        })
    return rows


def paired_rows(coverage: list[Row]) -> list[Row]:
    paired = {}
    for r in coverage:
        task, model, framework = r["task_id"], r["model"], r["framework"]
        base = paired.setdefault((model, task), {"task_id": task, "model": model})
        for field in ("n_scored", "n_correct", "pass_at_1", "pass_at_5", "solved_within_five"):
            base[f"{framework}_{field}"] = r[field]
    return list(paired.values())


def markdown(manifest: Row, summary: Row, tables: dict[str, list[Row]], result_file: Path) -> str:
    run_id = manifest["run_id"]
    variant = summary["dataset_variant"]
    label = LABELS[manifest["mode"]]
    if manifest.get("fixture"):
        label = "DEMO ONLY · State Fidelity of handwritten fixtures"
    config = manifest["configuration"]
    original = tables.get("baseline", [])
    frameworks = tables.get("framework", [])
    lines = [
        f"# {label}", "",
        f"Run `{run_id}` used `{variant}` with SHA-256 `{summary['dataset_sha256']}`.",
        f"Saved {summary['n_rows']} evaluation rows. "
        f"[Manifest](../../runs/{run_id}/manifest.json) · "
        f"[Evaluation JSONL](../../{result_file.relative_to(ROOT).as_posix()}) · [Summary](summary.json)", "",
        "## Research questions and methods", "",
        "The original arm estimates how often code passes the released tests. The state arm asks whether "
        "a program prepares its specified output state even when its full unitary differs from the reference. "
        "The matched arm tests whether model success transfers across Qiskit, Cirq and PennyLane under shared semantics.", "",
        f"Pass@K is averaged over eligible tasks using the HumanEval estimator. Bars show task-bootstrap 95% "
        f"percentile intervals from 5,000 draws. The experiment seed was {config['seed']}. "
        "A timeout or crash counts as a failed generation when the reference environment is valid. "
        "Tasks with nonpassing canonical tests are excluded from the comparable original scores. "
        "The coverage table retains expected, attempted, scored and excluded rows. "
        "[Coverage table](tables/12_task_coverage.csv)", "",
        "| Component | Reproduction fidelity |",
        "|---|---|",
        "| Released code and functional criteria | Pinned upstream evaluator and unmodified selected test bodies |",
        "| Historical dataset and exact LLM snapshots | Exact experimental identities unavailable |",
        "| Runtime | Python 3.10 and Qiskit 0.46, Linux CPU packages listed in the manifest |",
        "| Generation | Released sample strings used verbatim for replay. Fresh requests use the saved prompt and settings. |",
        "| Shot-based tests | Original shot calls with seeded Python, NumPy and otherwise-unseeded Aer draws |",
        "| Process Fidelity | Unitary trace comparison, with terminal measurements removed from copies for ideal-core diagnostics |", "",
    ]
    if original or frameworks:
        rows = original + frameworks
        lines += ["## Functional results", "",
                  "| Model | Framework | Pass@1 | Pass@5 | Eligible tasks (1/5) | Planned task set | Scored samples |",
                  "|---|---|---:|---:|---:|---:|---:|"]
        lines.extend(f"| {r['model']} | {r['framework']} | {number(r['pass_at_1'])} | {number(r['pass_at_5'])} | "
                     f"{r['n_tasks_at_1']}/{r['n_tasks_at_5']} | {r['n_tasks_expected']} | {r['n_samples_scored']} |"
                     for r in rows)
        lines += ["", "[Original results](tables/01_baseline_passk.csv) · "
                  "[Category results](tables/02_category_performance.csv) · "
                  "[Matched results](tables/06_framework_comparison.csv)", ""]
        for r in rows:
            if "pass_at_5_expected_denominator_lower_bound" in r:
                lines += [f"{r['model']} has a conservative Pass@5 lower bound of "
                          f"{number(r['pass_at_5_expected_denominator_lower_bound'])} across all "
                          f"{r['n_tasks_expected']} expected tasks.", ""]
    if manifest["mode"] in {"upstream-replay", "fresh-baseline"}:
        lines += ["## Paper comparison", "",
                  "The paper reports GPT-4.1 Pass@1 0.35 and Pass@5 0.38 at temperature 0.8, with mean Process "
                  "Fidelity 0.47. Its strongest models, DeepSeek R1 and Gemini 2.5 Flash, each solved 22/44. "
                  "The replay uses the public example generations. Exact original generations and simulator draws "
                  "are unavailable. Data corrections, test eligibility and unknown model snapshot can affect the difference. "
                  "[Paper, Sections IV–V](https://arxiv.org/abs/2510.16779v1) · "
                  "[Paper vs. measured table](tables/08_paper_vs_replication.csv)", ""]
    valid_process = [r for r in tables.get("process", []) if r["n_valid"]]
    if valid_process:
        lines += ["## Process Fidelity and failure analysis", ""]
        for r in valid_process:
            lines.append(f"- {r['model']} / {r['framework']} ({r['original_pass_group']}) averaged "
                         f"{number(r['mean'])} across {r['n_valid']}/{r['n_samples']} eligible unitary comparisons.")
        lines += ["", "Process scores use registered representative inputs for parameterized circuits. "
                  f"The exact operator limit was {config['max_exact_qubits']} qubits. "
                  "Dynamic circuits, channels and invalid outputs have distinct exclusion reasons. "
                  "Trace-based error labels are heuristic. For manual confirmation, review each saved traceback "
                  "against its task, identify all supported causes, and retain unclassified when evidence is insufficient. "
                  "[Process statistics and exclusion reasons](tables/03_process_fidelity.csv) · "
                  "[Error counts](tables/04_error_breakdown.csv)", ""]
    state = [r for r in tables.get("state", []) if r["task_id"] == "all"]
    if state:
        lines += ["## Task-aware State Fidelity", ""]
        if manifest.get("parent_run"):
            parent = manifest["parent_run"]
            lines.append(f"The state arm reused the six preparation tasks from [{parent}](../{parent}/report.md). "
                         "Original functional outcomes are carried forward unchanged.")
        for r in state:
            lines.append(f"- {r['model']} / {r['framework']} measured mean State Fidelity {number(r['mean'])} "
                         f"({r['n_valid']}/{r['n_samples']} valid), with {r['n_valid_both']} valid paired scores. "
                         f"{r['n_passing_high_state_low_process']} passing rows had State Fidelity ≥ {r['state_threshold']} "
                         f"and Process Fidelity < 0.5. {r['n_passing_below_state_threshold']} passing rows fell below the "
                         "state threshold.")
        if (ghz := summary["ghz"]) is not None:
            lines += ["", f"The four-qubit chain and star produced State Fidelity {ghz['state_fidelity']:.4f} and "
                      f"Process Fidelity {ghz['process_fidelity']:.4f}. Opposite-phase Bell states gave "
                      f"State Fidelity {ghz['bell_opposite_phase_state_fidelity']:.4f} and basis-distribution "
                      f"similarity {ghz['bell_measurement_similarity']:.4f}. [Controlled GHZ figure](figures/06_ghz_demo.png)"]
        lines += ["", "[Per-task statistics](tables/05_state_fidelity.csv) · "
                  "[Per-sample scores](tables/13_state_fidelity_samples.csv)", ""]
    if frameworks:
        lines += ["## Matched framework semantics", "",
                  "Logical arrays use q0 first as the most significant bit. Qiskit arrays reverse tensor axes, "
                  "Cirq uses explicit LineQubit order, and PennyLane uses explicit wire order. "
                  "Every matched canonical program is checked against independent statevectors or matrices. "
                  "Matched states use the requested terminal measurement contract. Unitary tasks enforce the same gate set "
                  "across libraries. The subset has limited statistical power. "
                  "[Paired task results](tables/14_framework_task_pairs.csv)", ""]
        for r in tables.get("consistency", []):
            lines.append(f"- {r['model']} solved {r['all_frameworks_tasks']}/{r['n_tasks_paired']} paired tasks in "
                         f"all three frameworks and {r['any_framework_tasks']}/{r['n_tasks_paired']} in at least one.")
        lines += ["", "QuanBench+ already benchmarked 42 aligned tasks in these libraries. "
                  "This experiment studies a small independently checked subset alongside the original replay and state diagnostics. "
                  "[QuanBench+](https://arxiv.org/abs/2604.08570v2)", ""]
    lines += ["## Runtime, threats and reproducibility", "",
              "Each completion ran in a disposable unprivileged Docker container with a read-only filesystem, no network, "
              "bounded memory, CPU, PIDs and wall time, and no credential or host bind mounts. "
              "Tests and generated code share the upstream evaluator's Python namespace, which can affect score integrity "
              "for adversarial submissions. The replay evaluates only one released model. "
              "[Runtime and estimated API costs](tables/09_cost_runtime.csv)", "",
              *[f"- {row}" for row in summary["console"][1:]], "",
              f"`python -m qbext.cli report --run-id {run_id}` rebuilds the tables and figures without simulation or model calls.",
              "Use the repository [README](../../README.md) for setup and run commands. "
              "[Canonical audit](../audit.md) · [Artifact hashes](../../runs/" + run_id + "/manifest.json) · "
              "[Author code](https://github.com/GuoXiaoYu1125/Quanbench)", ""]
    return "\n".join(lines)
