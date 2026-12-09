from collections import Counter

import pytest

from qbext.aggregate import cross_consistency, summarize, task_scores
from qbext.audit import CORRECTED, PACKAGED, SAMPLES, STATE, category, load_tasks
from qbext.config import default_config, load_config
from qbext.experiment import replay_rows
from qbext.io import sha256
from qbext.matched import FRAMEWORKS, specs


def test_original_release_and_registry_are_complete():
    config = load_config(default_config("replay"))
    tasks = load_tasks(config["dataset_variant"])
    assert sha256(CORRECTED) == sha256(PACKAGED)
    assert Counter(category(task) for task in tasks) == {
        "quantum_algorithm": 32, "quantum_state_preparation": 6,
        "gate_decomposition": 5, "quantum_machine_learning": 1,
    }
    rows = replay_rows("test", config, SAMPLES, tasks)
    assert len(rows) == 220
    assert Counter(row["task_id"] for row in rows) == {task: 5 for task in tasks}
    assert {row["model"] for row in rows} == {"gpt-4.1"}
    assert all(row["provider_snapshot"] is None for row in rows)


def test_matched_prompts_have_same_goal_and_no_reference_code():
    config = load_config(default_config("multiframework"))
    suite = specs(config)
    assert {task["task_id"] for task in suite if task["output_kind"] == "state"} == STATE
    assert len(suite) == 9
    for task in suite:
        assert set(task["frameworks"]) == set(FRAMEWORKS)
        for fw in task["frameworks"].values():
            assert task["goal"] in fw["prompt"]
            assert "assert" not in fw["prompt"]


def test_partial_n_and_noncomparable_tasks_use_explicit_denominators():
    rows = [{"task_id": "01", "comparable": True, "passed": i == 0, "sample_index": i} for i in range(5)]
    rows.extend([{"task_id": "02", "comparable": True, "passed": True, "sample_index": 0},
                 {"task_id": "03", "comparable": False, "passed": True, "sample_index": 0}])
    scores = task_scores(rows, {"01", "02", "03", "04"}, "passed", 5)
    summary = summarize(scores, 42)
    assert summary["n_tasks_attempted"] == 3
    assert summary["n_tasks_at_1"] == 2
    assert summary["pass_at_1"] == pytest.approx(0.6)
    assert summary["n_tasks_at_5"] == 1
    assert summary["pass_at_5"] == 1
    assert summary["pass_at_5_expected_denominator_lower_bound"] == 0.25
    assert summary["n_samples_excluded"] == 1


def test_cross_framework_coverage_uses_paired_eligible_tasks():
    rows = [
        {"model": "m", "framework": fw, "task_id": task, "solved_within_five": status}
        for task, outcomes in {"01": (True, True, True), "02": (True, False, True),
                               "03": (None, True, True)}.items()
        for fw, status in zip(FRAMEWORKS, outcomes)
    ]
    result, = cross_consistency(rows, list(FRAMEWORKS), {"01", "02", "03"})
    assert result["n_tasks_paired"] == 2
    assert result["all_frameworks_rate"] == 0.5
    assert result["any_framework_rate"] == 1
    assert result["qiskit_cirq_jaccard"] == 0.5
