"""Matplotlib figures generated solely from saved evaluation data."""

from collections import Counter
from pathlib import Path
from textwrap import fill

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
from matplotlib.ticker import PercentFormatter

from .io import Row

PALETTE = ["#2c5e98", "#27a084", "#f3a448", "#b96981", "#7c6caf", "#787e86"]
FRAMEWORK = {"qiskit": "Qiskit", "cirq": "Cirq", "pennylane": "PennyLane"}
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "svg.fonttype": "none"})


def model_label(model: str) -> str:
    short = model.rsplit("/", 1)[-1].replace("-Instruct-GGUF:q4_k_m", "")
    return fill(short, width=19)


def write_figures(path: Path, tables: dict[str, list[Row]], rows: list[Row], ghz: Row | None) -> dict[str, str]:
    path.mkdir(parents=True, exist_ok=True)
    missing = {}

    def save(stem: str, figure) -> None:
        for fmt in ("png", "svg"):
            name = path / f"{stem}.{fmt}"
            if figure is None:
                name.unlink(missing_ok=True)
            else:
                metadata = {"Date": None} if fmt == "svg" else {}
                with matplotlib.rc_context({"svg.hashsalt": stem}):
                    figure.savefig(name, dpi=250, bbox_inches="tight", metadata=metadata)
        if figure is not None:
            plt.close(figure)

    def add(stem: str, figure, reason: str) -> None:
        save(stem, figure)
        if figure is None:
            missing[stem] = reason

    baseline = tables.get("baseline", [])
    coverage = tables.get("coverage", [])
    frameworks = tables.get("framework", [])
    consistency = tables.get("consistency", [])
    add("01_pass_at_k", pass_bars(baseline, False), "No original-arm pass estimates in this run.")
    add("02_task_coverage_heatmap", heatmap(coverage, False) if baseline else None,
        "No original-arm task coverage in this run.")
    add("03_error_types_stacked", error_bars(tables.get("errors", [])), "No error labels in this run.")
    add("04_process_fidelity_by_model", processes(rows), "No valid process comparisons in this run.")
    add("05_state_vs_process_fidelity", state_scatter(rows), "No paired State and Process Fidelity in this run.")
    add("06_ghz_demo", ghz_bars(ghz), "Controlled GHZ experiment belongs to state-extension runs.")
    add("07_framework_pass_at_k", pass_bars(frameworks, True), "No matched-framework pass estimates in this run.")
    add("08_framework_task_heatmap", heatmap(coverage, True) if frameworks else None,
        "No matched-framework coverage in this run.")
    add("09_framework_consistency", consistency_bars(consistency), "Five scored samples per paired task are required.")
    add("10_reproduction_deviation", deviations(tables.get("paper", [])),
        "No same-model original Pass@K comparison with 44 scorable tasks in this run.")
    add("11_state_fidelity_by_task", states(rows), "No State Fidelity values in this run.")
    return missing


def pass_bars(rows: list[Row], frameworks: bool):
    if not any(r.get("pass_at_1") is not None for r in rows):
        return None
    fig, ax = plt.subplots(figsize=(max(5, len(rows) * 1.85), 3.75))
    for k, shift, color in [(1, -0.18, PALETTE[0]), (5, 0.18, PALETTE[1])]:
        field = f"pass_at_{k}"
        for idx, row in enumerate(rows):
            value = row[field]
            if value is None:
                ax.text(idx + shift, 0.04, "n/a", ha="center", fontsize=8)
                continue
            ax.bar(idx + shift, value, 0.32, color=color)
            if value == 0:
                ax.text(idx + shift, 0.025, "0%", ha="center", fontsize=8, color=color)
            if row[f"{field}_ci_low"] is not None:
                err = [[max(0, value - row[f"{field}_ci_low"])],
                       [max(0, row[f"{field}_ci_high"] - value)]]
                ax.errorbar(idx + shift, value, yerr=err, color="#252c35", capsize=3, linewidth=0.9)
    labels = [model_label(r["model"]) + (f"\n{FRAMEWORK[r['framework']]}" if frameworks else "")
              + (f"\n{r['n_tasks_at_1']} tasks" if r["n_tasks_at_1"] == r["n_tasks_at_5"]
                 else f"\n{r['n_tasks_at_1']}/{r['n_tasks_at_5']} tasks at k=1/5") for r in rows]
    ax.set(xticks=range(len(rows)), xticklabels=labels, ylim=(0, 1.08),
           ylabel="Task-mean probability")
    ax.set_title("Matched framework Pass@K" if frameworks else "Original-test Pass@K", loc="left")
    ax.tick_params(axis="x", labelsize=9)
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.legend(handles=[Patch(color=PALETTE[0], label="Pass@1"), Patch(color=PALETTE[1], label="Pass@5")],
              frameon=False, ncol=2)
    return fig


