"""按关键词定位候选条款并打分。

打分口径（刻意让「命中几个不同关键词」压过「同一个词出现多少次」）：

- 先做最长优先、互不重叠的匹配，避免「违约金」被同时算成「违约金」和「违约」两次；
- 主项是命中的不同关键词个数，次项才是命中总次数（上限 9 次，防止长条文仅靠篇幅占优）；
- 得分 = 不同关键词个数 * 10 + min(命中总次数, 9)，因此「命中 2 个不同关键词」必然高于「命中 1 个关键词两次」，不会因为堆砌同一个词而抢走候选位。
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import MAX_CANDIDATE_CLAUSES, Clause, Contract, SummaryKind

#: 关键词权重用于同分时的人工阅读与阈值判断，不参与排序主序。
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

#: 命中总次数的上限，避免长条文仅靠字数占优。
MAX_TOTAL_HITS = 9


@dataclass(frozen=True)
class ScoredClause:
    clause: Clause
    score: int
    distinct_keywords: tuple[str, ...] = ()
    total_hits: int = 0


def keyword_weights(kind: SummaryKind) -> dict[str, int]:
    return RENEWAL_KEYWORDS if kind is SummaryKind.RENEWAL else BREACH_KEYWORDS


def match_keywords(text: str, kind: SummaryKind) -> tuple[tuple[str, ...], int]:
    """返回（命中的不同关键词, 命中总次数）。最长优先、互不重叠。"""
    ordered = sorted(keyword_weights(kind), key=len, reverse=True)
    masked = text
    matched: list[str] = []
    total = 0
    for keyword in ordered:
        hits = masked.count(keyword)
        if not hits:
            continue
        matched.append(keyword)
        total += hits
        # 用等长占位符抹掉，避免短词在长词内部被重复计数（违约金 vs 违约）
        masked = masked.replace(keyword, "\u3000" * len(keyword))
    return tuple(matched), total


def score_clause(clause: Clause, kind: SummaryKind) -> int:
    """标题 + 正文的关键词得分；不同关键词个数为主项，命中次数为次项。"""
    matched, total = match_keywords(clause.title + clause.text, kind)
    if not matched:
        return 0
    return len(matched) * 10 + min(total, MAX_TOTAL_HITS)


def locate_clauses(
    contract: Contract,
    kind: SummaryKind,
    *,
    limit: int = MAX_CANDIDATE_CLAUSES,
) -> list[ScoredClause]:
    """取分数最高的 1..limit 条条款；无命中返回空列表。"""
    scored: list[ScoredClause] = []
    for clause in contract.clauses:
        matched, total = match_keywords(clause.title + clause.text, kind)
        if not matched:
            continue
        scored.append(
            ScoredClause(
                clause=clause,
                score=len(matched) * 10 + min(total, MAX_TOTAL_HITS),
                distinct_keywords=matched,
                total_hits=total,
            )
        )
    # sort 是稳定排序，同分时保持合同中的原始顺序，结果可复现
    scored.sort(key=lambda item: -item.score)
    return scored[:limit]
