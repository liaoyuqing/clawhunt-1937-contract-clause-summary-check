"""AC3：没有对应条款的夹具输出「未识别到相关条款」并标记 not_found。"""

from __future__ import annotations

import pytest

from contract_summary.generator import ClauseSummaryService
from contract_summary.llm import MockLLMClient
from contract_summary.models import NOT_FOUND_TEXT, Contract, SummaryKind


@pytest.mark.parametrize("contract_id,kind", [
    ("C-008", SummaryKind.RENEWAL),
    ("C-008", SummaryKind.BREACH),
    ("C-005", SummaryKind.RENEWAL),
    ("C-006", SummaryKind.RENEWAL),
    ("C-009", SummaryKind.BREACH),
    ("C-003", SummaryKind.BREACH),
])
def test_ac3_missing_clause_returns_not_found(
    contracts: dict[str, Contract],
    contract_id: str,
    kind: SummaryKind,
) -> None:
    client = MockLLMClient({})
    result = ClauseSummaryService(client).summarize(contracts[contract_id], kind)

    assert result.status == "not_found"
    assert result.text == NOT_FOUND_TEXT
    assert result.issue_codes == ["not_found"]
    assert result.segments == []
    assert result.flagged is False
    assert result.review_status == "pending_review"
    assert client.call_count == 0, "找不到条款时不得调用模型编造摘要"


def test_ac3_not_found_text_is_exact() -> None:
    assert NOT_FOUND_TEXT == "未识别到相关条款"


def test_ac3_contract_with_only_confidentiality_clauses(contracts: dict[str, Contract]) -> None:
    contract = contracts["C-008"]
    service = ClauseSummaryService(MockLLMClient({}))
    for kind in SummaryKind:
        result = service.summarize(contract, kind)
        assert result.status == "not_found"
        assert result.length == len(NOT_FOUND_TEXT)
