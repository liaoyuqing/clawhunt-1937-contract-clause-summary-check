"""人工复核（复核）队列：摘要只供内部核对，不得直接对外发送。"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import SummaryResult


class DirectDispatchForbidden(RuntimeError):
    """未经人工复核通过就尝试对外发送摘要。"""


@dataclass
class ReviewItem:
    item_id: str
    contract_id: str
    kind: str
    summary: SummaryResult
    status: str = "pending_review"  # pending_review | approved | rejected
    reviewer: str | None = None
    note: str | None = None
    dispatched: bool = False
    history: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "item_id": self.item_id,
            "contract_id": self.contract_id,
            "kind": self.kind,
            "status": self.status,
            "reviewer": self.reviewer,
            "dispatched": self.dispatched,
            "flagged": self.summary.flagged,
            "issue_codes": list(self.summary.issue_codes),
        }


class ReviewQueue:
    """内存版复核队列；持久化实现替换为 SQLAlchemy 仓储即可。"""

    def __init__(self) -> None:
        self._items: dict[str, ReviewItem] = {}
        self._seq = 0

    def enqueue(self, summary: SummaryResult) -> ReviewItem:
        if summary.status == "rejected":
            raise ValueError("被拒收的摘要不得进入复核队列")
        self._seq += 1
        item = ReviewItem(
            item_id=f"review-{self._seq:04d}",
            contract_id=summary.contract_id,
            kind=summary.kind.value,
            summary=summary,
        )
        item.history.append("enqueued")
        self._items[item.item_id] = item
        summary.review_item_id = item.item_id
        summary.review_status = "pending_review"
        return item

    def get(self, item_id: str) -> ReviewItem:
        return self._items[item_id]

    def pending(self) -> list[ReviewItem]:
        return [item for item in self._items.values() if item.status == "pending_review"]

    def approve(self, item_id: str, reviewer: str) -> ReviewItem:
        if not reviewer or not reviewer.strip():
            raise ValueError("复核人不能为空")
        item = self._items[item_id]
        item.status = "approved"
        item.reviewer = reviewer.strip()
        item.history.append(f"approved:{item.reviewer}")
        item.summary.review_status = "approved"
        return item

    def reject(self, item_id: str, reviewer: str, note: str) -> ReviewItem:
        item = self._items[item_id]
        item.status = "rejected"
        item.reviewer = reviewer
        item.note = note
        item.history.append(f"rejected:{reviewer}")
        item.summary.review_status = "rejected"
        return item

    def dispatch(self, item_id: str) -> ReviewItem:
        """对外发送；未复核通过时抛 DirectDispatchForbidden。"""
        item = self._items[item_id]
        if item.status != "approved":
            raise DirectDispatchForbidden("摘要在人工复核通过前不得对外发送")
        item.dispatched = True
        item.history.append("dispatched")
        return item
