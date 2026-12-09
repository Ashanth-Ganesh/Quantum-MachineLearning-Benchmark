"""Run one completion per disposable, network-disabled Docker container."""

import json
import os
import subprocess
import threading
import time
import uuid

from .io import Row, encode

RESTRICTIONS = [
    "--pull=never", "--network=none", "--ipc=private", "--read-only",
    "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=256m,mode=1777",
    "--user=65534:65534", "--cap-drop=ALL", "--security-opt=no-new-privileges",
    "--cpus=1", "--memory=3g", "--memory-swap=3g", "--pids-limit=96",
    "--log-driver=none", "--ulimit=core=0",
]
OUTPUT_LIMIT = 256 * 1024


def docker_env() -> dict[str, str]:
    # The CLI needs the host's Docker context and Windows process discovery only.
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
               "TEMP", "TMP", "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG"}
    return {name: value for name, value in os.environ.items() if name.upper() in allowed}


def image_metadata(tag: str) -> Row:
    proc = subprocess.run(["docker", "image", "inspect", tag, "--format", "{{.Id}}"],
                          capture_output=True, text=True, timeout=20, env=docker_env())
    if proc.returncode:
        raise RuntimeError(f"Docker image {tag} is unavailable. {proc.stderr.strip()}")
    image = proc.stdout.strip()
    pinned = "qbext-worker-pinned:" + image.removeprefix("sha256:")
    pin = subprocess.run(["docker", "tag", image, pinned], capture_output=True, text=True, timeout=20,
                         env=docker_env())
    if pin.returncode:
        raise RuntimeError(f"Unable to retain {tag} for resumable runs. {pin.stderr.strip()}")
    proc = subprocess.run(["docker", "run", "--rm", *RESTRICTIONS, pinned, "versions"],
                          capture_output=True, text=True, timeout=30, env=docker_env())
    if proc.returncode:
        raise RuntimeError(f"Unable to start {tag}. {proc.stderr.strip()}")
    return {"tag": tag, "id": image, "retained_tag": pinned, **json.loads(proc.stdout)}


def require_image(image: Row) -> str:
    reference = image.get("retained_tag", image["id"])
    proc = subprocess.run(["docker", "image", "inspect", reference, "--format", "{{.Id}}"],
                          capture_output=True, text=True, timeout=20, env=docker_env())
    if proc.returncode or proc.stdout.strip() != image["id"]:
        raise RuntimeError(f"Recorded worker image {reference} for {image['tag']} is unavailable or changed. "
                           "Restore the recorded image or use a new run ID.")
    return reference


def run_worker(image: str, payload: Row) -> Row:
    name = "qbext-" + uuid.uuid4().hex
    command = ["docker", "run", "--rm", "-i", "--name", name, *RESTRICTIONS, image]
    start = time.monotonic()
    chunks: list[bytes] = []
    over_limit = threading.Event()
    env = docker_env()
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, env=env) as proc:
        assert proc.stdin is not None and proc.stdout is not None

        def drain() -> None:
            remaining = OUTPUT_LIMIT
            while block := proc.stdout.read1(8192):
                if len(block) > remaining:
                    over_limit.set()
                if remaining:
                    chunks.append(block[:remaining])
                    remaining -= min(remaining, len(block))

        def send() -> None:
            try:
                with proc.stdin:
                    proc.stdin.write(encode(payload).encode("utf-8"))
            except BrokenPipeError:
                pass

        reader = threading.Thread(target=drain, daemon=True)
        writer = threading.Thread(target=send, daemon=True)
        reader.start()
        writer.start()
        try:
            proc.wait(timeout=payload["timeout"] + 8)
        except subprocess.TimeoutExpired:
            try:
                subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=12, env=env)
            finally:
                proc.kill()
                proc.wait()
            return {"runtime_status": "timeout", "error_category": "timeout",
                    "error_confidence": "direct",
                    "elapsed_seconds": round(time.monotonic() - start, 4)}
        finally:
            writer.join(timeout=2)
            reader.join(timeout=2)
        output = b"".join(chunks).decode("utf-8", errors="replace")
    spent = round(time.monotonic() - start, 4)
    if proc.returncode == 0 and not over_limit.is_set():
        results = [line.removeprefix("QBEXT_RESULT ") for line in output.splitlines()
                   if line.startswith("QBEXT_RESULT ")]
        if len(results) == 1:
            try:
                result = json.loads(results[0])
                if isinstance(result, dict):
                    return {**result, "container_elapsed_seconds": spent}
            except json.JSONDecodeError:
                pass
    status = "infrastructure_error" if proc.returncode in (125, 126, 127) else "worker_crash"
    return {"runtime_status": status, "error_category": status, "error_confidence": "direct",
            "elapsed_seconds": spent, "diagnostic": "Worker exceeded output limit." if over_limit.is_set()
            else f"Docker/worker exit {proc.returncode}. {output[-2400:]}"}
