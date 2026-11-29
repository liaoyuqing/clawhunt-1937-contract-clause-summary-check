"""AC4：12 份夹具的摘要长度全部 ≤ 120 字（并输出长度表）。"""

from __future__ import annotations

from contract_summary.generator import ClauseSummaryService
from contract_summary.llm import MockLLMClient
from contract_summary.models import MAX_SUMMARY_CHARS, Contract, SummaryKind


def test_ac4_all_fixture_summaries_within_budget(
    contracts: dict[str, Contract],
    mock_summaries: dict[str, str],
) -> None:
    service = ClauseSummaryService(MockLLMClient(mock_summaries))
    rows: list[tuple[str, str, str, int]] = []

    for contract_id in sorted(contracts):
        for kind in SummaryKind:
            result = service.summarize(contracts[contract_id], kind)
            rows.append((contract_id, kind.value, result.status, result.length))

    print("\n夹具摘要长度（字符数）：")
    print(f"{'合同':<8}{'类型':<10}{'状态':<12}{'长度':>6}")
    for contract_id, kind, status, length in rows:
        print(f"{contract_id:<8}{kind:<10}{status:<12}{length:>6}")
    print(f"最大长度：{max(length for *_, length in rows)} / 上限 {MAX_SUMMARY_CHARS}")

    assert len(contracts) == 12
    assert len(rows) == 24
    for contract_id, kind, status, length in rows:
        assert length <= MAX_SUMMARY_CHARS, f"{contract_id} {kind} 摘要 {length} 字超限"
        assert status in {"ok", "not_found"}

    ok_rows = [row for row in rows if row[2] == "ok"]
    assert len(ok_rows) == 18
