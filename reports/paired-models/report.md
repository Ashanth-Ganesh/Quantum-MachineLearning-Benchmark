# Matched-framework LLM evaluation

Run `paired-models` used `current_corrected` with SHA-256 `2f7e3d7a8232d91bdccedafdc7440e8fb4c8e00e46a3b7d97019c7ce04ef911e`.
Saved 270 evaluation rows. [Manifest](../../runs/paired-models/manifest.json) · [Evaluation JSONL](../../runs/paired-models/evaluations/multiframework.jsonl) · [Summary](summary.json)

## Research questions and methods

The original arm estimates how often code passes the released tests. The state arm asks whether a program prepares its specified output state even when its full unitary differs from the reference. The matched arm tests whether model success transfers across Qiskit, Cirq and PennyLane under shared semantics.

Pass@K is averaged over eligible tasks using the HumanEval estimator. Bars show task-bootstrap 95% percentile intervals from 5,000 draws. The experiment seed was 42. A timeout or crash counts as a failed generation when the reference environment is valid. Tasks with nonpassing canonical tests are excluded from the comparable original scores. The coverage table retains expected, attempted, scored and excluded rows. [Coverage table](tables/12_task_coverage.csv)

| Component | Reproduction fidelity |
|---|---|
| Released code and functional criteria | Pinned upstream evaluator and unmodified selected test bodies |
| Historical dataset and exact LLM snapshots | Exact experimental identities unavailable |
| Runtime | Python 3.10 and Qiskit 0.46, Linux CPU packages listed in the manifest |
| Generation | Released sample strings used verbatim for replay. Fresh requests use the saved prompt and settings. |
| Shot-based tests | Original shot calls with seeded Python, NumPy and otherwise-unseeded Aer draws |
| Process Fidelity | Unitary trace comparison, with terminal measurements removed from copies for ideal-core diagnostics |

## Functional results

| Model | Framework | Pass@1 | Pass@5 | Eligible tasks (1/5) | Planned task set | Scored samples |
|---|---|---:|---:|---:|---:|---:|
| Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m | cirq | 0.0000 | 0.0000 | 9/9 | 9 | 45 |
| Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m | pennylane | 0.0000 | 0.0000 | 9/9 | 9 | 45 |
| Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m | qiskit | 0.0000 | 0.0000 | 9/9 | 9 | 45 |
| Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m | cirq | 0.0667 | 0.1111 | 9/9 | 9 | 45 |
| Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m | pennylane | 0.0000 | 0.0000 | 9/9 | 9 | 45 |
| Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m | qiskit | 0.0667 | 0.2222 | 9/9 | 9 | 45 |

[Original results](tables/01_baseline_passk.csv) · [Category results](tables/02_category_performance.csv) · [Matched results](tables/06_framework_comparison.csv)

## Process Fidelity and failure analysis

- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m / cirq (all) averaged 0.0938 across 4/45 eligible unitary comparisons.
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m / cirq (fail) averaged 0.0938 across 4/45 eligible unitary comparisons.
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m / qiskit (all) averaged 0.0937 across 2/45 eligible unitary comparisons.
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m / qiskit (fail) averaged 0.0937 across 2/45 eligible unitary comparisons.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m / cirq (all) averaged 0.1375 across 5/45 eligible unitary comparisons.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m / cirq (fail) averaged 0.1375 across 5/42 eligible unitary comparisons.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m / qiskit (all) averaged 0.2489 across 4/45 eligible unitary comparisons.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m / qiskit (fail) averaged 0.2489 across 4/42 eligible unitary comparisons.

Process scores use registered representative inputs for parameterized circuits. The exact operator limit was 8 qubits. Dynamic circuits, channels and invalid outputs have distinct exclusion reasons. Trace-based error labels are heuristic. For manual confirmation, review each saved traceback against its task, identify all supported causes, and retain unclassified when evidence is insufficient. [Process statistics and exclusion reasons](tables/03_process_fidelity.csv) · [Error counts](tables/04_error_breakdown.csv)

## Task-aware State Fidelity

- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m / cirq measured mean State Fidelity 0.1771 (6/30 valid), with 0 valid paired scores. 0 passing rows had State Fidelity ≥ 0.99 and Process Fidelity < 0.5. 0 passing rows fell below the state threshold.
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m / pennylane measured mean State Fidelity Unavailable (0/30 valid), with 0 valid paired scores. 0 passing rows had State Fidelity ≥ 0.99 and Process Fidelity < 0.5. 0 passing rows fell below the state threshold.
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m / qiskit measured mean State Fidelity 0.0625 (2/30 valid), with 0 valid paired scores. 0 passing rows had State Fidelity ≥ 0.99 and Process Fidelity < 0.5. 0 passing rows fell below the state threshold.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m / cirq measured mean State Fidelity 0.3693 (11/30 valid), with 0 valid paired scores. 0 passing rows had State Fidelity ≥ 0.99 and Process Fidelity < 0.5. 0 passing rows fell below the state threshold.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m / pennylane measured mean State Fidelity 0.1562 (2/30 valid), with 0 valid paired scores. 0 passing rows had State Fidelity ≥ 0.99 and Process Fidelity < 0.5. 0 passing rows fell below the state threshold.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m / qiskit measured mean State Fidelity 0.3958 (9/30 valid), with 0 valid paired scores. 0 passing rows had State Fidelity ≥ 0.99 and Process Fidelity < 0.5. 0 passing rows fell below the state threshold.

[Per-task statistics](tables/05_state_fidelity.csv) · [Per-sample scores](tables/13_state_fidelity_samples.csv)

## Matched framework semantics

Logical arrays use q0 first as the most significant bit. Qiskit arrays reverse tensor axes, Cirq uses explicit LineQubit order, and PennyLane uses explicit wire order. Every matched canonical program is checked against independent statevectors or matrices. Matched states use the requested terminal measurement contract. Unitary tasks enforce the same gate set across libraries. The subset has limited statistical power. [Paired task results](tables/14_framework_task_pairs.csv)

- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m solved 0/9 paired tasks in all three frameworks and 0/9 in at least one.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m solved 0/9 paired tasks in all three frameworks and 2/9 in at least one.

QuanBench+ already benchmarked 42 aligned tasks in these libraries. This experiment studies a small independently checked subset alongside the original replay and state diagnostics. [QuanBench+](https://arxiv.org/abs/2604.08570v2)

## Runtime, threats and reproducibility

Each completion ran in a disposable unprivileged Docker container with a read-only filesystem, no network, bounded memory, CPU, PIDs and wall time, and no credential or host bind mounts. Tests and generated code share the upstream evaluator's Python namespace, which can affect score integrity for adversarial submissions. The replay evaluates only one released model. [Runtime and estimated API costs](tables/09_cost_runtime.csv)

- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m cirq · Pass@1 0.0000 (9 tasks), Pass@5 0.0000 (9 tasks).
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m pennylane · Pass@1 0.0000 (9 tasks), Pass@5 0.0000 (9 tasks).
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m qiskit · Pass@1 0.0000 (9 tasks), Pass@5 0.0000 (9 tasks).
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m cirq · Pass@1 0.0667 (9 tasks), Pass@5 0.1111 (9 tasks).
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m pennylane · Pass@1 0.0000 (9 tasks), Pass@5 0.0000 (9 tasks).
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m qiskit · Pass@1 0.0667 (9 tasks), Pass@5 0.2222 (9 tasks).
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m cirq · state mean 0.1771 (6/30 valid), process mean Unavailable.
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m pennylane · state mean Unavailable (0/30 valid), process mean Unavailable.
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m qiskit · state mean 0.0625 (2/30 valid), process mean Unavailable.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m cirq · state mean 0.3693 (11/30 valid), process mean Unavailable.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m pennylane · state mean 0.1562 (2/30 valid), process mean Unavailable.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m qiskit · state mean 0.3958 (9/30 valid), process mean Unavailable.
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m cirq · 28 invalid, 0 timeouts, 0 noncomparable, 0 unattempted. Evaluation 144.77s total worker time. New API USD 0.00.
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m pennylane · 34 invalid, 0 timeouts, 0 noncomparable, 0 unattempted. Evaluation 212.13s total worker time. New API USD 0.00.
- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m qiskit · 28 invalid, 0 timeouts, 0 noncomparable, 0 unattempted. Evaluation 64.00s total worker time. New API USD 0.00.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m cirq · 20 invalid, 0 timeouts, 0 noncomparable, 0 unattempted. Evaluation 134.38s total worker time. New API USD 0.00.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m pennylane · 40 invalid, 0 timeouts, 0 noncomparable, 0 unattempted. Evaluation 158.08s total worker time. New API USD 0.00.
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m qiskit · 25 invalid, 0 timeouts, 0 noncomparable, 0 unattempted. Evaluation 48.67s total worker time. New API USD 0.00.

`python -m qbext.cli report --run-id paired-models` rebuilds the tables and figures without simulation or model calls.
Use the repository [README](../../README.md) for setup and run commands. [Canonical audit](../audit.md) · [Artifact hashes](../../runs/paired-models/manifest.json) · [Author code](https://github.com/GuoXiaoYu1125/Quanbench)
