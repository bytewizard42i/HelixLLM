#!/usr/bin/env python3
"""Tail-aware 4-physical-host burst benchmark: Penelope + Chuck + Terry + Sparkle.

Fixes the small-queue straggler effect observed in four-host-burst.json by
tracking each worker's rolling job latency and holding back the final jobs
from slow workers when a faster worker will finish sooner.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
import queue
import statistics
import sys
import threading
import time

from gguf import GGUFReader

import burst
import compare
import run_four_host_burst as r4

OUTPUT = Path(__file__).resolve().parent.parent / "evidence/four-host-tail-aware.json"


def run_tail_aware_round(active, layout, round_no, expected, ref_tokens, est_s):
    fixtures = burst.work(round_no)
    waiting = queue.SimpleQueue()
    for job_id, fixture in enumerate(fixtures):
        waiting.put((job_id, fixture))

    lock = threading.Lock()
    remaining = [len(fixtures)]
    fastest_est = min(est_s[label] for label, _ in active)
    start_ns = []
    barrier = threading.Barrier(len(active), action=lambda: start_ns.append(time.perf_counter_ns()), timeout=30)

    def serve(label, worker):
        done = []
        peak = [0]
        barrier.wait()
        while True:
            with lock:
                if remaining[0] <= 0:
                    return done
                # Tail-aware gate: avoid handing the final tail jobs to a worker
                # significantly slower than the fastest worker in the pool.
                if remaining[0] <= len(active) and est_s[label] > fastest_est * 1.45:
                    return done
                try:
                    job_id, fixture = waiting.get_nowait()
                except queue.Empty:
                    return done
                remaining[0] -= 1
            t0 = time.perf_counter()
            trial = compare.generate([worker], peak, compare.PROMPTS[fixture][0])
            dt = time.perf_counter() - t0
            with lock:
                est_s[label] = 0.7 * est_s[label] + 0.3 * dt
            digest = burst.answer_digest(trial)
            tok_eq = trial["tokens"] == ref_tokens[fixture]
            dig_eq = digest == expected[fixture]
            compare.check(tok_eq, f"Token mismatch on {label} job {job_id}")
            if label != "sparkle":
                compare.check(dig_eq, f"Score digest mismatch on Haswell host {label} job {job_id}")
            done.append({
                "job": job_id, "host": label, "fixture": fixture,
                "answer": digest, "tokens_equal": tok_eq, "score_digests_equal": dig_eq,
                "completed_ns": time.perf_counter_ns() - start_ns[0],
                "duration_s": round(dt, 4),
                "peak_kib": peak[0],
            })

    with ThreadPoolExecutor(max_workers=len(active)) as pool:
        jobs = [j for f in [pool.submit(serve, l, w) for l, w in active] for j in f.result()]
    jobs.sort(key=lambda x: x["job"])
    return {"layout": layout, "round": round_no, "jobs": jobs}


def main() -> int:
    compare.check(not OUTPUT.exists(), f"Refusing to overwrite {OUTPUT}")
    expected = burst.reference()
    ref_raw = json.loads((Path(__file__).resolve().parent / "two-host-report.json").read_text())["runs"]["single"]["trials"]
    ref_tokens = {country: trial["tokens"] for country, trial in ref_raw.items()}
    print("TERRY_PROOF_BEFORE:", r4.check_terry_proof_health(), flush=True)

    reader = GGUFReader(r4.PENELOPE_MODEL)
    tensors = {t.name: t for t in reader.tensors}
    est_s = {}
    rounds = []
    with ExitStack() as stack:
        penelope = stack.enter_context(r4.start_penelope(tensors))
        chuck = stack.enter_context(r4.start_chuck(tensors))
        terry = stack.enter_context(r4.start_terry(tensors))
        sparkle = stack.enter_context(r4.start_sparkle(tensors))
        for name, w in (("penelope", penelope), ("chuck", chuck), ("terry", terry), ("sparkle", sparkle)):
            t0 = time.perf_counter()
            trial = compare.generate([w], [0], compare.PROMPTS["France"][0])
            est_s[name] = time.perf_counter() - t0
            compare.check(trial["tokens"] == ref_tokens["France"], f"Warmup token mismatch on {name}")
            print(f"WARMUP_EST: {name} {est_s[name]:.2f}s", flush=True)

        for r in range(burst.ROUNDS):
            order = ("penelope_alone", "quad_tail_aware") if r % 2 == 0 else ("quad_tail_aware", "penelope_alone")
            for layout in order:
                active = [("penelope", penelope)] if layout == "penelope_alone" else [
                    ("penelope", penelope), ("chuck", chuck), ("terry", terry), ("sparkle", sparkle),
                ]
                rec = run_tail_aware_round(active, layout, r, expected, ref_tokens, dict(est_s))
                rounds.append(rec)
                wall = max(j["completed_ns"] for j in rec["jobs"]) / 1e9
                counts = {}
                for j in rec["jobs"]:
                    counts[j["host"]] = counts.get(j["host"], 0) + 1
                print(f"round={r} layout={layout} wall={wall:.2f}s work={counts}", flush=True)

    print("TERRY_PROOF_AFTER:", r4.check_terry_proof_health(), flush=True)

    summary = {}
    for layout in ("penelope_alone", "quad_tail_aware"):
        items = [r for r in rounds if r["layout"] == layout]
        walls = [max(j["completed_ns"] for j in r["jobs"]) / 1e9 for r in items]
        total_jobs = sum(len(r["jobs"]) for r in items)
        total_wall = sum(walls)
        work = {}
        for r in items:
            for j in r["jobs"]:
                work[j["host"]] = work.get(j["host"], 0) + 1
        summary[layout] = {
            "accepted": total_jobs,
            "median_batch_seconds": round(statistics.median(walls), 4),
            "tokens_per_second": round((total_jobs * compare.STEPS) / total_wall, 4),
            "work_by_host": work,
        }
    summary["quad_tail_aware_vs_penelope"] = round(
        summary["quad_tail_aware"]["tokens_per_second"] / summary["penelope_alone"]["tokens_per_second"], 4
    )

    report = {
        "model": "qwen3:4b",
        "weights": compare.MODEL,
        "scheduler": "tail-aware (hold final jobs from workers >1.45x slower than fastest)",
        "local_simulation": False,
        "rounds": rounds,
        "summary": summary,
    }
    with OUTPUT.open("x") as fh:
        json.dump(report, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("SUMMARY:", json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
