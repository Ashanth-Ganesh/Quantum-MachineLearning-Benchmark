# Quantum-MachineLearning-Benchmark
An improvised Benchmark application for Quantum machine Learning and other Quantum algorithms

**QuanBench reproduction and extensions**

The [research report](reports/final/report.md), its [machine-readable summary](reports/final/summary.json), and the [provenance audit](reports/audit.md) are the main entry points. The report includes the author-released GPT-4.1 replay, State Fidelity on the same saved completions, and the local Qwen comparison across Qiskit, Cirq, and PennyLane. Run manifests and per-sample JSONL are under `runs/`.

## Setup

Use Docker Desktop in Linux-container mode and a host Python 3.10 or later. The evaluation images use a pinned Linux Python 3.10.22 base image. `docker/qiskit.lock.txt`, `ml.lock.txt`, and `frameworks.lock.txt` constrain the corresponding SDK stacks. The ML build fetches and checks the public MNIST archives once. All evaluation containers run offline.

The source references are already present in this workspace. If setting up another copy, use these commands to obtain QuanBench. The complete Git history is needed to extract the September 2025 public dataset.

```powershell
git -c core.autocrlf=false clone https://github.com/GuoXiaoYu1125/Quanbench.git upstream/Quanbench
git -C upstream/Quanbench checkout --detach 562b6ee545dd32823c84cb173bd88e710533f2dc
py -3 -m venv .venv
./.venv/Scripts/Activate.ps1
python -m pip install -r requirements-windows.lock.txt

docker build --target qiskit -t qbext-qiskit:1 -f docker/Dockerfile .
docker build --target ml -t qbext-ml:1 -f docker/Dockerfile .
docker build --target frameworks -t qbext-frameworks:1 -f docker/Dockerfile .
```

On Linux or WSL, activate with `source .venv/bin/activate` and install with `python -m pip install -r requirements.txt`. Run the same Docker commands. The Linux workers use CPU-only libraries. The supplied Windows local inference script uses the first Vulkan device, which was the NVIDIA RTX 3050 Ti on the experiment machine.

## Free evaluation sequence

```powershell
python -m qbext.cli audit
python -m qbext.cli smoke
python -m qbext.cli upstream-replay
python -m qbext.cli evaluate --mode state-extension --input-run upstream-replay --run-id state-extension
python -m qbext.cli evaluate --mode state-extension --input-run fixture-smoke --run-id fixture-state
python -m qbext.cli validate-frameworks
python -m qbext.cli framework-smoke
$env:QBEXT_TEST_DOCKER = "1"
python -m pytest -q
```

The original arm evaluates the corrected root file with the authors' evaluator and unchanged test bodies. The dataset and example samples are pinned and hashed. The canonical audit determines which tasks are comparable before replay. A historical public dataset is available as a separate run.

```powershell
python -m qbext.cli audit --config configs/historical.yaml
python -m qbext.cli upstream-replay --config configs/historical.yaml --run-id historical-replay
```

Each stage checkpoints individual evaluations. Repeat the command with the same run ID and unchanged inputs to reuse completed rows. Docker images used during evaluation are retained by content-specific tags for resumability. A new run ID is required for changed settings or inputs. The canonical audit has a fixed run ID per dataset variant. Canonical failure details and all per-sample exclusions remain in the corresponding run.

## Local model and hosted generation

The matched runs use **Qwen2.5-Coder-1.5B-Instruct** and **Qwen2.5-Coder-3B-Instruct** in Q4_K_M, five independent samples per task/framework, temperature 0.8, matched seeds, and 384 output tokens. The local Windows script fetches the public checkpoint and llama.cpp build b12927 into `.tooling/`, verifies their SHA-256 digests, and launches a temporary authenticated loopback server. It then evaluates the saved code inside the offline workers.

```powershell
python -m qbext.cli generate --config configs/local_multiframework.yaml --dry-run
powershell -ExecutionPolicy Bypass -File tools/run-local.ps1 -RunId local-multiframework
powershell -ExecutionPolicy Bypass -File tools/run-local.ps1 -Size 3B
```

The local adapter also accepts another OpenAI-compatible server on a literal loopback URL. Set the model ID, revision, quantization, endpoint and settings in a copy of `configs/local_multiframework.yaml`. Changing the model or runtime requires a fresh run ID. The completed run's output is already saved, so report rebuilding needs only the reporting dependencies.

