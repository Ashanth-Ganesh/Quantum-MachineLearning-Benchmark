"""Command-line workflow for audit, evaluation, generation and report rebuilds."""

import argparse
import sys
from pathlib import Path

from .audit import SAMPLES, load_tasks
from .config import default_config, load_config
from .experiment import audit_run, directories, evaluate_original, initialize, replay_rows, write_raw
from .fixtures import check_original_fixture, original_fixtures
from .io import read_json, read_jsonl


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="qbext")
    cmds = root.add_subparsers(dest="command", required=True)

    def add(name: str, config: str, run: str | None = None) -> argparse.ArgumentParser:
        cmd = cmds.add_parser(name)
        cmd.add_argument("--config", type=Path, default=default_config(config))
        if run is not None:
            cmd.add_argument("--run-id", default=run)
        return cmd

    add("audit", "paper_baseline")
    add("smoke", "smoke", "fixture-smoke")
    add("upstream-replay", "replay", "upstream-replay").add_argument("--samples", type=Path, default=SAMPLES)
    generate = add("generate", "paper_baseline", "fresh-baseline")
    generate.add_argument("--framework", choices=["qiskit", "cirq", "pennylane"])
    generate.add_argument("--allow-paid", action="store_true")
    generate.add_argument("--dry-run", action="store_true")
    generate.add_argument("--temperature", type=float, help="Override the configured temperature for a fresh run.")
    evaluate = add("evaluate", "paper_baseline", "")
    evaluate.add_argument("--mode", choices=["original", "state-extension", "multiframework"], required=True)
    evaluate.add_argument("--input-run")
    add("validate-frameworks", "multiframework", "framework-validation")
    add("framework-smoke", "multiframework", "framework-fixture-smoke")
    report = cmds.add_parser("report")
    report.add_argument("--run-id", required=True)
    study = cmds.add_parser("study")
    study.add_argument("--baseline", default="upstream-replay")
    study.add_argument("--state", default="state-extension")
    study.add_argument("--framework", default="paired-models")
    study.add_argument("--historical")
    combine = cmds.add_parser("combine-matched")
    combine.add_argument("--run-id", required=True)
    combine.add_argument("input_runs", nargs="+")
    sweep = cmds.add_parser("temperature-report")
    sweep.add_argument("input_runs", nargs="+")
    return root


def report_run(run_id: str) -> None:
    from .report import report

    summary = report(run_id)
    print(f"Report: reports/{run_id}/report.md", flush=True)
    for line in summary["console"]:
        print(line)


def main(argv: list[str] | None = None) -> None:
    args = parser().parse_args(argv)
    if args.command == "report":
        report_run(args.run_id)
        return
    if args.command == "study":
        from .study import build_study

        path = build_study(args.baseline, args.state, args.framework, args.historical)
        summary = read_json(path.with_name("summary.json"))
        for item in summary["arms"].values():
            for line in item["summary"]["console"]:
                print(line)
        print(f"Study report {path}")
        print(f"Tables {path.parent / 'tables'}")
        print(f"Figures {path.parent / 'figures'}")
        return
    if args.command == "combine-matched":
        from .combine import combine_matched

        combine_matched(args.run_id, args.input_runs)
        report_run(args.run_id)
        return
    if args.command == "temperature-report":
        from .study import temperature_table

        print(temperature_table(args.input_runs))
        return
    config = load_config(args.config)
    if args.command == "audit":
        manifest = audit_run(config)
        passed = sum(task["canonical_pass"] is True for task in manifest["provenance"]["tasks"])
        print(f"Canonical audit: {passed}/44 passes. See reports/audit*.md.", flush=True)
        report_run(manifest["run_id"])
    elif args.command in {"smoke", "upstream-replay"}:
        mode = "fixture-smoke" if args.command == "smoke" else "upstream-replay"
        manifest = initialize(args.run_id, mode, config)
        if mode == "fixture-smoke":
            raw = original_fixtures(args.run_id, config)
        else:
            raw = replay_rows(args.run_id, config, args.samples, load_tasks(config["dataset_variant"]))
        write_raw(args.run_id, raw)
        rows = evaluate_original(manifest, raw)
        if mode == "fixture-smoke":
            check_original_fixture(raw, rows)
        report_run(args.run_id)
    elif args.command == "generate":
        from .generation import generate_run

        if args.temperature is not None:
            if not 0 <= args.temperature <= 2:
                raise ValueError("Temperature must be between 0 and 2.")
            config["temperature"] = args.temperature
        generate_run(args.run_id, config, args.framework, args.allow_paid, args.dry_run)
    elif args.command == "evaluate":
        if not args.run_id:
            raise ValueError("--run-id is required for evaluation.")
        if args.mode == "state-extension":
            from .state_fidelity import extend_run

            if not args.input_run:
                raise ValueError("--input-run must name the saved original evaluation.")
            extend_run(args.run_id, args.input_run, config)
        else:
            run, _ = directories(args.run_id)
            manifest = read_json(run / "manifest.json")
            raw = read_jsonl(run / "raw_generations/samples.jsonl")
            if args.mode == "original":
                if manifest["mode"] not in {"fresh-baseline", "upstream-replay", "fixture-smoke"}:
                    raise ValueError("Original evaluation requires an original Qiskit generation run.")
                evaluate_original(manifest, raw)
            else:
                from .matched import evaluate_matched_run

                if manifest.get("combined_sources"):
                    raise ValueError("Re-evaluate the source runs, then rebuild the combined report.")
                evaluate_matched_run(manifest, raw)
        report_run(args.run_id)
    else:
        from .matched import fixture_run

        fixture_run(args.run_id, config, canonical=args.command == "validate-frameworks")
        report_run(args.run_id)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, FileNotFoundError) as err:
        print(f"qbext: {err}", file=sys.stderr)
        raise SystemExit(2) from err
