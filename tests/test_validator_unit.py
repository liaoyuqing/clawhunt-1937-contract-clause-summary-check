"""校验函数的单元测试：数字抽取、引用抽取、结构校验。"""

from __future__ import annotations

from contract_summary.models import Clause, Contract
from contract_summary.validator import (
    check_contract_summary,
    extract_citations,
    extract_numbers,
    normalize,
    parse_segments,
)


def _contract() -> Contract:
    return Contract(
        contract_id="C-100",
        title="测试合同",
        clauses=(
            Clause(number="第十条", title="续约", text="届满前九十日书面通知，自动续约一年。"),
            Clause(number="第十八条", title="违约责任", text="按年度费用20%支付违约金，逾期一日按0.05%计息。"),
        ),
    )


def test_normalize_converts_fullwidth() -> None:
    assert normalize("９０％") == "90%"
    assert normalize(" 1 2 3 ") == "123"
    assert normalize("，") == ","


def test_extract_citations_ignores_business_numbers() -> None:
    text = "提前六十日通知[第十条]；按20%支付[第十八条]。"
    assert extract_citations(text) == ["第十条", "第十八条"]


def test_extract_numbers_skips_citation_digits() -> None:
    assert extract_numbers("提前六十日[第十条]") == ["六十日"]
    assert extract_numbers("按年度费用20%支付[第十八条]") == ["20%"]
    assert extract_numbers("逾期一日按0.05%计息") == ["一日", "0.05%"]
    assert extract_numbers("赔偿人民币50000元") == ["50000元"]
    assert extract_numbers("支付百分之二十的违约金") == ["百分之二十"]


def test_parse_segments_returns_three_labels() -> None:
    text = "触发条件：甲[第十条]；通知期限：乙[第十条]；后果：丙[第十条]。"
    parsed = parse_segments(text)
    assert [label for label, _ in parsed] == ["触发条件", "通知期限", "后果"]


def test_check_flags_missing_citation() -> None:
    text = "触发条件：届满前九十日；通知期限：未约定[第十条]；后果：自动续约一年[第十条]。"
    check = check_contract_summary(text, _contract(), max_chars=120)
    assert "citation_missing" in check.issue_codes
    assert check.blocked is True


def test_check_flags_unknown_clause_number() -> None:
    text = "触发条件：届满前九十日[第九十九条]；通知期限：未约定[第十条]；后果：自动续约一年[第十条]。"
    check = check_contract_summary(text, _contract(), max_chars=120)
    assert "clause_reference_not_found" in check.issue_codes
    assert check.blocked is True
    assert "[第九十九条]" in check.segments[0].offending_tokens


def test_check_flags_structure_and_length() -> None:
    text = "触发条件：届满前九十日[第十条]；后果：自动续约一年[第十条]。"
    check = check_contract_summary(text, _contract(), max_chars=120)
    assert "segment_structure_invalid" in check.issue_codes
    assert check.blocked is True

    long_text = "触发条件：" + "甲" * 120 + "[第十条]；通知期限：未约定[第十条]；后果：自动续约一年[第十条]。"
    long_check = check_contract_summary(long_text, _contract(), max_chars=120)
    assert "summary_too_long" in long_check.issue_codes


def test_check_not_found_text_is_not_blocking() -> None:
    check = check_contract_summary("未识别到相关条款", _contract(), max_chars=120)
    assert check.issue_codes == ["not_found"]
    assert check.blocked is False
