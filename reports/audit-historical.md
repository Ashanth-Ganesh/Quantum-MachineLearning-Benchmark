# QuanBench provenance and canonical audit

Guo, Wang, and Zhao, ASE 2025. The supplied manuscript is arXiv:2510.16779v1. [Paper](https://arxiv.org/abs/2510.16779v1) · [Proceedings](https://doi.org/10.1109/ASE63991.2025.00218)

- QuanBench commit `562b6ee545dd32823c84cb173bd88e710533f2dc` and historical commit `e21b192dba2fab5c14f7d830249bee235cf42373`, retrieved 2026-12-02. [Author repository](https://github.com/GuoXiaoYu1125/Quanbench)
- QuanBench+ commit `2dfd1a863b13d3762a734ed96742adb39e65e34b`, inspected as related work on 2026-12-02. [Paper](https://arxiv.org/abs/2604.08570v2) · [Repository](https://github.com/JawadKotaichh/quanbench-plus)
- Audited dataset variant `historical_public`. Paper snapshot identity is unverified. The historical public root was committed September 2025, before the preprint release.
- The README names the packaged file Quanbench.jsonl. At the pinned commit it is QuanBench44.jsonl. The parsed root and packaged datasets agree at this commit when the field diff below is empty.
- Categories are a prompt/reference reconstruction. Task 36 is Bell-state uncomputation. Task 39 is a variational eigensolver ansatz. The five gate decomposition assignments agree with QuanBench+, which groups the ancilla-based controlled operation in task 28 with algorithms. Upstream supplies no per-task category field.
- Category counts {'quantum_algorithm': 32, 'quantum_state_preparation': 6, 'gate_decomposition': 5, 'quantum_machine_learning': 1}.
- Original test bodies, thresholds and upstream functional evaluator are reused. Python/NumPy and otherwise-unseeded Aer simulations use a per-sample seed derived from 42. Explicit test seeds are preserved. The upstream helper uses 10,000 shots. Direct calls retain their supplied or backend-default shots and original transpiler settings.
- The published artifact's chat wrapper, RNG draws, response metadata and exact model snapshot are unavailable. Released solution strings are executed verbatim.
- Upstream reports 44/44 canonical passes on its corrected macOS run. [Released canonical audit](https://github.com/GuoXiaoYu1125/Quanbench/tree/562b6ee545dd32823c84cb173bd88e710533f2dc/eval_reports/canonical44_final_20261020_160156)

## File hashes

- Supplied PDF · `4699efa972ccc0aedec83b7970604be965cea5dd243060e229f7f5536d64c2c9`
- corrected · `upstream/Quanbench/QuanBench44.jsonl` · `2f7e3d7a8232d91bdccedafdc7440e8fb4c8e00e46a3b7d97019c7ce04ef911e`
- packaged · `upstream/Quanbench/Quanbench_eval/problem_sets/quanbench44/QuanBench44.jsonl` · `2f7e3d7a8232d91bdccedafdc7440e8fb4c8e00e46a3b7d97019c7ce04ef911e`
- historical_public · `datasets/QuanBench44-historical-public.jsonl` · `1feb9d632c8a5cbb0a0f7802f544163a897800cd40af7c1d4ef8fe49ef1fe9cd`
- upstream/Quanbench/Quanbench_eval/generated/quanbench44/results_gpt-4.1_T0.8.jsonl · `e026130021dadcb51482fbe732729df3d8e5f62249113fcfa13c20d58234e854` · 220 solutions, five per task = True · exact snapshot unreported
- upstream/Quanbench/Quanbench_eval/generated/quanbench117/results_gpt-4o.jsonl · `5d7b17989c76f56935140f7fe3257f16e2663fb026e5508babf8b933c9689e3b` · 585 solutions. Released for the expanded 117-task benchmark.

## Field differences

- Corrected vs packaged · None.
- Corrected vs historical · {'03': ['canonical_solution', 'test'], '05': ['canonical_solution', 'test'], '09': ['test'], '18': ['test'], '35': ['test'], '38': ['test'], '43': ['canonical_solution', 'test'], '44': ['test']}.

## Canonical execution

36/44 observed canonical passes. See the run manifest and evaluation rows for detailed status and trace.
Full prompts, source hashes, test names and runtime notes are in [the task registry](../datasets/task_registry.json).

| ID | Category | Entry point | Compile | Canonical test | Seconds | Runtime details |
|---|---|---|---|---|---:|---|
| 01 | quantum_algorithm | `grover_search_oracle_00` | ok | passed | 1.9689 | Qiskit 0.46 / Aer on CPU. |
| 02 | quantum_state_preparation | `generate_quantum_state_qubit3` | ok | passed | 1.9773 | Qiskit 0.46 / Aer on CPU. |
| 03 | quantum_algorithm | `grover_3SAT` | ok | runtime_error (AttributeError) | 3.3976 | Tweedledum-backed Qiskit Boolean oracle. |
| 04 | quantum_algorithm | `qaoa_maxcut_ansatz` | ok | passed | 90.2997 | COBYLA optimization. Explicit simulator seed 10 in objective, 10,000 shots. |
| 05 | quantum_algorithm | `qaoa_knapsack` | ok | runtime_error (AttributeError) | 10.6231 | Corrected acceptance checks the best feasible measured bitstring. |
| 06 | quantum_algorithm | `swaptest_zaxis` | ok | passed | 2.1416 | Takes a one-qubit |+> circuit. |
| 07 | quantum_algorithm | `swaptest_individual` | ok | passed | 2.3696 | Qiskit 0.46 / Aer on CPU. |
| 08 | quantum_algorithm | `qft_6` | ok | passed | 2.36 | Qiskit 0.46 / Aer on CPU. |
| 09 | quantum_algorithm | `qpe_x_gate` | ok | runtime_error (AttributeError) | 2.2507 | Qiskit 0.46 / Aer on CPU. |
| 10 | quantum_algorithm | `HHL_4x4` | ok | passed | 10.9679 | Linear-system task uses SciPy matrix exponentials. |
| 11 | quantum_algorithm | `Deutsch_Jozsa_Balance_4` | ok | passed | 2.2385 | Qiskit 0.46 / Aer on CPU. |
| 12 | quantum_algorithm | `Deutsch_Jozsa_Constant_4` | ok | passed | 2.4159 | Qiskit 0.46 / Aer on CPU. |
| 13 | quantum_algorithm | `Simon_11` | ok | passed | 2.3461 | Qiskit 0.46 / Aer on CPU. |
| 14 | quantum_algorithm | `Simon_110` | ok | passed | 2.121 | Qiskit 0.46 / Aer on CPU. |
| 15 | quantum_algorithm | `Hadmard_Test_h` | ok | passed | 2.0682 | Qiskit 0.46 / Aer on CPU. |
| 16 | quantum_state_preparation | `Bell_State` | ok | passed | 2.4693 | Qiskit 0.46 / Aer on CPU. |
| 17 | quantum_state_preparation | `GHZ` | ok | passed | 2.5285 | Qiskit 0.46 / Aer on CPU. |
| 18 | quantum_algorithm | `Quantum_Teleportation` | ok | runtime_error (AttributeError) | 2.4336 | Canonical uses deferred measurement. Submitted circuits may use classical control. |
| 19 | quantum_state_preparation | `generate_quantum_state_qubit5` | ok | passed | 2.8191 | Canonical reverses measurement mapping. See State Fidelity audit. |
| 20 | quantum_algorithm | `Bernstein_Vazirani_011` | ok | passed | 2.7787 | Qiskit 0.46 / Aer on CPU. |
| 21 | quantum_algorithm | `MAJ_3` | ok | passed | 2.6458 | Qiskit 0.46 / Aer on CPU. |
| 22 | quantum_algorithm | `Qadd` | ok | passed | 1.8884 | Qiskit 0.46 / Aer on CPU. |
| 23 | quantum_algorithm | `QSub` | ok | passed | 5.5868 | Qiskit 0.46 / Aer on CPU. |
| 24 | quantum_state_preparation | `W_State_4` | ok | passed | 1.8792 | Qiskit 0.46 / Aer on CPU. |
| 25 | quantum_algorithm | `qpe_grover00_gate` | ok | passed | 2.5639 | Qiskit 0.46 / Aer on CPU. |
| 26 | quantum_algorithm | `GHZ3_SWAPTEST` | ok | passed | 1.868 | Qiskit 0.46 / Aer on CPU. |
| 27 | gate_decomposition | `decompose_CNOT` | ok | passed | 1.193 | Prompt asks for no measurements. Canonical and original test use measurements. |
| 28 | quantum_algorithm | `decompose_CCCNOT` | ok | passed | 1.4884 | Ancilla-based controlled operation grouped with algorithms as in QuanBench+. Prompt requests target measurement but canonical measures the ancilla. |
| 29 | quantum_algorithm | `chsh_circuit` | ok | passed | 1.5677 | Original test uses inputs (1,1) and (1,0). |
| 30 | quantum_algorithm | `or_circuit` | ok | passed | 2.0882 | Qiskit 0.46 / Aer on CPU. |
| 31 | quantum_algorithm | `period_finding_7_15` | ok | passed | 1.7059 | Qiskit 0.46 / Aer on CPU. |
| 32 | quantum_algorithm | `shor_7mod15` | ok | passed | 12.6721 | Qiskit 0.46 / Aer on CPU. |
| 33 | quantum_algorithm | `ipe_s_gate` | ok | passed | 2.7093 | Iterative phase estimation includes intermediate measurement and classical control. |
| 34 | quantum_algorithm | `ipe_t_gate` | ok | passed | 3.0431 | Iterative phase estimation includes intermediate measurement and classical control. |
| 35 | quantum_algorithm | `parity_check_3bit` | ok | test_failure (AssertionError) | 1.4363 | Qiskit 0.46 / Aer on CPU. |
| 36 | quantum_state_preparation | `reverse_state_preparation_bell` | ok | passed | 1.4623 | Uncomputes a supplied Bell input. Test prepends Bell preparation. |
| 37 | gate_decomposition | `controlled_hadamard` | ok | passed | 1.4982 | Controlled-Hadamard decomposition. Task category is inferred. |
| 38 | quantum_machine_learning | `QCL_circuit` | ok | runtime_error (QuantumFunctionError) | 6.6739 | PennyLane QCL, CPU PyTorch and checksum-verified MNIST. Fixed training RNG 42. |
| 39 | quantum_algorithm | `quantum_state_preparation` | ok | passed | 1.6075 | Grouped with algorithms as a variational eigensolver ansatz used in an energy test. |
| 40 | quantum_algorithm | `VQE_2` | ok | passed | 2.5134 | Parameterized VQE ansatz tested via SciPy COBYLA. |
| 41 | quantum_algorithm | `VQE_Z2` | ok | passed | 1.8604 | Parameterized VQE ansatz tested via SciPy COBYLA. |
| 42 | gate_decomposition | `U_gate_decompose` | ok | passed | 1.7138 | Three randomized angle tuples in original test. |
| 43 | gate_decomposition | `Toffoli_gate_decompose` | ok | test_failure (AssertionError) | 1.1575 | Qiskit 0.46 / Aer on CPU. |
| 44 | gate_decomposition | `CX_gate_decompose_Clifford` | ok | runtime_error (UnboundLocalError) | 1.1042 | Qiskit 0.46 / Aer on CPU. |
