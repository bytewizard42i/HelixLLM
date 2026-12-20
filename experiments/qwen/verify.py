"""Offline verification of the recorded comparison. No wallet or network needed."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median

from compare import LIBRARIES, MODEL, PROMPTS, STEPS, check, compare, partitions

ARCHIVE = Path(__file__).with_name("two-host-report.json")
ARCHIVE_DIGEST = "d0b76a71538ebe2fa5db0920cccfeb936b1da5ef1bd34cdbe38995d47a01a7e7"


def fingerprint(value):
    check(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value), "Bad digest.")


def audit(report):
    check(report["stage"] == "DemoLand" and report["chain"] == "PLANNED",
          "Incorrect evidence labels.")
    check(report["weights"] == MODEL and report["model"] == "qwen3:4b"
          and report["libraries"] == LIBRARIES, "Changed model or runtime.")
    fingerprint(report["worker"])
    shards = report["shards"]
    check([(s["begin"], s["end"]) for s in shards] == partitions(12), "Layer coverage.")
    for shard in shards:
        fingerprint(shard["digest"])
        check(0 < shard["offset"] < shard["offset"] + shard["bytes"] <= 2178204640,
              "Bad tensor range.")
    for left, right in zip(shards, shards[1:]):
        check(left["offset"] + left["bytes"] == right["offset"], "Shard gap or overlap.")
    runs = report["runs"]
    check(set(runs) in ({"single", "local_split"}, {"single", "local_split", "two_hosts"}),
          "Missing comparison.")
    for name, run in runs.items():
        workers = 1 if name == "single" else 12
        check(run["workers"] == workers and len(run["peak_kibibytes"]) == workers
              and all(type(n) is int and n > 0 for n in run["peak_kibibytes"]), "Worker evidence.")
        check(run["hosts"] == (2 if name == "two_hosts" else 1)
              and run["remote_layers"] == ([18, 19, 20] if name == "two_hosts" else []),
              "Host topology.")
        result = compare(runs["single"], run)
        check(all(result.values()), "The scores or token sequences differ.")
        for country, trial in run["trials"].items():
            check(all(type(n) is int and 0 <= n < 151936 for n in trial["tokens"])
                  and trial["tokens"][0] == PROMPTS[country][1], "Incorrect completion.")
            for score in trial["score_digests"]:
                fingerprint(score)
            first, total = trial["first_seconds"], trial["elapsed_seconds"]
            check(0 < first < total and math.isfinite(total), "Timing order.")
            # Wall times store six decimal places. Allow for rounding only.
            check(math.isclose((STEPS-1)/(total-first), trial["decode_tokens_per_second"],
                               rel_tol=0.00002), "Inconsistent generation rate.")
        trials = list(run["trials"].values())
        for metric in ("first_seconds", "decode_tokens_per_second"):
            check(run["median_" + metric] == median(t[metric] for t in trials), "Incorrect median.")
        check(math.isclose(run["end_to_end_tokens_per_second"],
                           STEPS * len(trials) / sum(t["elapsed_seconds"] for t in trials),
                           abs_tol=0.00006), "Incorrect end-to-end rate.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", nargs="?", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    raw = args.report.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if args.report.resolve() == ARCHIVE.resolve():
        check(digest == ARCHIVE_DIGEST, "Recorded bytes changed.")
    report = json.loads(raw)
    audit(report)
    print("Verified internal consistency and comparison for", ", ".join(report["runs"]))
    print("Candidate report fingerprint for a future anchor:", digest)
    print("No chain transaction, hardware attestation or independent timing proof.")


if __name__ == "__main__":
    main()
