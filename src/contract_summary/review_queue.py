"""人工复核（复核）队列：摘要只供内部核对，不得直接对外发送。"""

from __future__ import annotations

from dataclasses import dataclass

from .models import SummaryResult
from .store import InMemoryReviewRepository, ReviewRecord, ReviewRepository, SqliteReviewRepository


class DirectDispatchForbidden(RuntimeError):
    """未经人工复核通过就尝试对外发送摘要。"""


@dataclass
class ReviewItem:
    """对外暴露的队列条目视图，底层是一条 :class:`ReviewRecord`。"""

    record: ReviewRecord

    @property
    def item_id(self) -> str:
        return self.record.id

    @property
    def contract_id(self) -> str:
        return self.record.contract_id

    @property
    def kind(self) -> str:
        return self.record.kind

    @property
    def status(self) -> str:
        return self.record.status

    @property
    def reviewer(self) -> str | None:
        return self.record.reviewer

    @property
    def note(self) -> str | None:
        return self.record.note

    @property
    def dispatched(self) -> bool:
        return self.record.dispatched

    @property
    def summary(self) -> dict:
        return self.record.summary

    def as_dict(self) -> dict[str, object]:
        return {
            "item_id": self.record.id,
            "contract_id": self.record.contract_id,
            "kind": self.record.kind,
            "status": self.record.status,
            "reviewer": self.record.reviewer,
            "dispatched": self.record.dispatched,
            "flagged": bool(self.record.summary.get("flagged")),
            "issue_codes": list(self.record.summary.get("issue_codes") or []),
            "created_at": self.record.created_at,
            "updated_at": self.record.updated_at,
        }


class ReviewQueue:
    """复核队列；默认内存仓储，可换成 SQLite 或任何满足协议的仓储。"""

    def __init__(self, repository: ReviewRepository | None = None) -> None:
        self._repo: ReviewRepository = repository or InMemoryReviewRepository()

    @classmethod
    def with_sqlite(cls, path: str) -> "ReviewQueue":
        """用 SQLite 持久化，进程重启后队列仍在。"""
        return cls(SqliteReviewRepository(path))

    def enqueue(self, summary: SummaryResult) -> ReviewItem:
        if summary.status == "rejected":
            raise ValueError("被拒收的摘要不得进入复核队列")
        record = ReviewRecord(summary=summary.as_dict())
        self._repo.save(record)
        summary.review_item_id = record.id
        summary.review_status = "pending_review"
        return ReviewItem(record)

    def get(self, item_id: str) -> ReviewItem:
        record = self._repo.get(item_id)
        if record is None:
            raise KeyError(item_id)
        return ReviewItem(record)

    def pending(self) -> list[ReviewItem]:
        return [ReviewItem(record) for record in self._repo.list_pending()]

    def approve(self, item_id: str, reviewer: str) -> ReviewItem:
        if not reviewer or not reviewer.strip():
            raise ValueError("复核人不能为空")
        record = self._require(item_id)
        record.status = "approved"
        record.reviewer = reviewer.strip()
        self._repo.save(record)
        return ReviewItem(record)

    def reject(self, item_id: str, reviewer: str, note: str) -> ReviewItem:
        record = self._require(item_id)
        record.status = "rejected"
        record.reviewer = reviewer
        record.note = note
        self._repo.save(record)
        return ReviewItem(record)

    def dispatch(self, item_id: str) -> ReviewItem:
        """对外发送；未复核通过时抛 DirectDispatchForbidden。"""
        record = self._require(item_id)
        if record.status != "approved":
            raise DirectDispatchForbidden("摘要在人工复核通过前不得对外发送")
        record.dispatched = True
        self._repo.save(record)
        return ReviewItem(record)

    def _require(self, item_id: str) -> ReviewRecord:
        record = self._repo.get(item_id)
        if record is None:
            raise KeyError(item_id)
        return record
