"""按关键词定位候选条款并打分。"""

from __future__ import annotations

from dataclasses import dataclass

from .models import MAX_CANDIDATE_CLAUSES, Clause, Contract, SummaryKind

#: 关键词权重；命中次数上限 3 次，避免长条文过度占优。
RENEWAL_KEYWORDS: dict[str, int] = {
    "续签": 3,
    "续约": 3,
    "到期前": 2,
    "自动顺延": 2,
    "优先续租": 2,
}

BREACH_KEYWORDS: dict[str, int] = {
    "违约": 3,
    "违约金": 3,
    "解除合同": 2,
    "赔偿": 2,
    "滞纳金": 2,
}

MAX_HITS_PER_KEYWORD = 3


@dataclass(frozen=True)
class ScoredClause:
    clause: Clause
    score: int


def keyword_weights(kind: SummaryKind) -> dict[str, int]:
    return RENEWAL_KEYWORDS if kind is SummaryKind.RENEWAL else BREACH_KEYWORDS


def score_clause(clause: Clause, kind: SummaryKind) -> int:
    """标题 + 正文的关键词加权得分。"""
    weights = keyword_weights(kind)
    score = 0
    for keyword, weight in weights.items():
        hits = clause.title.count(keyword) + clause.text.count(keyword)
        if hits:
            score += weight * min(hits, MAX_HITS_PER_KEYWORD)
    return score


def locate_clauses(
    contract: Contract,
    kind: SummaryKind,
    *,
    limit: int = MAX_CANDIDATE_CLAUSES,
    min_score: int = 1,
) -> list[ScoredClause]:
    """取分数最高的 1..limit 条条款；无命中返回空列表。"""
    scored = [
        (score_clause(clause, kind), index, clause)
        for index, clause in enumerate(contract.clauses)
    ]
    hits = [item for item in scored if item[0] >= min_score]
    hits.sort(key=lambda item: (-item[0], item[1]))
    return [ScoredClause(clause=clause, score=score) for score, _, clause in hits[:limit]]
