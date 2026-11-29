"""AC1：摘要中出现原文没有的天数 / 比例 / 金额时，该段标记 number_not_in_source。"""

from __future__ import annotations

from contract_summary.generator import ClauseSummaryService
from contract_summary.llm import MockLLMClient
from contract_summary.models import Contract, SummaryKind


def _service(text: str) -> ClauseSummaryService:
    return ClauseSummaryService(MockLLMClient({"C-001:breach": [text]}))


def _segments(result):
    return {segment.label: segment for segment in result.segments}


def test_ac1_day_count_not_in_source_flags_segment(contracts: dict[str, Contract]) -> None:
    contract = contracts["C-001"]
    summary = "触发条件：任一方违反合同约定[第十八条]；通知期限：提前九十日书面通知[第十八条]；后果：按年度费用20%支付违约金[第十八条]。"
    result = _service(summary).summarize(contract, SummaryKind.BREACH)

    assert result.status == "ok"
    assert result.flagged is True
    flagged = _segments(result)["通知期限"]
    assert flagged.flagged is True
    assert flagged.color == "red"
    assert "number_not_in_source" in flagged.issue_codes
    assert "九十日" in flagged.offending_tokens
    assert "number_not_in_source" in result.issue_codes

    untouched = _segments(result)
    assert untouched["触发条件"].flagged is False
    assert untouched["后果"].flagged is False


def test_ac1_computed_ratio_not_in_source_flags_segment(contracts: dict[str, Contract]) -> None:
    contract = contracts["C-001"]
    summary = "触发条件：任一方违反合同约定[第十八条]；通知期限：未约定[第十八条]；后果：按年度费用19%支付违约金[第十八条]。"
    result = _service(summary).summarize(contract, SummaryKind.BREACH)

    assert result.status == "ok"
    flagged = _segments(result)["后果"]
    assert flagged.flagged is True
    assert "19%" in flagged.offending_tokens
    assert "number_not_in_source" in flagged.issue_codes


def test_ac1_verbatim_numbers_are_not_flagged(contracts: dict[str, Contract], mock_summaries: dict[str, str]) -> None:
    contract = contracts["C-001"]
    result = ClauseSummaryService(MockLLMClient({"C-001:breach": [mock_summaries["C-001:breach"]]})).summarize(
        contract, SummaryKind.BREACH
    )

    assert result.status == "ok"
    assert result.flagged is False
    assert result.issue_codes == []


def test_ac1_multiple_offending_numbers_reported(contracts: dict[str, Contract]) -> None:
    contract = contracts["C-012"]
    summary = "触发条件：因乙方原因导致甲方损失[第二十三条]；通知期限：十五日内付清[第二十三条]；后果：赔偿人民币60000元[第二十三条]。"
    result = ClauseSummaryService(MockLLMClient({"C-012:breach": [summary]})).summarize(
        contract, SummaryKind.BREACH
    )

    assert result.status == "ok"
    flagged = _segments(result)["通知期限"]
    assert "十五日" in flagged.offending_tokens
    assert _segments(result)["后果"].flagged is True
    assert "60000元" in _segments(result)["后果"].offending_tokens
