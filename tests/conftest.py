"""pytest 公共夹具：加载 12 份虚构合同与 mock 摘要。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from contract_summary.models import Clause, Contract

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "fixtures"


@pytest.fixture(scope="session")
def contracts() -> dict[str, Contract]:
    payload = json.loads((FIXTURE_DIR / "contracts.json").read_text(encoding="utf-8"))
    assert payload["version"] == 1
    result: dict[str, Contract] = {}
    for item in payload["contracts"]:
        result[item["contract_id"]] = Contract(
            contract_id=item["contract_id"],
            title=item["title"],
            clauses=tuple(
                Clause(number=c["number"], title=c["title"], text=c["text"])
                for c in item["clauses"]
            ),
        )
    return result


@pytest.fixture(scope="session")
def mock_summaries() -> dict[str, str]:
    return json.loads((FIXTURE_DIR / "mock_summaries.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def contract_count(contracts: dict[str, Contract]) -> int:
    return len(contracts)
