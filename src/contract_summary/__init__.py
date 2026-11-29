"""合同条款摘要生成与数字一致性校验。"""

from .clause_index import locate_clauses, score_clause
from .generator import ClauseSummaryService
from .llm import LLMCall, MockLLMClient
from .models import (
    MAX_SUMMARY_CHARS,
    NOT_FOUND_TEXT,
    SEGMENT_LABELS,
    Clause,
    Contract,
    SegmentResult,
    SummaryKind,
    SummaryResult,
)
from .prompts import PROMPT_VERSION, build_prompt
from .review_queue import DirectDispatchForbidden, ReviewItem, ReviewQueue
from .store import (
    InMemoryReviewRepository,
    ReviewRecord,
    ReviewRepository,
    SqliteReviewRepository,
)
from .validator import (
    BLOCKING_CODES,
    check_contract_summary,
    extract_citations,
    extract_numbers,
    normalize,
)

__all__ = [
    "MAX_SUMMARY_CHARS",
    "NOT_FOUND_TEXT",
    "SEGMENT_LABELS",
    "BLOCKING_CODES",
    "PROMPT_VERSION",
    "Clause",
    "ClauseSummaryService",
    "Contract",
    "DirectDispatchForbidden",
    "InMemoryReviewRepository",
    "LLMCall",
    "MockLLMClient",
    "ReviewItem",
    "ReviewQueue",
    "ReviewRecord",
    "ReviewRepository",
    "SqliteReviewRepository",
    "SegmentResult",
    "SummaryKind",
    "SummaryResult",
    "build_prompt",
    "check_contract_summary",
    "extract_citations",
    "extract_numbers",
    "locate_clauses",
    "normalize",
    "score_clause",
]
