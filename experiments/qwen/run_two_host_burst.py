#!/usr/bin/env python3
"""Run a real two-host full-model burst benchmark (Penelope + Chuck) and verify it."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

import numpy as np
from gguf import GGUFReader

import burst
import compare
import two_host_burst

PENELOPE_RUNTIME = Path.home() / ".cache/helixctw-compute/ollama-v0.40.25"
PENELOPE_WORKER = Path.home() / ".cache/helixctw-compute/ember-lab/worker"
PENELOPE_MODEL = PENELOPE_RUNTIME / "models/blobs" / ("sha256-" + compare.MODEL)

REMOTE_HOST = "chuck"
REMOTE_BASE = "$HOME/.cache/helixctw-compute/ember-lab"
OUTPUT = Path(__file__).resolve().parent.parent / "evidence/penelope-chuck-burst.json"


@contextmanager
def start_remote_full_worker(tensors):
    cmd = [
        "ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes",
        REMOTE_HOST,
        f'LD_LIBRARY_PATH="{REMOTE_BASE}/lib" OPENBLAS_NUM_THREADS=1 '
        f'"{REMOTE_BASE}/worker" "{REMOTE_BASE}/models/sha256-{compare.MODEL}"',
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
    try:
        compare.write_all(proc.stdin, compare.layout(tensors, 0, 36))
        compare.check(compare.read_exact(proc.stdout, 2) == b"OK", "Chuck worker failed init.")
        yield proc
        proc.stdin.close()
        compare.check(proc.wait(timeout=12) == 0, "Chuck worker exited non-zero.")
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if proc.stdout:
            proc.stdout.close()


@contextmanager
def start_local_full_worker(tensors):
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = str(PENELOPE_RUNTIME / "lib/ollama")
    env["OPENBLAS_NUM_THREADS"] = "1"
    proc = subprocess.Popen(
        [str(PENELOPE_WORKER), str(PENELOPE_MODEL)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, bufsize=0,
    )
    try:
        compare.write_all(proc.stdin, compare.layout(tensors, 0, 36))
        compare.check(compare.read_exact(proc.stdout, 2) == b"OK", "Penelope worker failed init.")
        yield proc
        proc.stdin.close()
        compare.check(proc.wait(timeout=12) == 0, "Penelope worker exited non-zero.")
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if proc.stdout:
            proc.stdout.close()


def run_round(active: list[tuple[str, object]], layout: str, round_no: int) -> dict:
    fixtures = burst.work(round_no)
    waiting: queue.SimpleQueue[tuple[int, str]] = queue.SimpleQueue()
    for job_id, fixture in enumerate(fixtures):
        waiting.put((job_id, fixture))

    start_ns: list[int] = []
    barrier = threading.Barrier(len(active), action=lambda: start_ns.append(time.perf_counter_ns()), timeout=30)

    def serve(host_label: str, worker):
        done = []
        peak = [0]
        barrier.wait()
        while True:
            try:
                job_id, fixture = waiting.get_nowait()
            except queue.Empty:
                return done
            trial = compare.generate([worker], peak, compare.PROMPTS[fixture][0])
            digest = burst.answer_digest(trial)
            elapsed_ns = time.perf_counter_ns() - start_ns[0]
            # Approximate SSH payload for remote full-model request: 9 steps * (header + logits).
            tx_bytes = (len(compare.PROMPTS[fixture]) + compare.STEPS) * 12 + compare.STEPS * compare.SCORES_BYTES if host_label == "host_b" else 0
            done.append({
                "job": job_id,
                "attempt": f"{layout}-r{round_no}-j{job_id}-a1",
                "attempts": 1,
                "host": host_label,
                "fixture": fixture,
                "answer": digest,
                "completed_ns": elapsed_ns,
                "network_bytes": tx_bytes,
                "peak_kib": peak[0],
            })

    with ThreadPoolExecutor(max_workers=len(active)) as pool:
        futures = [pool.submit(serve, label, w) for label, w in active]
        jobs = [j for f in futures for j in f.result()]
    jobs.sort(key=lambda item: item["job"])
    return {"layout": layout, "round": round_no, "jobs": jobs}


def main() -> int:
    compare.check(not OUTPUT.exists(), f"Refusing to overwrite existing evidence: {OUTPUT}")
    reader = GGUFReader(PENELOPE_MODEL)
    tensors = {t.name: t for t in reader.tensors}

    rounds = []
    with ExitStack() as stack:
        penelope = stack.enter_context(start_local_full_worker(tensors))
        chuck = stack.enter_context(start_remote_full_worker(tensors))
        # Warm up both hosts once before timing.
        compare.generate([penelope], [0], compare.PROMPTS["France"][0])
        compare.generate([chuck], [0], compare.PROMPTS["France"][0])

        for r in range(burst.ROUNDS):
            order = ("host_a_alone", "host_b_alone", "pair") if r % 2 == 0 else ("pair", "host_b_alone", "host_a_alone")
            for layout in order:
                if layout == "host_a_alone":
                    active = [("host_a", penelope)]
                elif layout == "host_b_alone":
                    active = [("host_b", chuck)]
                else:
                    active = [("host_a", penelope), ("host_b", chuck)]
                rec = run_round(active, layout, r)
                rounds.append(rec)
                wall = max(j["completed_ns"] for j in rec["jobs"]) / 1e9
                print(f"round={r} layout={layout} wall={wall:.2f}s", flush=True)

    report = {
        "model": "qwen3:4b",
        "weights": compare.MODEL,
        "libraries": compare.LIBRARIES,
        "hosts": {"host_a": "Penelope (WSL2)", "host_b": "Chuck (native Ubuntu, 8T AVX2, 31 GiB)"},
        "local_simulation": False,
        "rounds": rounds,
    }
    summary = two_host_burst.summarize_report(report)
    with OUTPUT.open("x") as fh:
        json.dump(report, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("SUMMARY:", json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
