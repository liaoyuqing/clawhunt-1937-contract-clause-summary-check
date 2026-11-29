"""反向对照：等价写法不得被当成「逐字出现」。"""

from __future__ import annotations

import pytest

from contract_summary.models import Clause, Contract
from contract_summary.validator import check_contract_summary, normalize


def _cn_contract() -> Contract:
    """条款用中文数字写比例与天数，用于检验等价写法是否被放行。"""
    return Contract(
        contract_id="C-300",
        title="等价写法对照用虚构合同",
        clauses=(
            Clause(number="第二十一条", title="违约金", text="违约方应支付年度费用百分之二十的违约金。"),
            Clause(number="第十五条", title="续约", text="届满前九十日未书面提出不续约的，自动续约一年。"),
        ),
    )


@pytest.mark.parametrize(
    "summary_text, expected_token",
    [
        (
            "触发条件：一方违约[第二十一条]；通知期限：未约定[第二十一条]；后果：按年度费用20%支付违约金[第二十一条]。",
            "20%",
        ),
        (
            "触发条件：一方违约[第二十一条]；通知期限：未约定[第二十一条]；后果：按年度费用百分之二十支付违约金[第二十一条]。",
            None,
        ),
    ],
)
def test_percentage_equivalents_are_not_interchangeable(summary_text: str, expected_token: str | None) -> None:
    """20% 与 百分之二十 互为等价写法，但校验只认逐字一致。"""
    check = check_contract_summary(summary_text, _cn_contract(), max_chars=120)
    if expected_token is None:
        assert "number_not_in_source" not in check.issue_codes
        assert check.blocked is False
    else:
        assert "number_not_in_source" in check.issue_codes
        assert expected_token in check.segments[-1].offending_tokens
        assert check.segments[-1].color == "red"


def test_chinese_day_count_is_not_satisfied_by_arabic_days() -> None:
    """原文「九十日」，摘要写「90日」，同样判违规。"""
    text = "触发条件：届满前90日未书面提出不续约[第十五条]；通知期限：未约定[第十五条]；后果：自动续约一年[第十五条]。"
    check = check_contract_summary(text, _cn_contract(), max_chars=120)
    assert "number_not_in_source" in check.issue_codes
    assert "90日" in check.segments[0].offending_tokens


def test_normalize_does_not_translate_chinese_numerals() -> None:
    """归一化只处理全角与空白，不做中文数字到阿拉伯数字的转写。"""
    assert normalize("百分之二十") == "百分之二十"
    assert normalize("２０％") == "20%"
    assert normalize("百分之二十") != normalize("20%")
    assert normalize("九十日") != normalize("90日")

