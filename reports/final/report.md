# QuanBench reproduction and semantic evaluation

## Results at a glance

- **Original evaluation.** gpt-4.1 achieved Pass@1 **0.3864** and Pass@5 **0.4773** on 44/44 eligible tasks. It solved 21 tasks within five attempts. [Original run](../upstream-replay/report.md)
- **Task-aware state evaluation.** Mean State Fidelity was **0.5694** on 29/30 valid comparisons across six preparation tasks. The controlled GHZ pair scored **1.0000** for state and **0.0625** for process. [State extension](../state-extension/report.md)
- **Matched frameworks.** Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m, Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m was evaluated on 9 shared tasks in Qiskit, Cirq and PennyLane. The three reference sets agreed with independently specified targets. [Matched run](../paired-models/report.md)
- **Cost.** Estimated new API charges were USD 0.00.

## Research questions and methods

The original arm asks how often the released completions pass the authors' tests. The state arm asks whether a task-specific initial state explains low process overlap among correct preparations. The framework arm asks whether one model solves the same task across three native Python interfaces.

| Component | Method and reproduction status |
|---|---|
| Corpus and prompts | 44 corrected public tasks, 32 algorithms, 6 state-preparation tasks, 5 gate decompositions, 1 machine-learning task. Categories inferred from task source. |
| Released completions | 220 complete GPT-4.1 solution strings, five per task. Filename specifies T=0.8. Exact provider snapshot, chat wrapper and historical generation seeds are unavailable. |
| Functional correctness | Upstream evaluator, unmodified released test bodies and thresholds. Python and NumPy seeded per sample. Aer seed streams supplement tests' explicit seeds. |
| Execution | Linux CPU containers, Python 3.10.22, Qiskit 0.46.0, Aer 0.14.0.1. Quantum ML runs native PennyLane 0.33.1 and checksum-verified offline MNIST. |
| Fidelity | Exact pure-state overlap or normalized unitary trace on registered inputs. Baseline measured circuits may contribute ideal-core Process Fidelity after terminal measurements are removed. |
| Historically exact numeric replication | Unavailable. The current corrected file and September 2025 public snapshot are versioned separately. The dataset used for the paper figures is unconfirmed. |

Pass@K uses the unbiased HumanEval estimator with equal weighting per eligible task. Bootstrap intervals resample tasks 5,000 times and do not estimate variation from rerunning model inference. Candidate failure includes exceptions, parse errors and timeouts. A failing canonical reference marks the task noncomparable for original-test aggregates. [Audit and provenance](../audit.md)

## Original experiment replay

The corrected canonical audit passed 44/44 tests. The replay scored 220/220 candidate rows. Task-bootstrap 95% intervals were [0.2591, 0.5227] for Pass@1 and [0.3403, 0.6364] for Pass@5.

The two seeded replay executions agreed on 220/220 original outcomes. [Repeat check](../../runs/upstream-replay/evaluations/repeat-verification.json)

![Pass@K with task bootstrap intervals](figures/01_pass_at_k.png)

![Task coverage for five attempts on each original task](figures/02_task_coverage_heatmap.png)

Mean Process Fidelity was **0.4210** over 144/220 rows. There were 76 exclusions covering unavailable operators, dynamic behavior, the exact simulation limit, the different return signature of task 38 and extraction errors. Terminal-measurement removal and fixed diagnostic parameter inputs make the fidelity estimate an approximation to the paper's eligibility protocol. [Process distributions and exclusion counts](tables/03_process_fidelity.csv) · [Trace-based errors](tables/04_error_breakdown.csv)

The most frequent trace labels were unclassified (125), structural circuit (6), deprecated api (4). A failure can have multiple plausible causes. The label counts measure this replay's traces under the supplied rules.

