"""候选条款定位：不同关键词个数优先于单关键词重复次数。"""

from __future__ import annotations

from contract_summary.clause_index import locate_clauses, match_keywords, score_clause
from contract_summary.models import Clause, Contract, SummaryKind


def _clause(number: str, title: str, text: str) -> Clause:
    return Clause(number=number, title=title, text=text)


def test_two_distinct_keywords_beat_one_keyword_repeated() -> None:
    """反例回归：只堆同一个词，不能压过高权重关键词的条款。"""
    repeated = _clause("第八条", "通知", "违约违约违约违约违约违约违约违约违约违约")
    mixed = _clause("第九条", "责任", "违约方应支付违约金")
    assert score_clause(mixed, SummaryKind.BREACH) > score_clause(repeated, SummaryKind.BREACH)
    assert len(match_keywords(mixed.title + mixed.text, SummaryKind.BREACH)[0]) == 2
    assert len(match_keywords(repeated.title + repeated.text, SummaryKind.BREACH)[0]) == 1


def test_longer_keyword_not_double_counted() -> None:
    """「违约金」不能被同时算成「违约金」和「违约」。"""
    matched, total = match_keywords("违约金", SummaryKind.BREACH)
    assert matched == ("违约金",)
    assert total == 1


def test_renewal_and_breach_keywords_are_separate() -> None:
    clause = _clause("第十条", "续约", "服务期限届满前自动续约，违约方应赔偿损失")
    renewal, _ = match_keywords(clause.title + clause.text, SummaryKind.RENEWAL)
    breach, _ = match_keywords(clause.title + clause.text, SummaryKind.BREACH)
    assert "违约" in breach and "违约" not in renewal
    assert "续约" in renewal and "续约" not in breach


def test_locate_returns_at_most_three_in_score_order() -> None:
    contract = Contract(
        contract_id="C-950",
        title="定位排序用例（虚构）",
        clauses=(
            _clause("第一条", "其他", "本合同未尽事宜另行协商"),
            _clause("第二条", "通知", "违约违约违约违约"),
            _clause("第三条", "赔偿", "违约方赔偿损失"),
            _clause("第四条", "责任", "违约方支付违约金并解除合同"),
            _clause("第五条", "续租", "优先续租"),
        ),
    )
    located = locate_clauses(contract, SummaryKind.BREACH)
    assert 1 <= len(located) <= 3
    scores = [item.score for item in located]
    assert scores == sorted(scores, reverse=True)
    assert located[0].clause.number == "第四条"
    assert located[0].score > located[1].score or len(located) == 1
    assert all("违约" in item.clause.title + item.clause.text for item in located)


def test_locate_returns_empty_without_keyword_hits() -> None:
    contract = Contract(
        contract_id="C-951",
        title="无命中用例（虚构）",
        clauses=(_clause("第六条", "保密", "双方对保密信息承担保密义务"),),
    )
    assert locate_clauses(contract, SummaryKind.RENEWAL) == []
    assert locate_clauses(contract, SummaryKind.BREACH) == []


def test_same_score_keeps_contract_order() -> None:
    contract = Contract(
        contract_id="C-952",
        title="同分顺序用例（虚构）",
        clauses=(
            _clause("第七条", "赔偿", "违约方赔偿"),
            _clause("第八条", "滞纳金", "逾期支付滞纳金"),
        ),
    )
    located = locate_clauses(contract, SummaryKind.BREACH)
    assert [item.clause.number for item in located] == ["第七条", "第八条"]
