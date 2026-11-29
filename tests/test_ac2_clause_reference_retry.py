"""AC2：引用不存在的条款编号时，摘要被拒收并重试。"""

from __future__ import annotations

import pytest

from contract_summary.generator import ClauseSummaryService
from contract_summary.llm import MockLLMClient
from contract_summary.models import Contract, SummaryKind
from contract_summary.prompts import PROMPT_VERSION
from contract_summary.review_queue import ReviewQueue

BAD_REF = "触发条件：任一方违反合同约定[第九十九条]；通知期限：提前六十日书面通知[第十八条]；后果：按年度费用20%支付违约金[第十八条]。"


def test_ac2_retry_then_accept(contracts: dict[str, Contract], mock_summaries: dict[str, str]) -> None:
    good = mock_summaries["C-001:breach"]
    client = MockLLMClient({"C-001:breach": [BAD_REF, good]})
    result = ClauseSummaryService(client).summarize(contracts["C-001"], SummaryKind.BREACH)

    assert result.status == "ok"
    assert result.attempts == 2
    assert client.call_count == 2
    assert [call.attempt for call in client.calls] == [1, 2]
    assert {call.prompt_version for call in client.calls} == {PROMPT_VERSION}
    assert client.calls[1].prompt != client.calls[0].prompt
    assert "clause_reference_not_found" in client.calls[1].prompt
    assert result.flagged is False


def test_ac2_rejected_after_retries_exhausted(contracts: dict[str, Contract]) -> None:
    client = MockLLMClient({"C-001:breach": [BAD_REF, BAD_REF]})
    result = ClauseSummaryService(client).summarize(contracts["C-001"], SummaryKind.BREACH)

    assert result.status == "rejected"
    assert "clause_reference_not_found" in result.issue_codes
    assert result.attempts == 2
    assert client.call_count == 2
    assert result.ok is False


def test_ac2_rejected_summary_cannot_enter_review_queue(contracts: dict[str, Contract]) -> None:
    client = MockLLMClient({"C-001:breach": [BAD_REF, BAD_REF]})
    result = ClauseSummaryService(client).summarize(contracts["C-001"], SummaryKind.BREACH)

    with pytest.raises(ValueError):
        ReviewQueue().enqueue(result)


def test_ac2_existing_citation_is_accepted(contracts: dict[str, Contract], mock_summaries: dict[str, str]) -> None:
    client = MockLLMClient({"C-001:breach": [mock_summaries["C-001:breach"]]})
    result = ClauseSummaryService(client).summarize(contracts["C-001"], SummaryKind.BREACH)

    assert result.status == "ok"
    assert result.attempts == 1
    assert client.call_count == 1
