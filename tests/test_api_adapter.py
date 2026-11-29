"""FastAPI 适配层（可选依赖）：未安装 fastapi 时自动跳过。"""

from __future__ import annotations

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from contract_summary.api import create_app  # noqa: E402
from contract_summary.llm import MockLLMClient  # noqa: E402


def _payload() -> dict[str, object]:
    return {
        "contract": {
            "contract_id": "C-500",
            "title": "接口测试合同（虚构）",
            "clauses": [
                {"number": "第十条", "title": "续约", "text": "届满前九十日书面通知，自动续约一年。"},
                {"number": "第十八条", "title": "违约责任", "text": "按年度费用20%支付违约金。"},
            ],
        },
        "kind": "renewal",
    }


def test_api_health_and_summarize(mock_summaries: dict[str, str]) -> None:
    app = create_app(MockLLMClient({"C-500:renewal": [mock_summaries["C-001:renewal"]]}))
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    response = client.post("/clause-summaries", json=_payload())
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["field"] == "renewal_clause_summary"
    assert body["length"] <= 120

    pending = client.get("/reviews/pending")
    assert pending.status_code == 200
    assert len(pending.json()) == 1


def test_api_rejects_invalid_payload() -> None:
    app = create_app(MockLLMClient({}))
    client = TestClient(app)

    response = client.post("/clause-summaries", json={"kind": "renewal"})
    assert response.status_code == 422