The paper reports GPT-4.1 Pass@1 0.35, Pass@5 0.38 and mean Process Fidelity 0.47 at T=0.8. DeepSeek R1 and Gemini 2.5 Flash each solved 22/44 in the paper. Only GPT-4.1 was released for the 44-task replay. Observed Pass@1 differed by +3.64 percentage points. Observed Pass@5 differed by +9.73 percentage points. Corrections, unknown sampling conditions and differences in fidelity eligibility limit direct attribution of the deviations. [Paper tables III–V](https://arxiv.org/abs/2510.16779v1) · [Paper vs. replay](tables/08_paper_vs_replication.csv)

The corrected and packaged datasets are byte-identical at the pinned commit. Fields for tasks 03, 05, 09, 18, 35, 38, 43, 44 differ from the September 2025 public dataset.

The separate historical replay yielded Pass@1 **0.4222** and Pass@5 **0.5278** on 36/44 comparable tasks. Canonical checks failed for 03, 05, 09, 18, 35, 38, 43, 44. The smaller denominator limits comparisons with the 44-task paper and corrected replay. [Historical replay](../historical-replay/report.md) · [Historical audit](../audit-historical.md)

On tasks eligible in both replays, 36/36 shared tasks had the same task-level Pass@1 and Pass@5. [Common-task comparison](tables/historical_common_tasks.csv)

## State Fidelity extension

The same saved gpt-4.1 completions retained their original pass/fail status. The mean over 29 valid Process scores was 0.5241. Among original-test passes, 1 reached State Fidelity at least 0.99 and Process Fidelity below 0.5. Task 02, sample index 4 (zero-based), scored 1.0000 for state and 0.0156 for process. State Fidelity tests the specified output for one input. Process Fidelity compares the operation across its whole input space.

Task 36 starts in the positive Bell state, which the original tests prepend. Task 19 uses the canonical physical state in the declared logical order because upstream reverses the classical measurement map. The per-sample output also scores the ket labels interpreted in Qiskit's native order. Dynamic control, intermediate measurements, reset and mismatched dimensions are excluded from the pure-state diagnostic. [State scores](tables/05_state_fidelity.csv) · [Per-sample records](tables/13_state_fidelity_samples.csv)

![State Fidelity versus Process Fidelity](figures/05_state_vs_process_fidelity.png)

The four-qubit GHZ star and chain agree on the all-zero input. The opposite-phase Bell fixture gave State Fidelity 0.0000 despite identical basis measurement probabilities. [Controlled fixture results](../fixture-state/report.md)

![Four-qubit GHZ controlled pair](figures/06_ghz_demo.png)

## Matched-framework extension

The matched tasks are 02, 16, 17, 19, 24, 27, 36, 42, 43. Six tasks use independently specified ideal states and a native terminal measurement contract. Three use mathematical gate matrices with an allowed gate set. Logical bitstrings use q0 first. Qiskit arrays are explicitly reversed into that convention. Cirq and PennyLane receive explicit qubit or wire order. Asymmetric basis tests and controlled-X probes passed in every framework. Task 27 follows the unmeasured prompt in the matched arm. [Reference validation](../framework-validation/report.md)

Model or fixture set **Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m, Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m**. The protocol used 5 candidates per task and framework at temperature 0.8 for generated samples. Configured output limit was 384 tokens. Local inference used llama.cpp b12927 with checksum-pinned Q4_K_M weights. The study covers this task set and the listed models.

| Model | Framework | Pass@1 | Pass@5 | Solved | Compiled | Mean State Fidelity (valid) | Mean Process Fidelity (valid) |
|---|---|---:|---:|---:|---:|---:|---:|
| Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m | Qiskit | 0.0000 | 0.0000 | 0/9 | 41/45 | 0.0625 (2) | 0.0937 (2) |
| Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m | Cirq | 0.0000 | 0.0000 | 0/9 | 38/45 | 0.1771 (6) | 0.0938 (4) |
| Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m | PennyLane | 0.0000 | 0.0000 | 0/9 | 41/45 | Unavailable (0) | Unavailable (0) |
| Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m | Qiskit | 0.0667 | 0.2222 | 2/9 | 37/45 | 0.3958 (9) | 0.2489 (4) |
| Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m | Cirq | 0.0667 | 0.1111 | 1/9 | 42/45 | 0.3693 (11) | 0.1375 (5) |
| Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m | PennyLane | 0.0000 | 0.0000 | 0/9 | 38/45 | 0.1562 (2) | Unavailable (0) |

For Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m, of 9 fully paired tasks, 0 were solved in all three frameworks and 0 in at least one. The table gives within-model paired outcomes and denominators. [Paired tasks](tables/14_framework_task_pairs.csv) · [Consistency and Jaccard](tables/07_cross_framework_consistency.csv)

For Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m, of 9 fully paired tasks, 0 were solved in all three frameworks and 2 in at least one. The table gives within-model paired outcomes and denominators. [Paired tasks](tables/14_framework_task_pairs.csv) · [Consistency and Jaccard](tables/07_cross_framework_consistency.csv)

- Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:q4_k_m hit the output token limit in 35/135 responses. [Generation metadata](tables/15_generation_metadata.csv)
- Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:q4_k_m hit the output token limit in 55/135 responses. [Generation metadata](tables/15_generation_metadata.csv)

![Matched model Pass@K](figures/07_framework_pass_at_k.png)

QuanBench+ previously benchmarked the same three frameworks on 42 aligned tasks. This study's scope is the corrected replay, task-aware state diagnostics and an independently checked matched subset. [Slim et al., QuanBench+](https://arxiv.org/abs/2604.08570v2)

## Limitations and reproducibility

One public model release and the small local checkpoints support narrow conclusions. Upstream tests compare a mixture of probabilistic outputs, static constraints and other behavior. Passing one task's tests can leave alternate inputs and phases untested. The inferred categories and trace-based classifications should be checked manually before using category counts outside this study. The local results have low statistical power and framework return contracts add API-specific requirements.

Workers run unprivileged with no network or host mounts. The upstream evaluator executes tests and candidates in one namespace within the container. A malicious candidate could invalidate its score even though the worker limits filesystem, credential, process and network access. [Cost and runtime](tables/09_cost_runtime.csv) · [Task coverage and provenance](tables/10_task_manifest.csv)

- Original dataset SHA-256 `2f7e3d7a8232d91bdccedafdc7440e8fb4c8e00e46a3b7d97019c7ce04ef911e`.
- Original raw generations SHA-256 `ddb5145db69853bbbd305a19f3ec9cd3b4769ac7743336d8b9a228e7c4447fb8`.
- State parent evaluation SHA-256 `7ff6da95122ee8fe090daac147ea0c52d62574372cdd8dc03f8c1259a8225ba7`.
- Matched raw generations SHA-256 `949a1bb3d6480bafc9f744e211ba7e309663bf3499f598a9c58c52a99ab8c218`.

```powershell
python -m qbext.cli audit
python -m qbext.cli upstream-replay --run-id upstream-replay
python -m qbext.cli evaluate --mode state-extension --input-run upstream-replay --run-id state-extension
python -m qbext.cli validate-frameworks
python -m qbext.cli combine-matched --run-id paired-models local-multiframework local-multiframework-3b
python -m qbext.cli report --run-id paired-models
python -m qbext.cli study --baseline upstream-replay --state state-extension --framework paired-models --historical historical-replay
```

The report and study commands read saved data and regenerate figures without launching simulations or model calls. [Setup and local model commands](../../README.md) · [Machine-readable summary](summary.json) · [QuanBench author code](https://github.com/GuoXiaoYu1125/Quanbench)
