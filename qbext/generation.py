"""Independent, checkpointed hosted or loopback model requests."""

import ast
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .audit import load_tasks
from .experiment import directories, initialize, raw_row, seed_for, write_raw
from .io import Row, digest, encode, read_json, sha256, utc_now, write_json

SYSTEM_PROMPT = ("Complete the Python programming task. Return one complete Python module containing the "
                 "requested function and any necessary imports. Provide code only.")
ENDPOINTS = {
    "openai": ("https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"),
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def endpoint(model: Row) -> tuple[str, str | None]:
    provider = model["provider"]
    if provider == "local":
        url = model["endpoint"]
        parts = urlsplit(url)
        if (parts.scheme != "http" or parts.hostname not in {"127.0.0.1", "::1"} or not parts.port
                or parts.username or parts.password or parts.query or parts.fragment
                or parts.path != "/v1/chat/completions"):
            raise ValueError("Local models require a literal loopback /v1/chat/completions endpoint.")
        return url, os.environ.get("QBEXT_LOCAL_API_KEY")
    try:
        url, key = ENDPOINTS[provider]
    except KeyError as exc:
        raise ValueError(f"Unsupported provider {provider}.") from exc
    if not os.environ.get(key):
        raise ValueError(f"Set {key} in the environment for {provider}.")
    return url, os.environ[key]


def extract(raw: str, entry: str) -> tuple[str, str | None]:
    def has_entry(code: str) -> bool:
        try:
            return any(isinstance(node, ast.FunctionDef) and node.name == entry for node in ast.parse(code).body)
        except SyntaxError:
            return False

    candidates = [raw.strip()]
    fences = re.findall(r"```(?:python|py)?[ \t]*\r?\n([\s\S]*?)(?:```|\Z)", raw, re.I)
    candidates.extend(block.strip() for block in fences)
    for index, code in enumerate(candidates):
        if has_entry(code):
            return code, None if index == 0 else "code_fence_extracted"
    if fences:
        return fences[0].strip(), "entry_missing_or_invalid_in_code_fence"
    return raw.strip(), "entry_missing_or_invalid"


def _rate(model: Row, dimension: str) -> float:
    name = f"{dimension}_usd_per_million"
    value = model.get(name)
    if not isinstance(value, (float, int)) or not 0 <= value < float("inf"):
        raise ValueError(f"Supply a verified {name} for enabled hosted model {model['id']}.")
    return float(value)


def cost(model: Row, input_tokens: int, output_tokens: int) -> float:
    if model["provider"] == "local":
        return 0.0
    return (input_tokens * _rate(model, "input") + output_tokens * _rate(model, "output")) / 1e6


def plan(config: Row, selected_framework: str | None, models: list[Row], *, validated: bool) -> list[Row]:
    from .matched import specs, validated_specs

    generation = config["generation"]
    problems = load_tasks(config["dataset_variant"])
    frameworks = [selected_framework] if selected_framework else config["frameworks"]
    if not set(frameworks) <= set(config["frameworks"]):
        raise ValueError("Requested framework is unavailable in this configuration.")
    matched = len(config["frameworks"]) > 1
    tasks = (validated_specs(config) if validated else specs(config)) if matched else [
        {"task_id": task_id, "entry_point": row["entry_point"],
         "frameworks": {"qiskit": {"prompt": row["complete_prompt"]}}}
        for task_id, row in sorted(problems.items())
    ]
    return [{
        "model": model, "task": task, "framework": framework, "sample_index": index,
        "prompt": task["frameworks"][framework]["prompt"],
        "max_tokens": generation["max_output_tokens"],
    } for task in tasks for model in models for index in range(config["samples_per_task"]) for framework in frameworks]


@contextmanager
def generation_lock(run: Path):
    lock = run / ".generation-in-progress"
    try:
        with lock.open("x", encoding="utf-8") as file:
            file.write(f"pid={os.getpid()} started={utc_now()}\n")
    except FileExistsError as exc:
        raise RuntimeError(f"Another generation process owns {lock}.") from exc
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def request_sample(job: Row, run_id: str, config: Row, problem: Row,
                   location: tuple[str, str | None], quote: float) -> Row:
    model, prompt = job["model"], job["prompt"]
    url, credential = location
    body = {"model": model["id"], "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                              {"role": "user", "content": prompt}]}
    body[model.get("max_tokens_parameter", "max_tokens")] = job["max_tokens"]
    if model.get("send_temperature", True):
        body["temperature"] = config["temperature"]
    if model.get("send_seed", False):
        body["seed"] = seed_for({"task_id": problem["task_id"], "sample_index": job["sample_index"]}, config["seed"])
    headers = {"Content-Type": "application/json"}
    if credential:
        headers["Authorization"] = f"Bearer {credential}"
    opener = build_opener(ProxyHandler({}), NoRedirect())
    req = Request(url, data=encode(body).encode("utf-8"), headers=headers, method="POST")
    row = raw_row(run_id, problem, config, "", job["sample_index"], model["id"],
                  framework=job["framework"], source="local_llm" if model["provider"] == "local" else "api",
                  temperature=config["temperature"], prompt=prompt)
    row.update(provider=model["provider"], system_prompt=SYSTEM_PROMPT,
               messages_sha256=digest(encode(body["messages"])), created_utc=utc_now(),
               provider_snapshot=model.get("snapshot"), settings=body,
               seed=body.get("seed"), budget_reservation_usd=quote)
    start = time.monotonic()
    try:
        with opener.open(req, timeout=model.get("timeout_seconds", 180)) as response:
            data = json.loads(response.read(8 * 1024 * 1024))
        choice = data["choices"][0]
        content = choice["message"]["content"]
        if not isinstance(content, str):
            raise ValueError("Provider returned a non-text completion.")
        parsed, warning = extract(content, job["task"]["entry_point"])
        usage = data.get("usage") or {}
        incoming, outgoing = usage.get("prompt_tokens"), usage.get("completion_tokens")
        reported_cost = usage.get("cost") if model["provider"] == "openrouter" else None
        estimated = (float(reported_cost) if reported_cost is not None else
                     cost(model, incoming, outgoing) if incoming is not None and outgoing is not None else
                     0.0 if model["provider"] == "local" else None)
        row.update(raw_response=content, extracted_code=parsed, parser_warning=warning,
                   provider_response_id=data.get("id"), provider_model=data.get("model"),
                   provider_system_fingerprint=data.get("system_fingerprint"), finish_reason=choice.get("finish_reason"),
                   temperature_effective=body.get("temperature"),
                   temperature_evidence="requested_and_accepted" if "temperature" in body else "provider_default",
                   input_tokens=incoming, output_tokens=outgoing, estimated_cost_usd=estimated)
    except HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", errors="replace")
        row.update(generation_status="http_error", generation_error=f"{exc.code} {detail}")
    except (URLError, OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        row.update(generation_status="provider_error", generation_error=f"{type(exc).__name__}: {exc}")
    if credential and row.get("generation_error"):
        row["generation_error"] = row["generation_error"].replace(credential, "[redacted]")
    row["latency_seconds"] = round(time.monotonic() - start, 4)
    return row


def generate_run(run_id: str, config: Row, framework: str | None, allow_paid: bool, dry_run: bool) -> None:
    settings = config["generation"]
    models = [model for model in settings["models"] if model.get("enabled")]
    if len({model["id"] for model in models}) != len(models):
        raise ValueError("Enabled model IDs must be unique.")
    if dry_run:
        planned_models = models or [{"id": "example model", "provider": "local"}]
        jobs = plan(config, framework, planned_models, validated=False)
        pending_upper = sum(cost(job["model"], len((SYSTEM_PROMPT + job["prompt"]).encode("utf-8")) + 512,
                                 job["max_tokens"]) for job in jobs) if models else None
        print(encode({"enabled_models": [m["id"] for m in models], "calls_per_model": len(jobs) // len(planned_models),
                      "planned_calls": len(jobs) if models else 0, "estimated_hosted_ceiling_usd": pending_upper,
                      "max_api_spend_usd": settings["max_api_spend_usd"]}))
        return
    if not models:
        raise ValueError("No models enabled in the configuration. Use --dry-run to estimate calls.")
    if any(model["provider"] != "local" for model in models) and not (allow_paid or os.getenv("ENABLE_PAID_GENERATION") == "1"):
        raise ValueError("Hosted generation requires explicit --allow-paid or ENABLE_PAID_GENERATION=1.")
    if settings.get("max_parallel_generations", 2) < 1 or settings["max_output_tokens"] < 1 or settings["max_api_spend_usd"] < 0:
        raise ValueError("Invalid generation settings.")
    locations = {model["id"]: endpoint(model) for model in models}
    jobs = plan(config, framework, models, validated=True)
    mode = "multiframework" if len(config["frameworks"]) > 1 else "fresh-baseline"
    run, _ = directories(run_id)
    run.mkdir(parents=True, exist_ok=True)
    with generation_lock(run):
        manifest = initialize(run_id, mode, config)
        signature = digest(encode(jobs))
        if manifest.get("generation_plan_sha256", signature) != signature:
            raise ValueError("This run ID already uses a different generation plan.")
        manifest["generation_plan_sha256"] = signature
        manifest["generation_system_prompt"] = SYSTEM_PROMPT
        write_json(run / "manifest.json", manifest)
        tasks = load_tasks(config["dataset_variant"])
        parts = run / "raw_generations/checkpoints"
        parts.mkdir(parents=True, exist_ok=True)
        pending, records = [], {}
        reserved = 0.0
        for index, job in enumerate(jobs):
            path = parts / f"{index:06}.json"
            reservation = path.with_suffix(".reserved")
            if path.exists():
                records[index] = read_json(path)
                saved = records[index]
                reserved += max(saved.get("budget_reservation_usd", 0), saved.get("estimated_cost_usd") or 0)
            elif reservation.exists():
                raise RuntimeError(f"Request {index} has an unresolved dispatch receipt. "
                                   "Reconcile its response before dispatching further requests.")
            else:
                quote = cost(job["model"], len((SYSTEM_PROMPT + job["prompt"]).encode("utf-8")) + 512, job["max_tokens"])
                reserved += quote
                pending.append((index, job, path, reservation, quote))
        cap = settings["max_api_spend_usd"]
        if reserved > cap:
            raise ValueError(f"Conservative request estimate USD {reserved:.4f} exceeds the USD {cap:.4f} spend cap.")

        budget_lock = threading.Lock()
        projected = reserved

        def dispatch(item: tuple) -> tuple[int, Row]:
            nonlocal projected
            index, job, path, reservation, quote = item
            with budget_lock:
                if projected > cap:
                    raise RuntimeError("Observed charges raised projected spend above the configured limit.")
            write_json(reservation, {"planned_utc": utc_now(), "budget_reservation_usd": quote})
            row = request_sample(job, run_id, config, tasks[job["task"]["task_id"]],
                                 locations[job["model"]["id"]], quote)
            write_json(path, row)
            reservation.unlink()
            with budget_lock:
                projected += max(0, (row["estimated_cost_usd"] or 0) - quote)
            return index, row

        print(f"{len(jobs)} planned requests, {len(records)} cached, {len(pending)} pending, "
              f"USD {reserved:.4f} estimated maximum.", flush=True)
        with ThreadPoolExecutor(max_workers=settings.get("max_parallel_generations", 2)) as executor:
            futures = [executor.submit(dispatch, item) for item in pending]
            for future in as_completed(futures):
                index, row = future.result()
                records[index] = row
                if len(records) % 10 == 0 or len(records) == len(jobs):
                    print(f"{run_id} generation {len(records)}/{len(jobs)} complete", flush=True)
        raw = write_raw(run_id, [records[index] for index in range(len(jobs))])
        manifest["artifact_hashes"]["raw_generations"] = sha256(raw)
        manifest["generation_counts"] = {status: sum(row["generation_status"] == status for row in records.values())
                                         for status in sorted({row["generation_status"] for row in records.values()})}
        write_json(run / "manifest.json", manifest)
        print(encode(manifest["generation_counts"]))
