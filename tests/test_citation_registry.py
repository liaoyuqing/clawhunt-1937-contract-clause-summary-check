"""条款序号核验：引用里的数字不走「条款正文子串」这条路，必须单独核验。"""

from __future__ import annotations

from contract_summary.models import Clause, Contract
from contract_summary.validator import (
    check_contract_summary,
    extract_numbers,
    verify_citation_numbers,
)


def _contract() -> Contract:
    return Contract(
        contract_id="C-200",
        title="序号核验用虚构合同",
        clauses=(
            Clause(number="第十条", title="续约", text="届满前九十日书面通知，自动续约一年。"),
            Clause(number="第十八条", title="违约责任", text="按年度费用20%支付违约金。"),
        ),
    )


def test_citation_number_not_swallowed_as_business_number() -> None:
    """[第十条] 里的「十」不进业务数字集合。"""
    assert extract_numbers("提前九十日通知[第十条]") == ["九十日"]
    assert extract_numbers("按20%支付[第十八条]") == ["20%"]


def test_citation_numbers_are_verified_against_registry() -> None:
    text = "提前六十日通知[第十条]；按20%支付[第十八条]。"
    existing, unknown = verify_citation_numbers(text, _contract())
    assert existing == ["第十条", "第十八条"]
    assert unknown == []


def test_citation_number_absent_from_registry_is_unknown() -> None:
    """「第十五条」在正文里找不到、在编号登记簿里也没有，必须判为不存在。"""
    text = "提前六十日通知[第十五条]。"
    existing, unknown = verify_citation_numbers(text, _contract())
    assert existing == []
    assert unknown == ["第十五条"]


def test_citation_number_close_to_existing_is_still_rejected() -> None:
    """只差一位的编号（第十六条 vs 第十八条）不得放行。"""
    text = "按20%支付[第十六条]。"
    existing, unknown = verify_citation_numbers(text, _contract())
    assert existing == []
    assert unknown == ["第十六条"]


def test_summary_with_wrong_clause_number_is_blocked() -> None:
    text = "触发条件：届满前九十日[第十条]；通知期限：未约定[第十条]；后果：自动续约一年[第十六条]。"
    check = check_contract_summary(text, _contract(), max_chars=120)
    assert "clause_reference_not_found" in check.issue_codes
    assert check.blocked is True
    assert "[第十六条]" in check.segments[-1].offending_tokens


def test_all_cited_numbers_are_covered_by_one_of_two_checks() -> None:
    """正文里出现的每个数字要么是业务数字、要么是条款序号，没有第三类。"""
    text = "触发条件：届满前九十日[第十条]；通知期限：未约定[第十条]；后果：自动续约一年[第十条]。"
    business = extract_numbers(text)
    existing, unknown = verify_citation_numbers(text, _contract())
    assert business == ["九十日", "一年"]
    assert existing == ["第十条"]
    assert unknown == []
    check = check_contract_summary(text, _contract(), max_chars=120)
    assert check.blocked is False

