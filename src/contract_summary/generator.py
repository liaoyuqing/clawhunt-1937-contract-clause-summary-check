"""摘要生成主流程：定位 → 生成 → 校验 → 重试 / 拒收。"""

from __future__ import annotations

from .clause_index import locate_clauses
from .llm import LLMClient
from .models import (
    MAX_SUMMARY_CHARS,
    NOT_FOUND_TEXT,
    Contract,
    SummaryKind,
    SummaryResult,
)
from .prompts import PROMPT_VERSION, build_prompt
from .validator import check_contract_summary

#: 同一份摘要最多尝试次数（含首次）。
MAX_ATTEMPTS = 2


class ClauseSummaryService:
    """续约 / 违约条款摘要服务。"""

    def __init__(
        self,
        llm: LLMClient,
        *,
        prompt_version: str = PROMPT_VERSION,
        max_attempts: int = MAX_ATTEMPTS,
        max_chars: int = MAX_SUMMARY_CHARS,
    ) -> None:
        self._llm = llm
        self._prompt_version = prompt_version
        self._max_attempts = max(1, max_attempts)
        self._max_chars = max_chars

    @property
    def prompt_version(self) -> str:
        return self._prompt_version

    def summarize(self, contract: Contract, kind: SummaryKind) -> SummaryResult:
        candidates = locate_clauses(contract, kind)
        if not candidates:
            return SummaryResult(
                contract_id=contract.contract_id,
                kind=kind,
                status="not_found",
                text=NOT_FOUND_TEXT,
                prompt_version=self._prompt_version,
                attempts=0,
                issue_codes=["not_found"],
            )

        clauses = [item.clause for item in candidates]
        feedback: str | None = None
        result: SummaryResult | None = None
        raw = ""

        for attempt in range(1, self._max_attempts + 1):
            prompt = build_prompt(
                kind,
                contract.title,
                clauses,
                prompt_version=self._prompt_version,
                attempt=attempt,
                feedback=feedback,
            )
            raw = self._llm.complete(
                prompt,
                prompt_version=self._prompt_version,
                key=f"{contract.contract_id}:{kind.value}",
                attempt=attempt,
            )
            check = check_contract_summary(raw, contract, max_chars=self._max_chars)
            result = SummaryResult(
                contract_id=contract.contract_id,
                kind=kind,
                status="ok",
                text=raw,
                prompt_version=self._prompt_version,
                attempts=attempt,
                segments=check.segments,
                issue_codes=list(check.issue_codes),
            )
            if not check.blocked:
                return result
            feedback = "；".join(check.blocking_codes)

        assert result is not None
        result.status = "rejected"
        result.text = raw
        return result