For a hosted model, copy `configs/hosted-example.yaml`, set a verified versioned model ID and input/output rates, enable the model, and set the appropriate provider key as an environment variable. The CLI supports OpenAI and OpenRouter. Before any hosted request, it computes a conservative request estimate using the full plan and requires explicit `--allow-paid` or `ENABLE_PAID_GENERATION=1`. The rate ceiling assumes the supplied rates and excludes provider-side fees outside the configured rates. The only network-enabled step that generates candidates is `generate`.

```powershell
python -m qbext.cli generate --config configs/hosted-example.yaml --framework qiskit --dry-run
```

After individual approval, use `generate --allow-paid --run-id <id>` followed by `evaluate --mode original --run-id <id>`. For a matched experiment, extend `multiframework.yaml` and use `evaluate --mode multiframework --run-id <id>`. Enabled models in that configuration receive identical task cases and sampling settings across all three frameworks. For a sweep, use `generate --temperature <value>` with a distinct run ID for each setting, evaluate the runs, and pass their IDs to `temperature-report`. Provider requests are checkpointed individually. An unresolved dispatch receipt after an interruption requires reconciliation with the provider before resumption.

## Rebuild and inspect reports

```powershell
python -m qbext.cli report --run-id upstream-replay
python -m qbext.cli report --run-id state-extension
python -m qbext.cli report --run-id local-multiframework
python -m qbext.cli combine-matched --run-id paired-models local-multiframework local-multiframework-3b
python -m qbext.cli study --framework paired-models --historical historical-replay
```

Rebuilding reports reads saved rows and checks their hashes. It requires neither model inference nor quantum simulation. Each run contains immutable raw generations, an execution manifest, per-sample JSONL and CSV, error traces and aggregated JSON/CSV. Reports contain 250 DPI PNG figures, editable SVGs and figure-availability notes. `fixtures` in a run title denotes handwritten smoke data. `historical_public` denotes the unverified September 2025 public snapshot.

### Evaluation details

- The 44-task category assignment is inferred. The six State Fidelity tasks are 02, 16, 17, 19, 24 and 36. Task 36 receives a Bell input. Task 19 records both the canonical logical state and a separate reading of the prompt in the original Qiskit basis.
- Process Fidelity compares ideal unitary circuits at the arguments registered in `qbext/qiskit_diagnostics.py`. Aer call groups, shot counts and explicit seeds are saved with the evaluations. The seeded fallback stream starts from `seed + 100 * task_id + sample_index`. Resets, dynamic control, qubit-count mismatches and size limits receive explicit diagnostic statuses.
- The matched arm adds three unmeasured gate decompositions, tasks 27, 42 and 43. Gate restrictions and analytic targets are declared in `datasets/matched_tasks.json`. The three framework APIs use their native circuits or tapes. All mathematical comparisons use q0 first, and all references have asymmetric basis-state and CNOT validation evidence.
- Workers run as UID 65534, with no network, no host binds or credentials, a read-only root, a bounded temporary filesystem, CPU/memory/PID limits and a wall timeout. The original evaluator still shares the test namespace with candidate code, which limits the integrity of results for adversarial submissions.

## Sources and licenses

- Guo, Wang, and Zhao, *QuanBench: Benchmarking Quantum Code Generation with Large Language Models*, ASE 2025. [Paper](https://arxiv.org/abs/2510.16779v1) · [Authors' repository](https://github.com/GuoXiaoYu1125/Quanbench/tree/562b6ee545dd32823c84cb173bd88e710533f2dc) · [MIT notice](LICENSES/QuanBench-MIT.txt)
- Slim et al., *QuanBench+: A Unified Multi-Framework Benchmark for LLM-Based Quantum Code Generation*, 2026. Inspected as prior work. [Paper](https://arxiv.org/abs/2604.08570v2) · [Repository revision](https://github.com/JawadKotaichh/quanbench-plus/tree/2dfd1a863b13d3762a734ed96742adb39e65e34b)
- Qwen local models and llama.cpp runtime. [Qwen 1.5B model card](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/tree/f86cb2c1fa58255f8052cc32aeede1b7482d4361) · [Qwen 3B model card](https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct-GGUF/tree/f74adce6aa16316c625447af059dbebe4983757c) · [llama.cpp b12927](https://github.com/ggml-org/llama.cpp/releases/tag/b12927) · [Notices](LICENSES/)
