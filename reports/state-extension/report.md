# State Fidelity evaluation of saved completions

Run `state-extension` used `current_corrected` with SHA-256 `2f7e3d7a8232d91bdccedafdc7440e8fb4c8e00e46a3b7d97019c7ce04ef911e`.
Saved 30 evaluation rows. [Manifest](../../runs/state-extension/manifest.json) · [Evaluation JSONL](../../runs/state-extension/evaluations/state-extension.jsonl) · [Summary](summary.json)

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

## Process Fidelity and failure analysis

- gpt-4.1 / qiskit (all) averaged 0.5241 across 29/30 eligible unitary comparisons.
- gpt-4.1 / qiskit (pass) averaged 0.9385 across 16/16 eligible unitary comparisons.
- gpt-4.1 / qiskit (fail) averaged 0.0140 across 13/14 eligible unitary comparisons.

Process scores use registered representative inputs for parameterized circuits. The exact operator limit was 8 qubits. Dynamic circuits, channels and invalid outputs have distinct exclusion reasons. Trace-based error labels are heuristic. For manual confirmation, review each saved traceback against its task, identify all supported causes, and retain unclassified when evidence is insufficient. [Process statistics and exclusion reasons](tables/03_process_fidelity.csv) · [Error counts](tables/04_error_breakdown.csv)

## Task-aware State Fidelity

The state arm reused the six preparation tasks from [upstream-replay](../upstream-replay/report.md). Original functional outcomes are carried forward unchanged.
- gpt-4.1 / qiskit measured mean State Fidelity 0.5694 (29/30 valid), with 29 valid paired scores. 1 passing rows had State Fidelity ≥ 0.99 and Process Fidelity < 0.5. 0 passing rows fell below the state threshold.

The four-qubit chain and star produced State Fidelity 1.0000 and Process Fidelity 0.0625. Opposite-phase Bell states gave State Fidelity 0.0000 and basis-distribution similarity 1.0000. [Controlled GHZ figure](figures/06_ghz_demo.png)

[Per-task statistics](tables/05_state_fidelity.csv) · [Per-sample scores](tables/13_state_fidelity_samples.csv)

## Runtime, threats and reproducibility

Each completion ran in a disposable unprivileged Docker container with a read-only filesystem, no network, bounded memory, CPU, PIDs and wall time, and no credential or host bind mounts. Tests and generated code share the upstream evaluator's Python namespace, which can affect score integrity for adversarial submissions. The replay evaluates only one released model. [Runtime and estimated API costs](tables/09_cost_runtime.csv)

- gpt-4.1 qiskit · state mean 0.5694 (29/30 valid), process mean 0.5241.
- gpt-4.1 qiskit · 0 invalid, 0 timeouts, 0 noncomparable, 0 unattempted. Evaluation 37.16s total worker time. New API USD 0.00.

`python -m qbext.cli report --run-id state-extension` rebuilds the tables and figures without simulation or model calls.
Use the repository [README](../../README.md) for setup and run commands. [Canonical audit](../audit.md) · [Artifact hashes](../../runs/state-extension/manifest.json) · [Author code](https://github.com/GuoXiaoYu1125/Quanbench)