def heatmap(rows: list[Row], frameworks: bool):
    if not rows:
        return None
    tasks = sorted({r["task_id"] for r in rows})
    keys = sorted({(r["model"], r["framework"]) for r in rows})
    values = {(r["model"], r["framework"], r["task_id"]): r["solved_within_five"] for r in rows}
    matrix = [[-1 if (flag := values.get((*key, task))) is None else int(flag) for task in tasks] for key in keys]
    fig, ax = plt.subplots(figsize=(max(5, len(tasks) * 0.31 + 1.8), max(2.55, len(keys) * 0.43 + 1.7)))
    colors = ["#dadde0", "#f0f5fa", PALETTE[0]]
    ax.imshow(matrix, cmap=ListedColormap(colors), norm=BoundaryNorm([-1.5, -0.5, 0.5, 1.5], 3),
              aspect="auto", interpolation="nearest")
    ax.set(xticks=range(len(tasks)), xticklabels=tasks, yticks=range(len(keys)),
           yticklabels=[f"{model_label(model)} · {FRAMEWORK[fw]}" if frameworks else model_label(model) for model, fw in keys],
           xlabel=f"Task ID · {len(tasks)} tasks")
    ax.tick_params(axis="both", length=0, labelsize=8)
    ax.set_title("Solved in the first five scored samples", loc="left")
    ax.legend(handles=[Patch(color=c, label=l) for c, l in zip(colors, ["Insufficient scores", "Unsolved", "Solved"])],
              loc="upper center", bbox_to_anchor=(0.5, -0.3), ncol=3, frameon=False)
    return fig


def error_bars(rows: list[Row]):
    if not rows:
        return None
    groups = sorted({(r["model"], r["framework"]) for r in rows})
    errors = sorted({r["error_category"] for r in rows})
    counts: Counter = Counter()
    for r in rows:
        counts[(r["model"], r["framework"], r["error_category"])] += r["count"]
    fig, ax = plt.subplots(figsize=(8, max(3, 0.55 * len(groups) + 1.6)))
    left = np.zeros(len(groups))
    for j, error in enumerate(errors):
        widths = np.asarray([counts[(*key, error)] for key in groups])
        ax.barh(range(len(groups)), widths, left=left, color=PALETTE[j % len(PALETTE)],
                label=error.replace("_", " "))
        left += widths
    ax.set(yticks=range(len(groups)),
           yticklabels=[f"{model_label(m)} · {FRAMEWORK[f]} (n={int(n)})" for (m, f), n in zip(groups, left)],
           xlabel="Labeled failures")
    ax.set_title("Failure classifications · trace-based", loc="left")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.23), ncol=3, fontsize=8)
    return fig


def processes(rows: list[Row]):
    groups = {}
    for row in rows:
        score = row["process_fidelity"]
        if score is not None:
            flag = row["matched_semantic_pass"] if row["matched_semantic_pass"] is not None else row["original_functional_pass"]
            status = "pass" if flag is True else "fail" if flag is False else "unscored"
            groups.setdefault((row["model"], row["framework"], status), []).append(score)
    if not groups:
        return None
    order = sorted(groups)
    fig, ax = plt.subplots(figsize=(max(6, len(order) * 1.6), 4))
    ax.boxplot([groups[key] for key in order], tick_labels=[
        f"{model_label(m)}\n{FRAMEWORK[f]} · {s}\nn={len(groups[(m, f, s)])}" for m, f, s in order],
        patch_artist=True, boxprops={"facecolor": "#c6ddee"}, medianprops={"color": PALETTE[0]})
    ax.set(ylabel="Process Fidelity", ylim=(-0.03, 1.035))
    ax.set_title("Process Fidelity by model and test outcome", loc="left")
    return fig


