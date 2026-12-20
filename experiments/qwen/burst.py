"""Offline comparison of twelve simultaneous synthetic requests on one Linux host."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
import math
from pathlib import Path
import queue
import random
import statistics
import threading
import time

import compare
from compare import check
from verify import ARCHIVE, ARCHIVE_DIGEST, audit

# One independent sequence at a time per route. A sequence passing through
# several stages counts once. None of the route types starts a remote process.
LAYOUTS = {
    "single": (1, 1),
    "replicas_4": (4, 1),
    "stages_4": (1, 4),
    "stages_12": (1, 12),
}
ROUNDS = 4
JOBS = 12


def order(round_number):
    # Each layout occupies every position once, with balanced immediate neighbors.
    row = [0, 1, 3, 2]
    return [list(LAYOUTS)[(number + round_number) % ROUNDS] for number in row]


def work(round_number):
    countries = list(compare.PROMPTS) * 4
    random.Random(731 + round_number).shuffle(countries)
    return countries


def answer_digest(trial):
    # Compare every selected token and every complete score vector.
    check(len(trial["tokens"]) == len(trial["score_digests"]) == compare.STEPS,
          "Incomplete answer.")
    payload = json.dumps([trial["tokens"], trial["score_digests"]], separators=(",", ":"))
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def reference():
    check(compare.digest(ARCHIVE) == ARCHIVE_DIGEST, "Unexpected reference bytes.")
    baseline = json.loads(ARCHIVE.read_bytes())
    audit(baseline)
    return {country: answer_digest(trial)
            for country, trial in baseline["runs"]["single"]["trials"].items()}


def timed_burst(routes, peaks, countries):
    # Put all jobs in a single queue before starting the clock. Each thread
    # exclusively owns a complete route, so two prompts never share live state.
    waiting = queue.SimpleQueue()
    for number, country in enumerate(countries):
        waiting.put((number, country))
    start = []

    def release():
        start.append(time.perf_counter_ns())

    barrier = threading.Barrier(len(routes), action=release, timeout=15)

    def serve(index):
        finished = []
        barrier.wait()
        while True:
            try:
                number, country = waiting.get_nowait()
            except queue.Empty:
                return finished
            trial = compare.generate(routes[index], peaks[index], compare.PROMPTS[country][0])
            digest = answer_digest(trial)
            elapsed = time.perf_counter_ns() - start[0]
            finished.append(dict(job=number, fixture=country, route=index,
                                 answer=digest, completed_ns=elapsed))

    with ThreadPoolExecutor(max_workers=len(routes)) as pool:
        futures = [pool.submit(serve, index) for index in range(len(routes))]
        records = [record for future in futures for record in future.result()]
    return sorted(records, key=lambda item: item["job"])


def run_layout(options, model, tensors, label, round_number):
    copies, stages = LAYOUTS[label]
    width = 36 // stages
    peaks = [[0] * stages for _ in range(copies)]
    with ExitStack() as processes:
        routes = []
        for index in range(copies):
            workers = [processes.enter_context(compare.start_worker(
                options, model, tensors, begin, begin + width, None))
                for begin in range(0, 36, width)]
            routes.append(workers)
            compare.generate(workers, peaks[index], compare.PROMPTS["France"][0])
        records = timed_burst(routes, peaks, work(round_number))
    return dict(layout=label, round=round_number, peaks_kib=peaks, jobs=records)


def checked_times(record, expected):
    copies, stages = LAYOUTS[record["layout"]]
    peaks = record["peaks_kib"]
    check(len(peaks) == copies and all(len(route) == stages for route in peaks)
          and all(type(value) is int and value > 0 for route in peaks for value in route),
          "Bad worker count or memory record.")
    jobs = record["jobs"]
    check([job["job"] for job in jobs] == list(range(JOBS)), "Missing or duplicate job.")
    check([job["fixture"] for job in jobs] == work(record["round"]), "Workload changed.")
    check({job["route"] for job in jobs} == set(range(copies)), "Missing or invalid route.")
    times = []
    for job in jobs:
        check(job["answer"] == expected[job["fixture"]], "Changed answer or scores.")
        check(type(job["completed_ns"]) is int and job["completed_ns"] > 0, "Invalid duration.")
        times.append(job["completed_ns"] / 1e9)
    return times


def summarize(report):
    expected = reference()
    check(report["physical_hosts"] == 1 and report["reference"] == ARCHIVE_DIGEST
          and report["model"] == compare.MODEL and report["libraries"] == compare.LIBRARIES,
          "Wrong reference, host count or runtime.")
    runs = report["runs"]
    schedule = [(r, name) for r in range(ROUNDS) for name in order(r)]
    check([(run["round"], run["layout"]) for run in runs] == schedule,
          "Incomplete or reordered experiment.")
    result = {}
    for name in LAYOUTS:
        trials = [run for run in runs if run["layout"] == name]
        batches = [checked_times(run, expected) for run in trials]
        latencies = sorted(value for batch in batches for value in batch)
        # Each batch starts at zero. Throughput uses wall time until the last
        # answer, not the sum of overlapping request or worker durations.
        seconds = sum(max(batch) for batch in batches)
        result[name] = {
            "accepted": len(latencies),
            "median_batch_seconds": round(statistics.median(map(max, batches)), 4),
            "p95_request_seconds": round(latencies[math.ceil(0.95 * len(latencies))-1], 4),
            "tokens_per_second": round(len(latencies) * compare.STEPS / seconds, 4),
            "max_worker_kib": max(peak for run in trials for route in run["peaks_kib"]
                                  for peak in route),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path)
    for name in ("runtime", "worker", "report"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    if args.verify:
        print(json.dumps(summarize(json.loads(args.verify.read_bytes())), indent=2))
        return
    if not all((args.runtime, args.worker, args.report)):
        parser.error("Supply --runtime, --worker and a new --report path, or --verify.")
    from gguf import GGUFReader
    check(not args.report.exists(), "Choose a new report path.")
    check("avx2" in Path("/proc/cpuinfo").read_text(), "Requires a Haswell-compatible host.")
    expected = reference()
    model = args.runtime / "models/blobs" / ("sha256-" + compare.MODEL)
    check(compare.digest(model) == compare.MODEL, "Unrecognized model.")
    for library, pin in compare.LIBRARIES.items():
        check(compare.digest(args.runtime / "lib/ollama" / library) == pin, "Runtime mismatch.")
    tensors = {t.name: t for t in GGUFReader(model).tensors}
    report = dict(physical_hosts=1, reference=ARCHIVE_DIGEST, model=compare.MODEL,
                  libraries=compare.LIBRARIES, worker=compare.digest(args.worker), runs=[])
    for number in range(ROUNDS):
        for name in order(number):
            trial = run_layout(args, model, tensors, name, number)
            times = checked_times(trial, expected)
            print(number+1, name, "accepted", len(times), "seconds", round(max(times), 4), flush=True)
            report["runs"].append(trial)
    summary = summarize(report)
    with args.report.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
