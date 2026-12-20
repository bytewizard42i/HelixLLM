"""Offline policy examples for Ember V_1. No network, credentials or consensus engine."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Offer:
    worker: str
    model: str
    ranges: tuple[tuple[int, int], ...]
    age_seconds: float
    free_mib: int  # Available after active leases and host safety reserves.
    queue_ms: float
    compute_ms: float
    transfer_ms: float  # Include measured link time to adjacent stages.
    load_ms: float
    authorized: bool = False
    proof_clear: bool = False
    draining: bool = False

    def score(self):
        return self.queue_ms + self.compute_ms + self.transfer_ms + self.load_ms


@dataclass(frozen=True)
class Request:
    model: str
    begin: int
    end: int
    working_mib: int
    remaining_ms: float


def eligible(offer, request):
    # A worker must reserve memory for weights, cache, workspace and transport.
    values = (offer.queue_ms, offer.compute_ms, offer.transfer_ms,
              offer.load_ms, offer.age_seconds, offer.free_mib)
    return (
        bool(offer.worker) and offer.authorized is True and offer.proof_clear is True
        and offer.draining is False and offer.model == request.model
        and (request.begin, request.end) in offer.ranges
        and all(isfinite(n) and n >= 0 for n in values)
        and offer.compute_ms > 0 and offer.age_seconds < 15
        and offer.free_mib >= request.working_mib
        and offer.score() <= request.remaining_ms
    )


def choose(offers, request, *, quorum_confirmed=False, preferred=None, wins=0):
    """Suggest a worker for NEW work only. A committed lease is still required.

    wins counts consecutive fresh observations of the same challenger and route.
    The caller must reset it on leadership, topology or candidate changes.
    """
    if quorum_confirmed is not True:
        return None
    if not (request.model and 0 <= request.begin < request.end <= 36
            and 0 < request.working_mib < float("inf")
            and 0 < request.remaining_ms < float("inf")):
        raise ValueError("Invalid model, range, memory or deadline.")
    offers = list(offers)
    if len({item.worker for item in offers}) != len(offers):
        raise ValueError("Conflicting worker reports.")
    candidates = {item.worker: item for item in offers if eligible(item, request)}
    if not candidates:
        return None
    best = min(candidates.values(), key=lambda item: (item.score(), item.worker))
    incumbent = candidates.get(preferred)
    if incumbent and (wins < 3 or best.score() > incumbent.score() * 0.85):
        return incumbent.worker
    return best.worker


@dataclass(frozen=True)
class Confirmation:
    chain: str
    network: str
    commitment: str
    transaction: str
    confirmed: bool
    rolled_back: bool = False


def paired_status(expected, observations):
    """Consume normalized observations from two *future* independent readers.

    These fixtures cannot establish chain inclusion. Each reader must authenticate
    network, transaction, finality, publisher and contract success before reporting.
    """
    if not expected or len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
        raise ValueError("Expected a lower-case commitment digest.")
    records = list(observations)
    if any(r.chain not in ("midnight", "cardano") or r.network != "preprod" for r in records):
        return "REJECTED"
    if (len({r.chain for r in records}) != len(records)
            or any(r.rolled_back or r.commitment != expected for r in records)):
        return "RECONCILE"
    if len(records) != 2 or any(not r.transaction or r.confirmed is not True for r in records):
        return "PENDING"
    return "MATCHED"
