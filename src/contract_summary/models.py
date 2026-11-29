"""领域模型：合同、条款、摘要结果。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class SummaryKind(str, Enum):
    """摘要类型：续约条款 / 违约条款。"""

    RENEWAL = "renewal"
    BREACH = "breach"

    @property
    def label_zh(self) -> str:
        return "续约" if self is SummaryKind.RENEWAL else "违约"

    @property
    def field_name(self) -> str:
        return "renewal_clause_summary" if self is SummaryKind.RENEWAL else "breach_clause_summary"


SEGMENT_LABELS: tuple[str, ...] = ("触发条件", "通知期限", "后果")
NOT_FOUND_TEXT = "未识别到相关条款"

#: 单份摘要的硬上限（含标点与条款引用）。
MAX_SUMMARY_CHARS = 120

#: 每类摘要最多挑选的候选条款数。
MAX_CANDIDATE_CLAUSES = 3


@dataclass(frozen=True)
class Clause:
    """一条合同条款。"""

    number: str
    title: str
    text: str

    def as_dict(self) -> dict[str, str]:
        return {"number": self.number, "title": self.title, "text": self.text}


@dataclass(frozen=True)
class Contract:
    """一份虚构合同的全部条款。"""

    contract_id: str
    title: str
    clauses: tuple[Clause, ...]

    def clause_map(self) -> dict[str, str]:
        return {clause.number: clause.text for clause in self.clauses}

    def clause_numbers(self) -> set[str]:
        return {clause.number for clause in self.clauses}


@dataclass
class SegmentResult:
    """单个摘要段的校验结果。"""

    label: str
    text: str
    citations: list[str] = field(default_factory=list)
    flagged: bool = False
    color: str = "black"
    issue_codes: list[str] = field(default_factory=list)
    offending_tokens: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "text": self.text,
            "citations": list(self.citations),
            "flagged": self.flagged,
            "color": self.color,
            "issue_codes": list(self.issue_codes),
            "offending_tokens": list(self.offending_tokens),
        }


@dataclass
class SummaryResult:
    """一份条款摘要的最终结果。"""

    contract_id: str
    kind: SummaryKind
    status: str  # ok | not_found | rejected
    text: str
    prompt_version: str
    attempts: int = 0
    segments: list[SegmentResult] = field(default_factory=list)
    issue_codes: list[str] = field(default_factory=list)
    review_status: str = "pending_review"
    review_item_id: str | None = None

    @property
    def length(self) -> int:
        return len(self.text)

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    @property
    def flagged(self) -> bool:
        return any(segment.flagged for segment in self.segments)

    def as_dict(self) -> dict[str, Any]:
        return {
            "contract_id": self.contract_id,
            "kind": self.kind.value,
            "field": self.kind.field_name,
            "status": self.status,
            "text": self.text,
            "length": self.length,
            "prompt_version": self.prompt_version,
            "attempts": self.attempts,
            "issue_codes": list(self.issue_codes),
            "flagged": self.flagged,
            "review_status": self.review_status,
            "review_item_id": self.review_item_id,
            "segments": [segment.as_dict() for segment in self.segments],
        }
