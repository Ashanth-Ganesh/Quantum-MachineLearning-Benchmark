# Replay of released GPT-4.1 samples

Run `historical-replay` used `historical_public` with SHA-256 `1feb9d632c8a5cbb0a0f7802f544163a897800cd40af7c1d4ef8fe49ef1fe9cd`.
Saved 220 evaluation rows. [Manifest](../../runs/historical-replay/manifest.json) · [Evaluation JSONL](../../runs/historical-replay/evaluations/original.jsonl) · [Summary](summary.json)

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
| gpt-4.1 | qiskit | 0.4222 | 0.5278 | 36/36 | 44 | 180 |

[Original results](tables/01_baseline_passk.csv) · [Category results](tables/02_category_performance.csv) · [Matched results](tables/06_framework_comparison.csv)

gpt-4.1 has a conservative Pass@5 lower bound of 0.4318 across all 44 expected tasks.

## Paper comparison

The paper reports GPT-4.1 Pass@1 0.35 and Pass@5 0.38 at temperature 0.8, with mean Process Fidelity 0.47. Its strongest models, DeepSeek R1 and Gemini 2.5 Flash, each solved 22/44. The replay uses the public example generations. Exact original generations and simulator draws are unavailable. Data corrections, test eligibility and unknown model snapshot can affect the difference. [Paper, Sections IV–V](https://arxiv.org/abs/2510.16779v1) · [Paper vs. measured table](tables/08_paper_vs_replication.csv)

## Process Fidelity and failure analysis

- gpt-4.1 / qiskit (all) averaged 0.4214 across 144/220 eligible unitary comparisons.
- gpt-4.1 / qiskit (pass) averaged 0.6834 across 62/76 eligible unitary comparisons.
- gpt-4.1 / qiskit (fail) averaged 0.2234 across 82/144 eligible unitary comparisons.

Process scores use registered representative inputs for parameterized circuits. The exact operator limit was 8 qubits. Dynamic circuits, channels and invalid outputs have distinct exclusion reasons. Trace-based error labels are heuristic. For manual confirmation, review each saved traceback against its task, identify all supported causes, and retain unclassified when evidence is insufficient. [Process statistics and exclusion reasons](tables/03_process_fidelity.csv) · [Error counts](tables/04_error_breakdown.csv)

## Runtime, threats and reproducibility

Each completion ran in a disposable unprivileged Docker container with a read-only filesystem, no network, bounded memory, CPU, PIDs and wall time, and no credential or host bind mounts. Tests and generated code share the upstream evaluator's Python namespace, which can affect score integrity for adversarial submissions. The replay evaluates only one released model. [Runtime and estimated API costs](tables/09_cost_runtime.csv)

- gpt-4.1 qiskit · Pass@1 0.4222 (36 tasks), Pass@5 0.5278 (36 tasks).
- gpt-4.1 qiskit · 47 invalid, 0 timeouts, 40 noncomparable, 0 unattempted. Evaluation 1296.68s total worker time. New API USD 0.00.

`python -m qbext.cli report --run-id historical-replay` rebuilds the tables and figures without simulation or model calls.
Use the repository [README](../../README.md) for setup and run commands. [Canonical audit](../audit.md) · [Artifact hashes](../../runs/historical-replay/manifest.json) · [Author code](https://github.com/GuoXiaoYu1125/Quanbench)
