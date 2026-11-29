"""复核队列持久化：SQLite 仓储在「进程重启」后仍能读回队列。"""

from __future__ import annotations

import pytest

from contract_summary.generator import ClauseSummaryService
from contract_summary.llm import MockLLMClient
from contract_summary.models import Contract, SummaryKind
from contract_summary.review_queue import DirectDispatchForbidden, ReviewQueue
from contract_summary.store import InMemoryReviewRepository, SqliteReviewRepository


def _result(contracts: dict[str, Contract], mock_summaries: dict[str, str]):
    client = MockLLMClient({"C-001:renewal": [mock_summaries["C-001:renewal"]]})
    return ClauseSummaryService(client).summarize(contracts["C-001"], SummaryKind.RENEWAL)


def test_sqlite_queue_survives_process_restart(
    tmp_path,
    contracts: dict[str, Contract],
    mock_summaries: dict[str, str],
) -> None:
    """写入后关闭连接，再用同一路径新开队列，条目与状态都还在。"""
    db = str(tmp_path / "review.sqlite3")

    first = ReviewQueue.with_sqlite(db)
    result = _result(contracts, mock_summaries)
    item = first.enqueue(result)
    assert item.status == "pending_review"
    first.approve(item.item_id, reviewer="reviewer-a")
    repo = first._repo
    assert isinstance(repo, SqliteReviewRepository)
    repo.close()

    # 相当于进程重启：全新队列对象、同一数据库文件
    second = ReviewQueue.with_sqlite(db)
    reloaded = second.get(item.item_id)
    assert reloaded.status == "approved"
    assert reloaded.reviewer == "reviewer-a"
    assert reloaded.contract_id == "C-001"
    assert reloaded.summary["status"] == "ok"
    assert reloaded.dispatched is False

    dispatched = second.dispatch(item.item_id)
    assert dispatched.dispatched is True
    second._repo.close()


def test_sqlite_queue_keeps_business_columns(tmp_path) -> None:
    """业务表统一字段齐全：id / org_id / site_id / created_at / created_by / updated_at / deleted_at。"""
    db = str(tmp_path / "review.sqlite3")
    queue = ReviewQueue.with_sqlite(db)
    repo = queue._repo
    assert isinstance(repo, SqliteReviewRepository)
    columns = {
        row[1]
        for row in repo._conn.execute("PRAGMA table_info(clause_summary_review)").fetchall()
    }
    expected = {
        "id",
        "org_id",
        "site_id",
        "contract_id",
        "kind",
        "status",
        "reviewer",
        "note",
        "dispatched",
        "summary_json",
        "created_at",
        "created_by",
        "updated_at",
        "deleted_at",
    }
    assert expected <= columns
    repo.close()


def test_sqlite_queue_still_forbids_early_dispatch(
    tmp_path,
    contracts: dict[str, Contract],
    mock_summaries: dict[str, str],
) -> None:
    queue = ReviewQueue.with_sqlite(str(tmp_path / "review.sqlite3"))
    item = queue.enqueue(_result(contracts, mock_summaries))
    with pytest.raises(DirectDispatchForbidden):
        queue.dispatch(item.item_id)
    queue._repo.close()


def test_in_memory_repository_is_default() -> None:
    assert isinstance(ReviewQueue()._repo, InMemoryReviewRepository)


def test_rejected_summary_never_persisted(tmp_path, contracts, mock_summaries) -> None:
    bad = (
        "触发条件：任一方违反合同约定[第九十九条]；通知期限：未约定[第九十九条]；"
        "后果：按年度费用20%支付违约金[第九十九条]。"
    )
    client = MockLLMClient({"C-001:breach": [bad, bad]})
    result = ClauseSummaryService(client).summarize(contracts["C-001"], SummaryKind.BREACH)
    assert result.status == "rejected"

    queue = ReviewQueue.with_sqlite(str(tmp_path / "review.sqlite3"))
    with pytest.raises(ValueError):
        queue.enqueue(result)
    repo = queue._repo
    assert isinstance(repo, SqliteReviewRepository)
    assert repo.all_ids() == []
    repo.close()
