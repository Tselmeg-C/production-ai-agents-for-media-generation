"""Run homework 3 on Nebius: groups one at a time, one interrupted group and its resume.

Resumable: progress is written to run-state.json after each step, so rerunning continues
where it stopped. It stops at the first Job that does not end as expected and leaves the
decision to you.

Needs: the nebius CLI profile (`default`), the AWS CLI profile (bucket access) and the
Homework 2 .env for the bucket's S3 endpoint.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import dotenv_values
from PIL import Image

HW3 = Path(__file__).resolve().parent
HW2 = HW3.parent / "production-ai-agents-for-media-generation-hw2"
sys.path.insert(0, str(HW3))
import prepare_orders as po  # noqa: E402

NEB = os.path.expanduser("~/.nebius/bin/nebius")
AWS = os.path.expanduser("~/.local/bin/aws")
PROJECT = "project-e00w4ky2pr00hmvkcst2qk"
BUCKET_ID = "storagebucket-e0012023586024527181209"
BUCKET = "media-gen-course-hw2"
RUN = "hw3-factory-scale"
PREFIX = f"runs/03-batch-media-generation-at-scale/{RUN}"
ENDPOINT = dotenv_values(HW2 / ".env")["S3_ENDPOINT_URL"]
PNG_END = bytes.fromhex("00000000" "49454e44" "ae426082")
IMAGE_SIZE = (512, 512)
FINAL = {"COMPLETED", "FAILED", "ERROR", "CANCELLED"}
STATE = HW3 / "run-state.json"
LOG = HW3 / "run-log.txt"
ANSI = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]")
INTERRUPT_GROUP = 3
THRESHOLD = 5  # complete pictures before the interruption


def log(msg: str) -> None:
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with LOG.open("a") as handle:
        handle.write(line + "\n")


def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"jobs": {}, "stage": {}, "extra_jobs": [], "notes": []}


def save_state(state: dict) -> None:
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    tmp.replace(STATE)


def nebius(*args: str):
    result = subprocess.run(
        [NEB, *args, "--format", "json"], capture_output=True, text=True,
        stdin=subprocess.DEVNULL, timeout=120,
    )
    text = ANSI.sub("", result.stdout).strip()
    if result.returncode != 0:
        raise RuntimeError(f"nebius {' '.join(args[:3])}: {ANSI.sub('', result.stderr).strip()}")
    return json.loads(text) if text else {}


def aws(*args: str, capture_bytes: bool = False):
    result = subprocess.run(
        [AWS, "s3", *args, "--endpoint-url", ENDPOINT],
        capture_output=True, stdin=subprocess.DEVNULL, check=True, timeout=300,
    )
    return result.stdout if capture_bytes else result.stdout.decode()


def job_status(job_id: str) -> str:
    return nebius("ai", "job", "get", "--id", job_id)["status"]["state"]


def submit(name: str, csv_path: Path, n: int, out_dir: str) -> str:
    args = (
        f"/app/batch_inference.py --kids /inputs/kids.csv --n {n} --step text --step illustration "
        f"--out /data/{PREFIX}/{out_dir} --region eu-north1 --platform gpu-h100-sxm "
        f"--preset 1gpu-16vcpu-200gb --billing preemptible"
    )
    op = nebius(
        "ai", "job", "create", "--parent-id", PROJECT, "--name", f"{RUN}-{name}",
        "--image", "docker.io/mnrozhkov/santa-worker:v0.1.0", "--container-command", "python",
        "--args", args, "--platform", "gpu-h100-sxm", "--preset", "1gpu-16vcpu-200gb",
        "--preemptible", "--follows-spot-price", "--disk-size", "100Gi", "--timeout", "1h",
        "--restart-policy", "never", "--inject-file", f"{csv_path}:/inputs/kids.csv",
        "--volume", f"{BUCKET_ID}:/data:rw", "--async",
    )
    job_id = op["resource_id"]
    log(f"submitted {RUN}-{name} as {job_id}")
    return job_id


def wait_for(job_id: str, poll_s: int = 15, timeout_s: int = 3600) -> str:
    deadline = time.monotonic() + timeout_s
    last = None
    while True:
        state = job_status(job_id)
        if state != last:
            log(f"{job_id} state {state}")
            last = state
        if state in FINAL:
            return state
        if time.monotonic() > deadline:
            raise TimeoutError(f"{job_id} still {state} after {timeout_s}s")
        time.sleep(poll_s)


def list_keys(out_dir: str) -> dict[str, str]:
    """Order ID -> bucket key for every illustration.png listed under the output folder (cheap)."""
    try:
        listing = aws("ls", f"s3://{BUCKET}/{PREFIX}/{out_dir}/", "--recursive")
    except subprocess.CalledProcessError:  # folder not created yet
        return {}
    keys = {}
    for line in listing.splitlines():
        key = line.split()[-1]
        match = re.search(r"/cards/([^/]+)/illustration\.png$", key)
        if match:
            keys[match.group(1)] = key
    return keys


def fetch(key: str) -> bytes:
    return aws("cp", f"s3://{BUCKET}/{key}", "-", capture_bytes=True)


def is_complete_png(data: bytes) -> bool:
    try:
        if not data.endswith(PNG_END):
            return False
        with Image.open(io.BytesIO(data)) as image:
            if image.format != "PNG" or image.size != IMAGE_SIZE:
                return False
            image.load()
        return True
    except (OSError, ValueError):
        return False


def group_csv(n: int) -> Path:
    return HW3 / "orders" / f"group-{n:02d}.csv"


def verify_group(n: int, job_id: str, allow_cancelled: bool = False) -> list[str]:
    """Check the Job ended as expected and that all 25 pictures are complete PNGs."""
    state = wait_for(job_id)
    if state != "COMPLETED" and not (allow_cancelled and state == "CANCELLED"):
        raise SystemExit(f"group {n:02d} ended {state}; stopping for a manual decision")
    keys = list_keys(f"group-{n:02d}")
    valid = sorted(i for i, key in keys.items() if is_complete_png(fetch(key)))
    log(f"group {n:02d}: {len(valid)} of 25 complete pictures in the bucket (Job {state})")
    if len(valid) != 25:
        raise SystemExit(f"group {n:02d} has {len(valid)} complete pictures, expected 25")
    return valid


def interrupted_group(state: dict, n: int) -> None:
    """Start group n, cancel it after THRESHOLD complete pictures, save them, then resume the rest."""
    stage = state["stage"]
    label = f"group-{n:02d}"
    out_dir = label
    saved_file = HW3 / f"saved-group-{n:02d}.txt"
    fingerprints_file = HW3 / f"fingerprints-before-group-{n:02d}.json"
    drawn_file = HW3 / f"drawn-group-{n:02d}-resume.txt"
    resume_csv = HW3 / "orders" / f"group-{n:02d}-resume.csv"

    if "interrupted_job" not in stage:
        stage["interrupted_job"] = submit(label, group_csv(n), 25, out_dir)
        save_state(state)
    job_id = stage["interrupted_job"]

    if "interrupted_final" not in stage:
        deadline = time.monotonic() + 2400
        while True:
            ready = len(list_keys(out_dir))
            status = job_status(job_id)
            if ready % 5 == 0 or status in FINAL:
                log(f"{label}: {ready} pictures listed, Job {status}")
            if ready >= THRESHOLD:
                break
            if status in FINAL:
                raise SystemExit(f"{label} ended before {THRESHOLD} pictures: {status}")
            if time.monotonic() > deadline:
                raise TimeoutError(f"{label} did not reach {THRESHOLD} pictures")
            time.sleep(2)
        log(f"cancelling {job_id} after {ready} listed pictures")
        nebius("ai", "job", "cancel", job_id)
        stage["cancel_requested_at"] = datetime.now(timezone.utc).isoformat()
        stage["interrupted_final"] = wait_for(job_id)
        save_state(state)

    if "saved" not in stage:
        keys = list_keys(out_dir)
        saved, incomplete, fingerprints = [], [], {}
        for order_id, key in sorted(keys.items()):
            data = fetch(key)
            if is_complete_png(data):
                saved.append(order_id)
                folder = HW3 / "pictures" / order_id
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "illustration.png").write_bytes(data)
                fingerprints[order_id] = hashlib.sha256(data).hexdigest()
            else:
                incomplete.append(order_id)
        saved_file.write_text("\n".join(saved) + "\n")
        fingerprints_file.write_text(json.dumps(fingerprints, indent=2) + "\n")
        log(f"saved complete: {len(saved)}; incomplete (will be redrawn): {incomplete}")
        stage["saved"] = saved
        stage["incomplete"] = incomplete
        save_state(state)

    if not resume_csv.exists():
        po.resume(n, saved_file)
    if "resume_job" not in stage:
        rows = sum(1 for _ in csv.DictReader(resume_csv.open(newline="", encoding="utf-8")))
        stage["resume_rows"] = rows
        stage["resume_job"] = submit(f"{label}-resume", resume_csv, rows, out_dir)
        save_state(state)
    if "resume_final" not in stage:
        final = wait_for(stage["resume_job"])
        if final != "COMPLETED":
            raise SystemExit(f"resume Job ended {final}; stopping for a manual decision")
        stage["resume_final"] = final
        save_state(state)

    if "drawn" not in stage:
        metrics = json.loads(fetch(f"{PREFIX}/{out_dir}/metrics_batch.json"))
        drawn = sorted(metrics["steps"]["illustration"]["latency_s"].keys())
        drawn_file.write_text("\n".join(drawn) + "\n")
        redrawn = sorted(set(stage["saved"]) & set(drawn))
        log(f"resume drew {len(drawn)} pictures; redrawn saved pictures: {len(redrawn)}")
        stage["drawn"] = drawn
        stage["redrawn"] = redrawn
        save_state(state)

    if "fingerprints_changed" not in stage:
        before = json.loads(fingerprints_file.read_text())
        keys = list_keys(out_dir)
        changed = [i for i, digest in before.items()
                   if hashlib.sha256(fetch(keys[i])).hexdigest() != digest]
        log(f"fingerprints after recovery: {len(before) - len(changed)} unchanged, {len(changed)} changed")
        stage["fingerprints_changed"] = changed
        save_state(state)

    state["jobs"][f"{label}-interrupted"] = stage["interrupted_job"]
    state["jobs"][f"{label}-resume"] = stage["resume_job"]
    save_state(state)


def main() -> None:
    state = load_state()
    state["jobs"].setdefault("group-01", "aijob-e00zcr49erxnfgshgx")
    # Group 02 ran to 25 pictures before its cancel took effect: a complete group, not an interruption.
    if "group-02" not in state["jobs"]:
        verify_group(2, "aijob-e00phecer0zfv5b5q9", allow_cancelled=True)
        state["jobs"]["group-02"] = "aijob-e00phecer0zfv5b5q9"
        save_state(state)
    if "empty-resume-group-02" not in state["extra_jobs"]:
        state["extra_jobs"].append("aijob-e00er754feqvw3npsc")  # zero-order resume, cancelled
        save_state(state)

    if f"group-{INTERRUPT_GROUP:02d}-interrupted" not in state["jobs"]:
        interrupted_group(state, INTERRUPT_GROUP)
    for n in range(2, 9):
        label = f"group-{n:02d}"
        if label in state["jobs"] or n == INTERRUPT_GROUP:
            continue
        job_id = submit(label, group_csv(n), 25, label)
        verify_group(n, job_id)
        state["jobs"][label] = job_id
        save_state(state)
    log("all groups finished")


if __name__ == "__main__":
    main()
