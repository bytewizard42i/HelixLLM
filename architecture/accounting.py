"""Offline resource accounting and user-funded budget split (ADR-008 / ADR-012).

Enforces the one-billable-answer rule using exact integer arithmetic:
  - One user-approved budget covers compute, memory, bandwidth, coordination,
    and auditing for ONE accepted answer.
  - Twelve workers contributing stages to one answer share that single fee;
    failed attempts and duplicate receipts never charge the user twice.
  - Unspent budget is always refunded so: sum(payouts) + refund == budget_units.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Contribution:
    worker_id: str
    role: str  # "worker", "coordinator", "auditor"
    weight: int  # Measured non-negative contribution units (integer).
    receipt_id: str


@dataclass(frozen=True)
class Settlement:
    job_id: str
    budget_units: int
    charged_units: int
    refund_units: int
    payouts: dict[str, int]


class AccountingLedger:
    def __init__(self) -> None:
        self._settled_jobs: dict[str, Settlement] = {}
        self._seen_receipts: set[str] = set()

    def settle(
        self,
        job_id: str,
        budget_units: int,
        price_units: int,
        contributions: list[Contribution],
        *,
        answer_accepted: bool,
    ) -> Settlement:
        if not job_id or not job_id.strip():
            raise ValueError("job_id must be non-empty")
        if type(budget_units) is not int or budget_units < 0:
            raise ValueError("budget_units must be a non-negative integer")
        if type(price_units) is not int or price_units < 0:
            raise ValueError("price_units must be a non-negative integer")
        if job_id in self._settled_jobs:
            raise ValueError(f"job already settled: {job_id}")
        if price_units > budget_units:
            raise ValueError(f"price {price_units} exceeds approved budget {budget_units}")

        if not answer_accepted:
            settlement = Settlement(
                job_id=job_id,
                budget_units=budget_units,
                charged_units=0,
                refund_units=budget_units,
                payouts={},
            )
            self._settled_jobs[job_id] = settlement
            return settlement

        if not contributions:
            raise ValueError("accepted answer requires at least one contribution")

        batch_receipts: set[str] = set()
        for item in contributions:
            if not item.worker_id or not item.receipt_id:
                raise ValueError("contribution missing worker_id or receipt_id")
            if item.role not in ("worker", "coordinator", "auditor"):
                raise ValueError(f"invalid role: {item.role}")
            if type(item.weight) is not int or item.weight <= 0:
                raise ValueError("contribution weight must be a positive integer")
            if item.receipt_id in self._seen_receipts or item.receipt_id in batch_receipts:
                raise ValueError(f"duplicate receipt: {item.receipt_id}")
            batch_receipts.add(item.receipt_id)

        total_weight = sum(item.weight for item in contributions)
        payouts: dict[str, int] = {}
        distributed = 0
        # Deterministic proportional split; any rounding remainder goes to the first
        # contributor in sorted (worker_id, receipt_id) order so zero units vanish.
        ordered = sorted(contributions, key=lambda c: (c.worker_id, c.receipt_id))
        for item in ordered:
            share = (price_units * item.weight) // total_weight
            payouts[item.worker_id] = payouts.get(item.worker_id, 0) + share
            distributed += share
        remainder = price_units - distributed
        if remainder:
            first_worker = ordered[0].worker_id
            payouts[first_worker] = payouts.get(first_worker, 0) + remainder

        refund = budget_units - price_units
        assert sum(payouts.values()) + refund == budget_units

        self._seen_receipts.update(batch_receipts)
        settlement = Settlement(
            job_id=job_id,
            budget_units=budget_units,
            charged_units=price_units,
            refund_units=refund,
            payouts=payouts,
        )
        self._settled_jobs[job_id] = settlement
        return settlement
