"""协议无关的请求处理层：只吃 dict、只吐 (状态码, dict)。

把业务语义放在这里，HTTP 框架（FastAPI / 其他）只做一层薄封装，
因此默认测试不依赖任何第三方 Web 包。
"""

from __future__ import annotations

from typing import Any

from .generator import ClauseSummaryService
from .models import SEGMENT_LABELS, Clause, Contract, SummaryKind
from .review_queue import ReviewQueue


def contract_from_payload(payload: dict[str, Any]) -> Contract:
    """把请求体里的合同字段转成领域对象。"""
    clauses = payload.get("clauses") or []
    if not isinstance(clauses, list):
        raise ValueError("clauses 必须是数组")
    return Contract(
        contract_id=str(payload["contract_id"]),
        title=str(payload.get("title", "")),
        clauses=tuple(
            Clause(
                number=str(item["number"]),
                title=str(item.get("title", "")),
                text=str(item["text"]),
            )
            for item in clauses
        ),
    )


def parse_kind(value: str) -> SummaryKind:
    try:
        return SummaryKind(value)
    except ValueError as exc:
        raise ValueError("kind 只能是 renewal 或 breach") from exc


class SummaryHandlers:
    """一组无框架依赖的请求处理器。"""

    def __init__(self, service: ClauseSummaryService, queue: ReviewQueue | None = None) -> None:
        self._service = service
        self.queue = queue or ReviewQueue()

    def health(self) -> tuple[int, dict[str, Any]]:
        return 200, {
            "status": "ok",
            "prompt_version": self._service.prompt_version,
            "segments": list(SEGMENT_LABELS),
        }

    def summarize(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """入参 {"contract": {...}, "kind": "renewal", "enqueue_review": true}。"""
        try:
            contract = contract_from_payload(payload.get("contract") or {})
            kind = parse_kind(str(payload.get("kind", "")))
        except (KeyError, ValueError) as exc:
            return 422, {"error": "invalid_payload", "detail": str(exc)}

        result = self._service.summarize(contract, kind)
        if result.status == "rejected":
            return 422, result.as_dict()
        if payload.get("enqueue_review", True):
            self.queue.enqueue(result)
        return 200, result.as_dict()

    def pending_reviews(self) -> tuple[int, list[dict[str, Any]]]:
        return 200, [item.as_dict() for item in self.queue.pending()]

