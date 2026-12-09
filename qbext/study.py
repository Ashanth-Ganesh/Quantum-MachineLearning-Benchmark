"""Combine the completed scientific arms into one research deliverable."""

from pathlib import Path
from shutil import copyfile
from collections import Counter

from .experiment import directories
from .io import ROOT, Row, atomic_text, read_json, read_jsonl, sha256, write_csv, write_json
from .plots import FRAMEWORK
from .report import TABLES, number, report

FIGURE_ARMS = {
    "01": "baseline", "02": "baseline", "03": "baseline", "04": "baseline",
    "05": "state", "06": "state", "07": "framework", "08": "framework",
    "09": "framework", "10": "baseline", "11": "state",
}
TABLE_ARMS = {
    "baseline": "baseline", "category": "baseline", "process": "baseline",
    "errors": "baseline", "state": "state", "framework": "framework", "consistency": "framework",
    "paper": "baseline", "manifest": "framework", "coverage": "baseline", "state_samples": "state",
    "paired": "framework", "generations": "framework",
}


def _load(resolved: dict[str, str], key: str) -> tuple[Row, Row, Path]:
    run_id = resolved[key]
    run, result = directories(run_id)
    return report(run_id), read_json(run / "manifest.json"), result


def historical_pairs(baseline: str, historical: str) -> list[Row]:
    files = [directories(name)[0] / "metrics/12_task_coverage.json" for name in (baseline, historical)]
    current, old = ({(row["model"], row["task_id"]): row for row in read_json(path)} for path in files)
    pairs = []
    for model, task in sorted(current.keys() & old.keys()):
        a, b = current[(model, task)], old[(model, task)]
        if a["pass_at_5"] is not None and b["pass_at_5"] is not None:
            pairs.append({"model": model, "task_id": task, "corrected_n_scored": a["n_scored"],
                          "historical_n_scored": b["n_scored"], "corrected_pass_at_1": a["pass_at_1"],
                          "historical_pass_at_1": b["pass_at_1"], "corrected_pass_at_5": a["pass_at_5"],
                          "historical_pass_at_5": b["pass_at_5"]})
    return pairs


def build_study(baseline: str, state: str, framework: str, historical: str | None) -> Path:
    arms = {"baseline": baseline, "state": state, "framework": framework}
    if historical:
        arms["historical"] = historical
    loaded = {key: _load(arms, key) for key in arms}
    base, base_meta, _ = loaded["baseline"]
    states, state_meta, _ = loaded["state"]
    cross, cross_meta, _ = loaded["framework"]
    if state_meta["parent_run"] != baseline:
        raise ValueError("The state arm must reuse the selected baseline.")
    if base["mode"] not in {"upstream-replay", "fresh-baseline"} or states["mode"] != "state-extension":
        raise ValueError("The study requires a measured original arm and its state extension.")
    if cross["mode"] not in {"multiframework", "framework-fixture-smoke"}:
        raise ValueError("Select a generated or fixture matched framework run.")
    out = ROOT / "reports/final"
    (out / "tables").mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    for key, arm in TABLE_ARMS.items():
        stem = TABLES[key][0]
        copyfile(loaded[arm][2] / f"tables/{stem}.csv", out / f"tables/{stem}.csv")
    cost_rows = [{**row, "arm": arm, "run_id": summary["run_id"]}
                 for arm, (summary, _, _) in loaded.items() for row in summary["runtime"]]
    write_csv(out / "tables" / "09_cost_runtime.csv", cost_rows, ["arm", "run_id"])
    if historical:
        h, _, _ = loaded["historical"]
        write_csv(out / "tables/historical_public_passk.csv", h["baseline"])
        write_csv(out / "tables/historical_common_tasks.csv", historical_pairs(baseline, historical),
                  ["model", "task_id", "corrected_n_scored", "historical_n_scored"])
    for alt, name in (("framework", "framework_errors"), ("state", "state_process_exclusions")):
        number_part = "04_error_breakdown" if alt == "framework" else "03_process_fidelity"
        copyfile(loaded[alt][2] / f"tables/{number_part}.csv", out / f"tables/{name}.csv")
    missing = []
    for prefix, arm in FIGURE_ARMS.items():
        images = sorted((loaded[arm][2] / "figures").glob(f"{prefix}_*.*"))
        for previous in (out / "figures").glob(f"{prefix}_*.*"):
            if previous.name not in {image.name for image in images}:
                previous.unlink()
        if not images:
            missing.append(f"Figure {prefix} is unavailable in [{arms[arm]}](../{arms[arm]}/figures/NOT_AVAILABLE.md).")
        for image in images:
            copyfile(image, out / "figures" / image.name)
    if missing:
        atomic_text(out / "figures/NOT_AVAILABLE.md", "# Unavailable figures\n\n" +
                    "".join(f"- {line}\n" for line in missing))
    else:
        (out / "figures/NOT_AVAILABLE.md").unlink(missing_ok=True)
    report_file = out / "report.md"
    atomic_text(report_file, markdown(loaded))
    write_json(out / "summary.json", {"arms": {key: {"run_id": arms[key], "summary": summary,
                                                   "artifact_hashes": meta["artifact_hashes"]}
                                             for key, (summary, meta, _) in loaded.items()},
                                     "report": "reports/final/report.md",
                                     "tables": {p.name: sha256(p) for p in sorted((out / "tables").glob("*.csv"))},
                                     "figures": {p.name: sha256(p) for p in sorted((out / "figures").glob("*"))}})
    return report_file


