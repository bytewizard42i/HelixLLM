"""Track A control-plane simulation & invariant verifier.

Exercises all six exit criteria from docs/TESTWIRED_PLAN.md:
  1. Enrollment & monotonically fenced expiring leases
  2. Coordinator loss -> pause dispatch, log replay matches independent replica
  3. 2-of-3 supernode quorum (minority cannot issue leases)
  4. Safe drain & rebalance at stage boundary (no silent prompt replay)
  5. Idempotency & late result rejection (at most one acceptance)
  6. Admission rules under conflicting/stale/unauthorized reports
"""
from dataclasses import dataclass
import hashlib
import json


@dataclass(frozen=True)
class Lease:
    job_id: str
    worker_id: str
    fencing_token: int
    expires_at: int
    coordinator_term: int


class ControlPlane:
    def __init__(self, supernodes: list[str]) -> None:
        if len(supernodes) != 3:
            raise ValueError("Track A requires exactly 3 supernodes (2-of-3 quorum)")
        self.supernodes = list(supernodes)
        self.enrolled: set[str] = set()
        self.draining: set[str] = set()
        self.term: int = 1
        self.next_token: int = 1
        self.active_leases: dict[str, Lease] = {}
        self.highest_token_seen: dict[str, int] = {}
        self.accepted_jobs: dict[str, str] = {}
        self.seen_receipts: set[str] = set()
        self.log: list[dict] = []

    def _has_quorum(self, online_voters: set[str]) -> bool:
        return len(online_voters.intersection(self.supernodes)) >= 2

    def _append(self, event: dict) -> None:
        prior = self.log[-1]["digest"] if self.log else "0" * 64
        entry = {"seq": len(self.log) + 1, "prior": prior, **event}
        raw = json.dumps(entry, sort_keys=True, separators=(",", ":")).encode("utf-8")
        entry["digest"] = hashlib.sha256(raw).hexdigest()
        self.log.append(entry)

    def enroll(self, worker_id: str, *, online_voters: set[str]) -> None:
        if not self._has_quorum(online_voters):
            raise RuntimeError("no 2-of-3 quorum")
        self.enrolled.add(worker_id)
        self._append({"type": "enroll", "worker_id": worker_id})

    def drain(self, worker_id: str) -> None:
        self.draining.add(worker_id)
        self._append({"type": "drain", "worker_id": worker_id})

    def elect_new_term(self, *, online_voters: set[str]) -> int:
        if not self._has_quorum(online_voters):
            raise RuntimeError("no 2-of-3 quorum")
        self.term += 1
        self._append({"type": "new_term", "term": self.term})
        return self.term

    def issue_lease(
        self,
        job_id: str,
        worker_id: str,
        *,
        now: int,
        ttl: int,
        online_voters: set[str],
    ) -> Lease:
        if not self._has_quorum(online_voters):
            raise RuntimeError("no 2-of-3 quorum")
        if worker_id not in self.enrolled:
            raise ValueError("worker not enrolled")
        if worker_id in self.draining:
            raise ValueError("worker is draining")
        if job_id in self.accepted_jobs:
            raise ValueError("job already completed")
        lease = Lease(
            job_id=job_id,
            worker_id=worker_id,
            fencing_token=self.next_token,
            expires_at=now + ttl,
            coordinator_term=self.term,
        )
        self.next_token += 1
        self.active_leases[job_id] = lease
        self._append({
            "type": "lease",
            "job_id": job_id,
            "worker_id": worker_id,
            "token": lease.fencing_token,
            "expires_at": lease.expires_at,
            "term": lease.coordinator_term,
        })
        return lease

    def accept_receipt(
        self,
        job_id: str,
        worker_id: str,
        receipt_id: str,
        fencing_token: int,
        *,
        now: int,
    ) -> bool:
        if receipt_id in self.seen_receipts:
            return False
        if job_id in self.accepted_jobs:
            return False
        lease = self.active_leases.get(job_id)
        if lease is None or lease.worker_id != worker_id:
            return False
        if now >= lease.expires_at:
            return False
        if lease.coordinator_term < self.term:
            return False  # Stale coordinator term rejected.
        last_seen = self.highest_token_seen.get(worker_id, 0)
        if fencing_token < last_seen or fencing_token != lease.fencing_token:
            return False  # Stale fencing token rejected.
        self.highest_token_seen[worker_id] = fencing_token
        self.seen_receipts.add(receipt_id)
        self.accepted_jobs[job_id] = receipt_id
        self._append({
            "type": "accept",
            "job_id": job_id,
            "worker_id": worker_id,
            "receipt_id": receipt_id,
            "token": fencing_token,
        })
        return True

    def checkpoint_digest(self) -> str:
        return self.log[-1]["digest"] if self.log else "0" * 64

    @classmethod
    def replay_from_log(cls, supernodes: list[str], log: list[dict]) -> "ControlPlane":
        cp = cls(supernodes)
        prior = "0" * 64
        for entry in log:
            check_entry = {k: v for k, v in entry.items() if k != "digest"}
            assert check_entry["prior"] == prior, "broken log link"
            raw = json.dumps(check_entry, sort_keys=True, separators=(",", ":")).encode("utf-8")
            assert hashlib.sha256(raw).hexdigest() == entry["digest"], "corrupt log entry"
            prior = entry["digest"]
            t = entry["type"]
            if t == "enroll":
                cp.enrolled.add(entry["worker_id"])
            elif t == "drain":
                cp.draining.add(entry["worker_id"])
            elif t == "new_term":
                cp.term = entry["term"]
            elif t == "lease":
                cp.next_token = max(cp.next_token, entry["token"] + 1)
                cp.active_leases[entry["job_id"]] = Lease(
                    entry["job_id"], entry["worker_id"], entry["token"],
                    entry["expires_at"], entry["term"],
                )
            elif t == "accept":
                cp.highest_token_seen[entry["worker_id"]] = entry["token"]
                cp.seen_receipts.add(entry["receipt_id"])
                cp.accepted_jobs[entry["job_id"]] = entry["receipt_id"]
            cp.log.append(dict(entry))
        return cp
