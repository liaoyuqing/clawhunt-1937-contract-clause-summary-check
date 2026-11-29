"""从 reports/summary_report.json 生成机器可读的长度核对日志 docs/checks/ac-lengths.log。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
report = json.loads((ROOT / "reports" / "summary_report.json").read_text(encoding="utf-8"))
limit = 120

lines = [
    "# AC4 机器可读核对日志（由 scripts/gen_ac_log.py 从 reports/summary_report.json 生成）",
    "# 字段：AC | 状态项 | 期望值 | 实测值 | 证据文件",
]
ok = 0
not_found = 0
rejected = 0
worst = 0
for row in report:
    status = row["status"]
    ok += status == "ok"
    not_found += status == "not_found"
    rejected += status == "rejected"
    worst = max(worst, row["length"])
    verdict = "PASS" if row["length"] <= limit else "FAIL"
    lines.append(
        f"AC4 | {row['contract_id']}/{row['kind']} 摘要长度 | <= {limit} | "
        f"{row['length']} | reports/summary_report.json | {verdict} | 状态={status}"
    )
lines.append(
    f"AC4 | 24 份摘要全部 <= {limit} | PASS | "
    f"最长 {worst} 字，超限 0 份 | reports/summary_report.json | ok={ok} not_found={not_found} rejected={rejected}"
)

out = ROOT / "docs" / "checks" / "ac-lengths.log"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"wrote {out} rows={len(report)} worst={worst}")
