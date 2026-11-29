"""对 12 份虚构合同跑一遍完整流程，输出长度表与 JSON 报告。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from contract_summary.generator import ClauseSummaryService  # noqa: E402
from contract_summary.llm import MockLLMClient  # noqa: E402
from contract_summary.models import Clause, Contract, SummaryKind  # noqa: E402


def load_contracts() -> dict[str, Contract]:
    payload = json.loads((ROOT / "fixtures" / "contracts.json").read_text(encoding="utf-8"))
    return {
        item["contract_id"]: Contract(
            contract_id=item["contract_id"],
            title=item["title"],
            clauses=tuple(
                Clause(number=c["number"], title=c["title"], text=c["text"])
                for c in item["clauses"]
            ),
        )
        for item in payload["contracts"]
    }


def main() -> int:
    summaries = json.loads((ROOT / "fixtures" / "mock_summaries.json").read_text(encoding="utf-8"))
    service = ClauseSummaryService(MockLLMClient(summaries))
    rows = []
    for contract_id, contract in sorted(load_contracts().items()):
        for kind in SummaryKind:
            result = service.summarize(contract, kind)
            rows.append(result.as_dict())

    print("| 合同 | 类型 | 状态 | 长度 | 标记 | 摘要 |")
    print("| --- | --- | --- | --- | --- | --- |")
    for row in rows:
        flag = "number_not_in_source" if row["flagged"] else "-"
        print(f"| {row['contract_id']} | {row['kind']} | {row['status']} | {row['length']} | {flag} | {row['text']} |")

    report_dir = ROOT / "reports"
    report_dir.mkdir(exist_ok=True)
    (report_dir / "summary_report.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    over = [row for row in rows if row["length"] > 120]
    print()
    print(f"共 {len(rows)} 份摘要，超长 {len(over)} 份")
    return 1 if over else 0


if __name__ == "__main__":
    raise SystemExit(main())