def state_scatter(rows: list[Row]):
    both = [r for r in rows if r["process_fidelity"] is not None and r["state_fidelity"] is not None]
    if not both:
        return None
    fig, ax = plt.subplots(figsize=(5.7, 4.5))
    for status, label, color in ((True, "Original pass", PALETTE[1]), (False, "Original fail", PALETTE[3])):
        selected = [r for r in both if r["original_functional_pass"] is status]
        if selected:
            counts = Counter((round(r["process_fidelity"], 10), round(r["state_fidelity"], 10)) for r in selected)
            ax.scatter([point[0] for point in counts], [point[1] for point in counts],
                       s=[30 + 7 * count for count in counts.values()],
                       alpha=0.62, color=color, label=f"{label} (n={len(selected)})")
    excluded = sum(r["state_status"] != "not_evaluated" for r in rows) - len(both)
    ax.set(xlabel="Process Fidelity", ylabel="Task-aware State Fidelity", xlim=(-0.04, 1.04), ylim=(-0.04, 1.04))
    ax.set_title(f"Paired fidelity scores · {len(both)} pairs, {excluded} excluded", loc="left")
    ax.legend(frameon=False)
    return fig


def states(rows: list[Row]):
    task_ids = sorted({r["task_id"] for r in rows if r["state_status"] != "not_evaluated"})
    values = [[r["state_fidelity"] for r in rows if r["task_id"] == task and r["state_fidelity"] is not None]
              for task in task_ids]
    if not any(values):
        return None
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    rng = np.random.default_rng(42)
    for i, points in enumerate(values):
        ax.scatter(i + rng.uniform(-0.13, 0.13, len(points)), points, color=PALETTE[0], s=16, alpha=0.6)
    ax.set(xticks=range(len(task_ids)), xticklabels=[f"{task}\n(n={len(v)})" for task, v in zip(task_ids, values)],
           xlabel="Task ID · pooled valid samples", ylabel="State Fidelity", ylim=(-0.04, 1.05))
    ax.set_title("State Fidelity by preparation task", loc="left")
    return fig


def ghz_bars(ghz: Row | None):
    if ghz is None:
        return None
    fig, ax = plt.subplots(figsize=(5.3, 3.45))
    bars = ax.bar(["State Fidelity", "Process Fidelity"], [ghz["state_fidelity"], ghz["process_fidelity"]],
                  color=PALETTE[:2], width=0.52)
    ax.bar_label(bars, fmt="%.4f", padding=4)
    ax.set(ylim=(0, 1.13), ylabel="Fidelity")
    ax.set_title("Four-qubit GHZ chain and star · one controlled pair", loc="left")
    return fig


def consistency_bars(rows: list[Row]):
    eligible = [r for r in rows if r["n_tasks_paired"]]
    if not eligible:
        return None
    fig, ax = plt.subplots(figsize=(max(5, len(eligible) * 1.5), 3.45))
    index = np.arange(len(eligible))
    for offset, field, color, label in [
        (-0.18, "all_frameworks_rate", PALETTE[0], "All frameworks"),
        (0.18, "any_framework_rate", PALETTE[1], "At least one framework"),
    ]:
        ax.bar(index + offset, [r[field] for r in eligible], 0.32, color=color, label=label)
    ax.set(xticks=index, xticklabels=[f"{model_label(r['model'])}\nn={r['n_tasks_paired']} paired tasks" for r in eligible],
           ylabel="Proportion solved", ylim=(0, 1.08))
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.set_title("Cross-framework consistency · five samples", loc="left")
    ax.legend(frameon=False)
    return fig


def deviations(rows: list[Row]):
    valid = [r for r in rows if r["measured_minus_paper"] is not None]
    if not valid:
        return None
    fig, ax = plt.subplots(figsize=(6, 3.3))
    ticks = np.arange(len(valid))
    ax.barh(ticks, [100 * r["measured_minus_paper"] for r in valid], color=PALETTE[0], height=0.5)
    ax.set(yticks=ticks, yticklabels=[f"{r['model']} · {r['metric'].replace('_at_', '@').title()}" for r in valid],
           xlabel="Measured minus paper-reported value (percentage points)")
    ax.axvline(0, color="#282d34", linewidth=0.8)
    ax.set_title("Original-test deviation · 44 tasks, snapshot unverified", loc="left")
    return fig
