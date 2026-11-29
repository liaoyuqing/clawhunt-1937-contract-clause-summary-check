"""可选的 FastAPI 适配层：把摘要服务暴露为 HTTP 接口。"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .generator import ClauseSummaryService
from .llm import LLMClient
from .models import SEGMENT_LABELS, Clause, Contract, SummaryKind
from .prompts import PROMPT_VERSION
from .review_queue import ReviewQueue


class ClauseModel(BaseModel):
    number: str
    title: str = ""
    text: str


class ContractModel(BaseModel):
    contract_id: str
    title: str
    clauses: list[ClauseModel] = Field(default_factory=list)


class SummarizeRequest(BaseModel):
    contract: ContractModel
    kind: SummaryKind
    enqueue_review: bool = True


def _to_contract(model: ContractModel) -> Contract:
    return Contract(
        contract_id=model.contract_id,
        title=model.title,
        clauses=tuple(Clause(number=c.number, title=c.title, text=c.text) for c in model.clauses),
    )


def create_app(llm: LLMClient, *, prompt_version: str = PROMPT_VERSION) -> FastAPI:
    """组装 FastAPI 应用；llm 由部署方注入本地模型客户端。"""
    app = FastAPI(title="合同条款摘要服务", version=prompt_version)
    service = ClauseSummaryService(llm, prompt_version=prompt_version)
    queue = ReviewQueue()

    @app.get("/health")
    def health() -> dict[str, object]:
        return {"status": "ok", "prompt_version": prompt_version, "segments": list(SEGMENT_LABELS)}

    @app.post("/clause-summaries")
    def summarize(payload: SummarizeRequest) -> dict[str, object]:
        contract = _to_contract(payload.contract)
        result = service.summarize(contract, payload.kind)
        if result.status == "rejected":
            raise HTTPException(status_code=422, detail=result.as_dict())
        if payload.enqueue_review:
            queue.enqueue(result)
        return result.as_dict()

    @app.get("/reviews/pending")
    def pending() -> list[dict[str, object]]:
        return [item.as_dict() for item in queue.pending()]

    return app
