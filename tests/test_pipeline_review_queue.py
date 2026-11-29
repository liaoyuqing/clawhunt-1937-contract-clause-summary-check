"""端到端流程：12 份夹具 × 两类摘要 → 复核队列 → 复核通过后才可发送。"""

from __future__ import annotations

import pytest

from contract_summary.generator import ClauseSummaryService
from contract_summary.llm import MockLLMClient
from contract_summary.models import SEGMENT_LABELS, Contract, SummaryKind
from contract_summary.prompts import PROMPT_VERSION
from contract_summary.review_queue import DirectDispatchForbidden, ReviewQueue


def test_pipeline_all_fixtures(
    contracts: dict[str, Contract],
    mock_summaries: dict[str, str],
) -> None:
    client = MockLLMClient(mock_summaries)
    service = ClauseSummaryService(client)
    queue = ReviewQueue()

    counts = {"ok": 0, "not_found": 0, "rejected": 0}
    for contract_id in sorted(contracts):
        for kind in SummaryKind:
            result = service.summarize(contracts[contract_id], kind)
            counts[result.status] += 1
            assert result.prompt_version == PROMPT_VERSION

            if result.status == "ok":
                assert [segment.label for segment in result.segments] == list(SEGMENT_LABELS)
                assert result.flagged is False
                assert all(segment.citations for segment in result.segments)

            item = queue.enqueue(result)
            assert item.status == "pending_review"
            assert result.review_item_id == item.item_id
            assert result.review_status == "pending_review"

            with pytest.raises(DirectDispatchForbidden):
                queue.dispatch(item.item_id)

            queue.approve(item.item_id, reviewer="reviewer-a")
            assert item.status == "approved"
            dispatched = queue.dispatch(item.item_id)
            assert dispatched.dispatched is True

    assert counts == {"ok": 18, "not_found": 6, "rejected": 0}
    assert len(queue.pending()) == 0


def test_pipeline_rejected_summary_stays_out_of_queue(
    contracts: dict[str, Contract],
) -> None:
    bad = "触发条件：任一方违反合同约定[第九十九条]；通知期限：未约定[第九十九条]；后果：按年度费用20%支付违约金[第九十九条]。"
    client = MockLLMClient({"C-001:breach": [bad, bad]})
    result = ClauseSummaryService(client).summarize(contracts["C-001"], SummaryKind.BREACH)

    assert result.status == "rejected"
    with pytest.raises(ValueError):
        ReviewQueue().enqueue(result)


def test_pipeline_prompt_carries_version_and_rules(
    contracts: dict[str, Contract],
    mock_summaries: dict[str, str],
) -> None:
    client = MockLLMClient({"C-001:renewal": [mock_summaries["C-001:renewal"]]})
    ClauseSummaryService(client).summarize(contracts["C-001"], SummaryKind.RENEWAL)

    prompt = client.calls[0].prompt
    assert PROMPT_VERSION in prompt
    assert "触发条件" in prompt and "通知期限" in prompt and "后果" in prompt
    assert "120 字" in prompt
    assert "[第X条]" in prompt
    assert "不得编造" in prompt
    assert "第十条" in prompt


def test_pipeline_review_queue_rejects_empty_reviewer(
    contracts: dict[str, Contract],
    mock_summaries: dict[str, str],
) -> None:
    client = MockLLMClient({"C-001:renewal": [mock_summaries["C-001:renewal"]]})
    result = ClauseSummaryService(client).summarize(contracts["C-001"], SummaryKind.RENEWAL)
    item = ReviewQueue().enqueue(result)

    with pytest.raises(ValueError):
        ReviewQueue().approve(item.item_id, reviewer="  ")


def test_pipeline_result_serialization(
    contracts: dict[str, Contract],
    mock_summaries: dict[str, str],
) -> None:
    client = MockLLMClient({"C-001:renewal": [mock_summaries["C-001:renewal"]]})
    result = ClauseSummaryService(client).summarize(contracts["C-001"], SummaryKind.RENEWAL)
    payload = result.as_dict()

    assert payload["field"] == "renewal_clause_summary"
    assert payload["status"] == "ok"
    assert payload["length"] == len(payload["text"]) <= 120
    assert len(payload["segments"]) == 3
    assert payload["segments"][0]["color"] == "black"