def markdown(loaded: dict[str, tuple[Row, Row, Path]]) -> str:
    base, meta, _ = loaded["baseline"]
    states, s_meta, _ = loaded["state"]
    cross, c_meta, _ = loaded["framework"]
    original, state_id, cross_id = (r["run_id"] for r in (base, states, cross))
    gpt = next((r for r in base["baseline"] if r["model"] == "gpt-4.1"), base["baseline"][0])
    gpt_model = gpt["model"]
    proc = next(r for r in base["process"] if r["model"] == gpt_model and r["original_pass_group"] == "all")
    baseline_errors = Counter()
    for row in read_json(directories(original)[0] / "metrics/04_error_breakdown.json"):
        if row["model"] == gpt_model:
            baseline_errors[row["error_category"]] += row["count"]
    common_errors = ", ".join(f"{name.replace('_', ' ')} ({count})"
                              for name, count in baseline_errors.most_common(4))
    deviations = [r for r in base["paper"] if r["measured_minus_paper"] is not None]
    deviation_text = " ".join(f"Observed {r['metric'].replace('pass_at_', 'Pass@')} differed by "
                              f"{100 * r['measured_minus_paper']:+.2f} percentage points."
                              for r in deviations)
    repeat_path = directories(original)[0] / "evaluations/repeat-verification.json"
    repeat_text = ""
    if repeat_path.exists():
        repeat = read_json(repeat_path)
        if repeat["audited_evaluation_sha256"] == meta["artifact_hashes"]["evaluation/original"]:
            repeat_text = (f"The two seeded replay executions agreed on "
                           f"{repeat['n_matching_original_outcomes']}/{repeat['n_samples']} original outcomes. "
                           f"[Repeat check](../../runs/{original}/evaluations/repeat-verification.json)")
    ghz = states["ghz"]
    expected = cross["framework"][0]["n_tasks_expected"]
    is_demo = cross["mode"] == "framework-fixture-smoke"
    cross_name = "Handwritten fixtures · demo only" if is_demo else ", ".join(cross["evaluated_models"])
    amounts = [row["agent_api_estimated_cost_usd"] for summary, _, _ in loaded.values() for row in summary["runtime"]]
    cost = (f"Estimated new API charges were USD {sum(amounts):.2f}."
            if all(value is not None for value in amounts) else "Some new API charges are unavailable.")
    generated_match = (c_meta["configuration"]["generation"].get("models") or [{}])[0]
    snapshot = generated_match.get("snapshot") or {}
    matched_method = ("The fixture arm includes known failures by construction." if is_demo else
        f"Configured output limit was {c_meta['configuration']['generation']['max_output_tokens']} tokens. "
        + (f"Local inference used {snapshot['runtime']} with checksum-pinned {snapshot['quantization']} weights. "
           if snapshot.get("runtime") and snapshot.get("quantization") else "")
        + "The study covers this task set and the listed models.")
    state_row = next((r for r in states["state"] if r["model"] == gpt_model and r["task_id"] == "all"),
                     next(r for r in states["state"] if r["task_id"] == "all"))
    state_rows = read_jsonl(directories(state_id)[0] / "evaluations/state-extension.jsonl")
    examples = [row for row in state_rows if row["model"] == gpt_model and row["original_functional_pass"] is True
                and row["state_fidelity"] is not None and row["state_fidelity"] >= state_row["state_threshold"]
                and row["process_fidelity"] is not None and row["process_fidelity"] < 0.5]
    example_text = ""
    if examples:
        example = min(examples, key=lambda row: row["process_fidelity"])
        example_text = (f"Task {example['task_id']}, sample index {example['sample_index']} (zero-based), scored "
                        f"{example['state_fidelity']:.4f} for state and {example['process_fidelity']:.4f} for process. ")
    corrections = ", ".join(meta["provenance"]["corrected_vs_historical"])
    lines = [
        "# QuanBench reproduction and semantic evaluation", "",
        "## Results at a glance", "",
        f"- **Original evaluation.** {gpt_model} achieved Pass@1 **{number(gpt['pass_at_1'])}** "
        f"and Pass@5 **{number(gpt['pass_at_5'])}** on {gpt['n_tasks_at_5']}/{gpt['n_tasks_expected']} "
        f"eligible tasks. It solved {gpt['n_tasks_solved_within_five']} tasks within five attempts. "
        f"[Original run](../{original}/report.md)",
        f"- **Task-aware state evaluation.** Mean State Fidelity was **{number(state_row['mean'])}** "
        f"on {state_row['n_valid']}/{state_row['n_samples']} valid comparisons across six preparation tasks. "
        f"The controlled GHZ pair scored **{ghz['state_fidelity']:.4f}** for state and "
        f"**{ghz['process_fidelity']:.4f}** for process. [State extension](../{state_id}/report.md)",
        f"- **Matched frameworks.** {cross_name} was evaluated on {expected} shared tasks in Qiskit, Cirq and PennyLane. "
        f"The three reference sets agreed with independently specified targets. [Matched run](../{cross_id}/report.md)",
        f"- **Cost.** {cost}", "",
        "## Research questions and methods", "",
        "The original arm asks how often the released completions pass the authors' tests. The state arm "
        "asks whether a task-specific initial state explains low process overlap among correct preparations. "
        "The framework arm asks whether one model solves the same task across three native Python interfaces.", "",
        "| Component | Method and reproduction status |",
        "|---|---|",
        "| Corpus and prompts | 44 corrected public tasks, 32 algorithms, 6 state-preparation tasks, "
        "5 gate decompositions, 1 machine-learning task. Categories inferred from task source. |",
        "| Released completions | 220 complete GPT-4.1 solution strings, five per task. Filename specifies T=0.8. "
        "Exact provider snapshot, chat wrapper and historical generation seeds are unavailable. |",
        "| Functional correctness | Upstream evaluator, unmodified released test bodies and thresholds. "
        "Python and NumPy seeded per sample. Aer seed streams supplement tests' explicit seeds. |",
        "| Execution | Linux CPU containers, Python 3.10.22, Qiskit 0.46.0, Aer 0.14.0.1. "
        "Quantum ML runs native PennyLane 0.33.1 and checksum-verified offline MNIST. |",
        "| Fidelity | Exact pure-state overlap or normalized unitary trace on registered inputs. "
        "Baseline measured circuits may contribute ideal-core Process Fidelity after terminal measurements are removed. |",
        "| Historically exact numeric replication | Unavailable. The current corrected file and September 2025 public snapshot "
        "are versioned separately. The dataset used for the paper figures is unconfirmed. |", "",
        "Pass@K uses the unbiased HumanEval estimator with equal weighting per eligible task. "
        "Bootstrap intervals resample tasks 5,000 times and do not estimate variation from rerunning model inference. "
        "Candidate failure includes exceptions, parse errors and timeouts. A failing canonical reference marks "
        "the task noncomparable for original-test aggregates. [Audit and provenance](../audit.md)", "",
        "## Original experiment replay", "",
        f"The corrected canonical audit passed {sum(t.get('canonical_status') == 'passed' for t in meta['provenance']['tasks'])}/44 tests. "
        f"The replay scored {gpt['n_samples_scored']}/{gpt['n_samples_attempted']} candidate rows. "
        f"Task-bootstrap 95% intervals were [{number(gpt['pass_at_1_ci_low'])}, {number(gpt['pass_at_1_ci_high'])}] for Pass@1 "
        f"and [{number(gpt['pass_at_5_ci_low'])}, {number(gpt['pass_at_5_ci_high'])}] for Pass@5.", "",
        repeat_text, "",
        "![Pass@K with task bootstrap intervals](figures/01_pass_at_k.png)", "",
        "![Task coverage for five attempts on each original task](figures/02_task_coverage_heatmap.png)", "",
        f"Mean Process Fidelity was **{number(proc['mean'])}** over {proc['n_valid']}/{proc['n_samples']} rows. "
        f"There were {proc['n_excluded']} exclusions covering unavailable operators, dynamic behavior, the exact simulation limit, "
        "the different return signature of task 38 and extraction errors. Terminal-measurement removal and "
        "fixed diagnostic parameter inputs make the fidelity estimate an approximation to the paper's eligibility protocol. "
        "[Process distributions and exclusion counts](tables/03_process_fidelity.csv) · "
        "[Trace-based errors](tables/04_error_breakdown.csv)", "",
        f"The most frequent trace labels were {common_errors}. A failure can have multiple plausible causes. "
        "The label counts measure this replay's traces under the supplied rules.", "",
        "The paper reports GPT-4.1 Pass@1 0.35, Pass@5 0.38 and mean Process Fidelity 0.47 at T=0.8. "
        "DeepSeek R1 and Gemini 2.5 Flash each solved 22/44 in the paper. "
        f"Only GPT-4.1 was released for the 44-task replay. {deviation_text} "
        "Corrections, unknown sampling conditions and differences in "
        "fidelity eligibility limit direct attribution of the deviations. "
        "[Paper tables III–V](https://arxiv.org/abs/2510.16779v1) · [Paper vs. replay](tables/08_paper_vs_replication.csv)", "",
        f"The corrected and packaged datasets are byte-identical at the pinned commit. "
        f"Fields for tasks {corrections} differ from the September 2025 public dataset.", "",
    ]
    if "historical" in loaded:
        historical, h_meta, _ = loaded["historical"]
        h_row = historical["baseline"][0]
        invalid = [t["task_id"] for t in h_meta["provenance"]["tasks"] if t.get("canonical_status") != "passed"]
        pairs = [pair for pair in historical_pairs(original, historical["run_id"]) if pair["model"] == gpt_model]
        equal = sum(pair["corrected_pass_at_1"] == pair["historical_pass_at_1"] and
                    pair["corrected_pass_at_5"] == pair["historical_pass_at_5"] for pair in pairs)
        lines += [
            f"The separate historical replay yielded Pass@1 **{number(h_row['pass_at_1'])}** and Pass@5 "
            f"**{number(h_row['pass_at_5'])}** on {h_row['n_tasks_at_5']}/44 comparable tasks. "
            f"Canonical checks failed for {', '.join(invalid)}. "
            "The smaller denominator limits comparisons with the 44-task paper and corrected replay. "
            f"[Historical replay](../{historical['run_id']}/report.md) · [Historical audit](../audit-historical.md)", "",
            f"On tasks eligible in both replays, {equal}/{len(pairs)} shared tasks had the same task-level "
            "Pass@1 and Pass@5. [Common-task comparison](tables/historical_common_tasks.csv)", "",
        ]
    lines += [
        "## State Fidelity extension", "",
        f"The same saved {gpt_model} completions retained their original pass/fail status. "
        f"The mean over {state_row['n_valid_process']} valid Process scores was {number(state_row['mean_process_fidelity'])}. "
        f"Among original-test passes, {state_row['n_passing_high_state_low_process']} reached State Fidelity at least "
        f"{state_row['state_threshold']} and Process Fidelity below 0.5. "
        + example_text
        + "State Fidelity tests the specified output for one input. Process Fidelity compares the operation across its whole input space.", "",
        "Task 36 starts in the positive Bell state, which the original tests prepend. Task 19 uses the "
        "canonical physical state in the declared logical order because upstream reverses the classical measurement map. "
        "The per-sample output also scores the ket labels interpreted in Qiskit's native order. "
        "Dynamic control, intermediate measurements, reset and mismatched dimensions are excluded from the pure-state diagnostic. "
        "[State scores](tables/05_state_fidelity.csv) · [Per-sample records](tables/13_state_fidelity_samples.csv)", "",
        "![State Fidelity versus Process Fidelity](figures/05_state_vs_process_fidelity.png)", "",
        "The four-qubit GHZ star and chain agree on the all-zero input. The opposite-phase Bell fixture gave "
        f"State Fidelity {ghz['bell_opposite_phase_state_fidelity']:.4f} despite identical basis measurement probabilities. "
        "[Controlled fixture results](../fixture-state/report.md)", "",
        "![Four-qubit GHZ controlled pair](figures/06_ghz_demo.png)", "",
        "## Matched-framework extension", "",
        f"The matched tasks are {', '.join(t['task_id'] for t in c_meta['matched_tasks'])}. Six tasks use independently specified "
        "ideal states and a native terminal measurement contract. Three use mathematical gate matrices with an allowed gate set. "
        "Logical bitstrings use q0 first. Qiskit arrays are explicitly reversed into that convention. Cirq and PennyLane "
        "receive explicit qubit or wire order. Asymmetric basis tests and controlled-X probes passed in every framework. "
        "Task 27 follows the unmeasured prompt in the matched arm. [Reference validation](../framework-validation/report.md)", "",
        f"Model or fixture set **{cross_name}**. The protocol used {c_meta['configuration']['samples_per_task']} "
        f"candidates per task and framework at temperature {c_meta['configuration']['temperature']} for generated samples. "
        + matched_method,
        "", "| Model | Framework | Pass@1 | Pass@5 | Solved | Compiled | Mean State Fidelity (valid) | Mean Process Fidelity (valid) |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in sorted(cross["framework"], key=lambda r: (r["model"], list(FRAMEWORK).index(r["framework"]))):
        lines.append(f"| {r['model']} | {FRAMEWORK[r['framework']]} | {number(r['pass_at_1'])} | {number(r['pass_at_5'])} | "
                     f"{r['n_tasks_solved_within_five']}/{r['n_tasks_at_5']} | "
                     f"{r['n_compile_ok']}/{r['n_samples_attempted']} | "
                     f"{number(r['mean_state_fidelity'])} ({r['n_state_valid']}) | "
                     f"{number(r['mean_process_fidelity'])} ({r['n_process_valid']}) |")
    lines += [""]
    for r in cross["consistency"]:
        lines += [f"For {r['model']}, of {r['n_tasks_paired']} fully paired tasks, {r['all_frameworks_tasks']} were solved in all three "
                  f"frameworks and {r['any_framework_tasks']} in at least one. The table gives within-model paired outcomes "
                  "and denominators. [Paired tasks](tables/14_framework_task_pairs.csv) · "
                  "[Consistency and Jaccard](tables/07_cross_framework_consistency.csv)", ""]
    if not is_demo:
        for model in cross["evaluated_models"]:
            requests = [row for row in cross["generations"] if row["model"] == model]
            lines += [f"- {model} hit the output token limit in "
                      f"{sum(r['n_output_limit'] for r in requests)}/{sum(r['n_attempted'] for r in requests)} responses. "
                      "[Generation metadata](tables/15_generation_metadata.csv)"]
        lines.append("")
    lines += [
        "![Matched model Pass@K](figures/07_framework_pass_at_k.png)", "",
        "QuanBench+ previously benchmarked the same three frameworks on 42 aligned tasks. "
        "This study's scope is the corrected replay, task-aware state diagnostics and an independently checked matched subset. "
        "[Slim et al., QuanBench+](https://arxiv.org/abs/2604.08570v2)", "",
        "## Limitations and reproducibility", "",
        "One public model release and the small local checkpoints support narrow conclusions. Upstream tests compare "
        "a mixture of probabilistic outputs, static constraints and other behavior. Passing one task's tests can "
        "leave alternate inputs and phases untested. The inferred categories and trace-based classifications "
        "should be checked manually before using category counts outside this study. The local results have low "
        "statistical power and framework return contracts add API-specific requirements.", "",
        "Workers run unprivileged with no network or host mounts. The upstream evaluator executes tests and candidates "
        "in one namespace within the container. A malicious candidate could invalidate its score even though the worker "
        "limits filesystem, credential, process and network access. "
        "[Cost and runtime](tables/09_cost_runtime.csv) · [Task coverage and provenance](tables/10_task_manifest.csv)", "",
        f"- Original dataset SHA-256 `{base['dataset_sha256']}`.",
        f"- Original raw generations SHA-256 `{meta['artifact_hashes']['raw_generations']}`.",
        f"- State parent evaluation SHA-256 `{s_meta['parent_hashes']['evaluation/original']}`.",
        f"- Matched raw generations SHA-256 `{c_meta['artifact_hashes']['raw_generations']}`.", "",
        "```powershell",
        "python -m qbext.cli audit",
        f"python -m qbext.cli upstream-replay --run-id {original}",
        f"python -m qbext.cli evaluate --mode state-extension --input-run {original} --run-id {state_id}",
        "python -m qbext.cli validate-frameworks",
        *([f"python -m qbext.cli combine-matched --run-id {cross_id} "
           + " ".join(source["run_id"] for source in c_meta["combined_sources"])]
          if c_meta.get("combined_sources") else []),
        f"python -m qbext.cli report --run-id {cross_id}",
        f"python -m qbext.cli study --baseline {original} --state {state_id} --framework {cross_id}"
        + (f" --historical {loaded['historical'][0]['run_id']}" if "historical" in loaded else ""),
        "```", "",
        "The report and study commands read saved data and regenerate figures without launching simulations or model calls. "
        "[Setup and local model commands](../../README.md) · [Machine-readable summary](summary.json) · "
        "[QuanBench author code](https://github.com/GuoXiaoYu1125/Quanbench)", "",
    ]
    return "\n".join(lines)


def temperature_table(run_ids: list[str]) -> Path:
    """Summarize saved fresh original runs at user-selected temperatures."""
    if len(set(run_ids)) != len(run_ids) or len(run_ids) < 2:
        raise ValueError("Supply two or more distinct fresh original run IDs.")
    rows = []
    signatures = set()
    for run_id in run_ids:
        run, _ = directories(run_id)
        manifest = read_json(run / "manifest.json")
        if manifest["mode"] != "fresh-baseline":
            raise ValueError("A temperature comparison requires fresh original-arm runs.")
        cfg = manifest["configuration"]
        saved = report(run_id)
        signatures.add((saved["dataset_sha256"], tuple(saved["evaluated_models"])))
        rows.extend({"run_id": run_id, "temperature_requested": cfg["temperature"],
                     "samples_per_task": cfg["samples_per_task"], **row} for row in saved["baseline"])
    if len(signatures) != 1:
        raise ValueError("A temperature comparison requires the same dataset and model IDs.")
    out = ROOT / "reports/temperature/tables/11_optional_temperature.csv"
    write_csv(out, sorted(rows, key=lambda row: (row["model"], row["temperature_requested"], row["samples_per_task"])))
    return out
