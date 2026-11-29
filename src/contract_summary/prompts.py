"""提示词模板（带 prompt_version）。"""

from __future__ import annotations

from .models import SEGMENT_LABELS, Clause, SummaryKind

#: 提示词版本号；摘要结果与 LLM 调用记录都携带该版本，便于回溯。
PROMPT_VERSION = "clause-summary.v1"

SYSTEM_RULES = (
    "你是合同条款摘要助手，只做摘录与归纳，不做任何法律判断。",
    "只能使用给定的候选条款原文，不得引入外部知识或凭空补充。",
)

RENEWAL_TASK = "生成续约条款摘要（renewal_clause_summary）"
BREACH_TASK = "生成违约条款摘要（breach_clause_summary）"

OUTPUT_RULES = (
    "1. 固定三段，顺序为：触发条件 / 通知期限 / 后果，段间用中文分号「；」分隔，结尾用中文句号「。」。",
    "2. 每段末尾必须附原文条款引用，格式为 [第X条]，X 必须来自候选条款编号。",
    "3. 全文（含标点与引用）不超过 120 字。",
    "4. 摘要中出现的每个数字（天数、比例、金额）必须逐字照抄被引用条款原文，禁止换算、四舍五入或计算金额。",
    "5. 某一段在原文中无对应约定时写「未约定」，不得编造。",
)


def build_prompt(
    kind: SummaryKind,
    contract_title: str,
    clauses: list[Clause],
    *,
    prompt_version: str = PROMPT_VERSION,
    attempt: int = 1,
    feedback: str | None = None,
) -> str:
    """拼装完整提示词；重试时把校验反馈追加到末尾。"""
    task = RENEWAL_TASK if kind is SummaryKind.RENEWAL else BREACH_TASK
    clause_block = "\n".join(
        f"- {clause.number}（{clause.title}）：{clause.text}" for clause in clauses
    )
    lines = [
        f"提示词版本：{prompt_version}",
        f"任务：{task}",
        f"合同标题：{contract_title}",
        "候选条款（按相关度从高到低）：",
        clause_block,
        "输出要求：",
        *OUTPUT_RULES,
    ]
    if attempt > 1:
        lines.append(f"这是第 {attempt} 次尝试，请严格避免与上次相同的问题。")
    if feedback:
        lines.append(f"上次输出的问题：{feedback}")
    return "\n".join(lines)
