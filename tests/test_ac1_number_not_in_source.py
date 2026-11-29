"""AC1：摘要中出现原文没有的天数 / 比例 / 金额时，该段标记 number_not_in_source。

本文件用内联合同，而不是 fixtures 里的 12 份夹具：这样「被引用的条款里到底有没有这个数字」
可以在一屏内自查，不会被其他夹具的用词干扰。
"""

from __future__ import annotations

from contract_summary.generator import ClauseSummaryService
from contract_summary.llm import MockLLMClient
from contract_summary.models import Clause, Contract, SummaryKind


def _contract() -> Contract:
    """违约条款里只有 60日 与 20% 两个数字，全篇不含「九十日」。"""
    return Contract(
        contract_id="C-901",
        title="数字一致性内联合同（虚构）",
        clauses=(
            Clause(
                number="第十条",
                title="服务期限",
                text="本合同服务期限为一年，自签订之日起计算。",
            ),
            Clause(
                number="第十八条",
                title="违约责任",
                text="任何一方违反本合同约定的，应向守约方支付相当于合同年度费用20%的违约金；逾期付款的，每逾期一日按未付金额0.05%支付违约金，逾期超过六十日的，守约方有权解除合同。",
            ),
        ),
    )


def _service(text: str) -> ClauseSummaryService:
    return ClauseSummaryService(MockLLMClient({"C-901:breach": [text]}))


def _segments(result):
    return {segment.label: segment for segment in result.segments}


def test_contract_has_no_ninety_days_anywhere() -> None:
    """先证明前提：整份合同任何条款都不含「九十日」。"""
    contract = _contract()
    joined = "".join(clause.text for clause in contract.clauses)
    assert "六十日" in joined
    assert "九十日" not in joined


def test_ac1_day_count_not_in_source_flags_segment() -> None:
    contract = _contract()
    summary = (
        "触发条件：任一方违反合同约定[第十八条]；通知期限：提前九十日书面通知[第十八条]；"
        "后果：按年度费用20%支付违约金[第十八条]。"
    )
    result = _service(summary).summarize(contract, SummaryKind.BREACH)

    assert result.status == "ok"
    assert result.flagged is True
    flagged = _segments(result)["通知期限"]
    assert flagged.flagged is True
    assert flagged.color == "red"
    assert "number_not_in_source" in flagged.issue_codes
    assert "九十日" in flagged.offending_tokens
    assert "number_not_in_source" in result.issue_codes

    segments = _segments(result)
    assert segments["触发条件"].flagged is False
    assert segments["后果"].flagged is False


def test_ac1_computed_ratio_not_in_source_flags_segment() -> None:
    contract = _contract()
    summary = (
        "触发条件：任一方违反合同约定[第十八条]；通知期限：未约定[第十八条]；"
        "后果：按年度费用19%支付违约金[第十八条]。"
    )
    result = _service(summary).summarize(contract, SummaryKind.BREACH)

    assert result.status == "ok"
    flagged = _segments(result)["后果"]
    assert flagged.flagged is True
    assert "19%" in flagged.offending_tokens
    assert "number_not_in_source" in flagged.issue_codes


def test_ac1_verbatim_numbers_are_not_flagged() -> None:
    contract = _contract()
    summary = (
        "触发条件：任一方违反合同约定[第十八条]；通知期限：逾期超过六十日[第十八条]；"
        "后果：按年度费用20%支付违约金[第十八条]。"
    )
    result = _service(summary).summarize(contract, SummaryKind.BREACH)

    assert result.status == "ok"
    assert result.flagged is False
    assert result.issue_codes == []


def test_ac1_multiple_offending_numbers_reported() -> None:
    contract = _contract()
    summary = (
        "触发条件：任一方违反合同约定[第十八条]；通知期限：十五日内付清[第十八条]；"
        "后果：赔偿人民币80000元[第十八条]。"
    )
    result = _service(summary).summarize(contract, SummaryKind.BREACH)

    assert result.status == "ok"
    segments = _segments(result)
    assert "十五日" in segments["通知期限"].offending_tokens
    assert segments["后果"].flagged is True
    assert "80000元" in segments["后果"].offending_tokens


def test_ac1_flags_still_enter_review_queue() -> None:
    """标红不等于拒收：数字问题只交人工复核，摘要仍入队。"""
    contract = _contract()
    summary = (
        "触发条件：任一方违反合同约定[第十八条]；通知期限：提前九十日书面通知[第十八条]；"
        "后果：按年度费用20%支付违约金[第十八条]。"
    )
    result = _service(summary).summarize(contract, SummaryKind.BREACH)
    assert result.status == "ok"
    assert result.flagged is True
