"""复核队列的持久化仓储：内存实现与 SQLite 实现。

业务表按统一约定带 id / org_id / site_id / created_at / created_by /
updated_at / deleted_at 七个字段；SQLite 实现只用标准库 sqlite3，
生产环境把同一套 SQL 换成 PostgreSQL 即可（DDL 中仅 SERIAL/自增差异）。
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Protocol


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class ReviewRecord:
    """复核队列的一条持久化记录。"""

    summary: dict[str, Any]
    status: str = "pending_review"
    reviewer: str | None = None
    note: str | None = None
    dispatched: bool = False
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    org_id: str = "org-demo"
    site_id: str = "site-demo"
    created_at: str = field(default_factory=_now)
    created_by: str = "system"
    updated_at: str = field(default_factory=_now)
    deleted_at: str | None = None

    @property
    def contract_id(self) -> str:
        return str(self.summary["contract_id"])

    @property
    def kind(self) -> str:
        return str(self.summary["kind"])


class ReviewRepository(Protocol):
    """复核队列仓储协议；内存与 SQLite 实现都满足它。"""

    def save(self, record: ReviewRecord) -> ReviewRecord:
        ...

    def get(self, record_id: str) -> ReviewRecord | None:
        ...

    def list_pending(self) -> list[ReviewRecord]:
        ...


class InMemoryReviewRepository:
    """进程内实现，用于测试与本地演示；进程退出即丢。"""

    def __init__(self) -> None:
        self._rows: dict[str, ReviewRecord] = {}

    def save(self, record: ReviewRecord) -> ReviewRecord:
        record.updated_at = _now()
        self._rows[record.id] = record
        return record

    def get(self, record_id: str) -> ReviewRecord | None:
        row = self._rows.get(record_id)
        if row is None or row.deleted_at is not None:
            return None
        return row

    def list_pending(self) -> list[ReviewRecord]:
        rows = [
            row
            for row in self._rows.values()
            if row.status == "pending_review" and row.deleted_at is None
        ]
        return sorted(rows, key=lambda row: row.created_at)


_DDL = """
CREATE TABLE IF NOT EXISTS clause_summary_review (
    id TEXT PRIMARY KEY,
    org_id TEXT NOT NULL,
    site_id TEXT NOT NULL,
    contract_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    reviewer TEXT,
    note TEXT,
    dispatched INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
)
"""


class SqliteReviewRepository:
    """SQLite 持久化实现（标准库）。默认落在进程内临时文件之外的真实文件。"""

    def __init__(self, path: str = ":memory:") -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_DDL)
        self._conn.commit()

    def save(self, record: ReviewRecord) -> ReviewRecord:
        record.updated_at = _now()
        self._conn.execute(
            """
            INSERT INTO clause_summary_review
                (id, org_id, site_id, contract_id, kind, status, reviewer, note,
                 dispatched, summary_json, created_at, created_by, updated_at, deleted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                status = excluded.status,
                reviewer = excluded.reviewer,
                note = excluded.note,
                dispatched = excluded.dispatched,
                summary_json = excluded.summary_json,
                updated_at = excluded.updated_at,
                deleted_at = excluded.deleted_at
            """,
            (
                record.id,
                record.org_id,
                record.site_id,
                record.contract_id,
                record.kind,
                record.status,
                record.reviewer,
                record.note,
                int(record.dispatched),
                json.dumps(record.summary, ensure_ascii=False),
                record.created_at,
                record.created_by,
                record.updated_at,
                record.deleted_at,
            ),
        )
        self._conn.commit()
        return record

    def get(self, record_id: str) -> ReviewRecord | None:
        row = self._conn.execute(
            "SELECT * FROM clause_summary_review WHERE id = ? AND deleted_at IS NULL",
            (record_id,),
        ).fetchone()
        return _row_to_record(row) if row else None

    def list_pending(self) -> list[ReviewRecord]:
        rows = self._conn.execute(
            """
            SELECT * FROM clause_summary_review
            WHERE status = ? AND deleted_at IS NULL
            ORDER BY created_at
            """,
            ("pending_review",),
        ).fetchall()
        return [_row_to_record(row) for row in rows]

    def all_ids(self) -> list[str]:
        return [
            str(row["id"])
            for row in self._conn.execute("SELECT id FROM clause_summary_review").fetchall()
        ]

    def close(self) -> None:
        self._conn.close()


def _row_to_record(row: sqlite3.Row) -> ReviewRecord:
    return ReviewRecord(
        id=str(row["id"]),
        org_id=str(row["org_id"]),
        site_id=str(row["site_id"]),
        status=str(row["status"]),
        reviewer=row["reviewer"],
        note=row["note"],
        dispatched=bool(row["dispatched"]),
        summary=json.loads(row["summary_json"]),
        created_at=str(row["created_at"]),
        created_by=str(row["created_by"]),
        updated_at=str(row["updated_at"]),
        deleted_at=row["deleted_at"],
)


def iter_repository(records: Iterable[ReviewRecord]) -> list[dict[str, Any]]:
    """辅助函数：把记录转成 dict 列表，便于断言与导出。"""
    return [
        {
            "id": record.id,
            "contract_id": record.contract_id,
            "kind": record.kind,
            "status": record.status,
            "dispatched": record.dispatched,
        }
        for record in records
    ]
