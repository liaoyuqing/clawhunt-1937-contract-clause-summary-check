"""协议无关的请求处理层测试（默认测试集的一部分，不依赖任何 Web 框架）。"""

from __future__ import annotations

from contract_summary.generator import ClauseSummaryService
from contract_summary.handlers import SummaryHandlers
from contract_summary.llm import MockLLMClient


def _payload(kind: str = "renewal") -> dict:
    return {
        "contract": {
            "contract_id": "C-500",
            "title": "接口测试合同（虚构）",
            "clauses": [
                {"number": "第十条", "title": "续约", "text": "届满前九十日书面通知，自动续约一年。"},
                {"number": "第十八条", "title": "违约责任", "text": "按年度费用20%支付违约金。"},
            ],
        },
        "kind": kind,
    }


def _handlers(mock_summaries: dict[str, str]) -> SummaryHandlers:
    client = MockLLMClient({"C-500:renewal": [mock_summaries["C-001:renewal"]]})
    return SummaryHandlers(ClauseSummaryService(client))


def test_handlers_health(mock_summaries: dict[str, str]) -> None:
    status, body = _handlers(mock_summaries).health()
    assert status == 200
    assert body["status"] == "ok"
    assert body["segments"] == ["触发条件", "通知期限", "后果"]
    assert body["prompt_version"] == "clause-summary.v1"


def test_handlers_summarize_and_enqueue(mock_summaries: dict[str, str]) -> None:
    handlers = _handlers(mock_summaries)
    status, body = handlers.summarize(_payload())
    assert status == 200
    assert body["status"] == "ok"
    assert body["field"] == "renewal_clause_summary"
    assert body["length"] <= 120

    status, pending = handlers.pending_reviews()
    assert status == 200
    assert len(pending) == 1
    assert pending[0]["status"] == "pending_review"


def test_handlers_can_skip_review_queue(mock_summaries: dict[str, str]) -> None:
    handlers = _handlers(mock_summaries)
    payload = _payload()
    payload["enqueue_review"] = False
    status, _ = handlers.summarize(payload)
    assert status == 200
    assert handlers.pending_reviews()[1] == []


def test_handlers_reject_malformed_payload() -> None:
    handlers = SummaryHandlers(ClauseSummaryService(MockLLMClient({})))
    status, body = handlers.summarize({"kind": "renewal"})
    assert status == 422
    assert body["error"] == "invalid_payload"

    status, _ = handlers.summarize({"contract": {"contract_id": "C-1"}, "kind": "unknown"})
    assert status == 422
