"""数字一致性与条款引用校验。"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .models import (
    NOT_FOUND_TEXT,
    SEGMENT_LABELS,
    Clause,
    Contract,
    SegmentResult,
)

#: 条款引用标记，例如 [第十二条]。
CITATION_RE = re.compile(r"\[(第[零一二三四五六七八九十百千0-9]+条)\]")

#: 阿拉伯数字 + 可选单位（天数 / 比例 / 金额 / 次数 / 时长）。
_ARABIC = r"\d+(?:[,_]\d{3})*(?:\.\d+)?"
_CN_UNIT = r"(?:个?工作日|日|天|个月|月|年|次|名|人|元|万元|倍|小时|分钟|%|％)"
_CN_NUM = r"[零一二三四五六七八九十百千万两]+"
NUMBER_RE = re.compile(
    rf"{_ARABIC}{_CN_UNIT}?"
    rf"|百分之{_CN_NUM}"
    rf"|{_CN_NUM}{_CN_UNIT}"
)

#: 需要重试（阻塞）的问题码；number_not_in_source 只标红、不阻塞。
BLOCKING_CODES: frozenset[str] = frozenset(
    {
        "clause_reference_not_found",
        "citation_missing",
        "segment_structure_invalid",
        "segment_count_invalid",
        "summary_too_long",
    }
)


def normalize(text: str) -> str:
    """全角转半角、去空白，仅用于逐字比对。"""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.replace("％", "%").replace("，", ",").replace("．", ".")
    return re.sub(r"\s+", "", normalized)


def extract_citations(text: str) -> list[str]:
    """按出现顺序返回条款编号（去重）。"""
    seen: list[str] = []
    for match in CITATION_RE.finditer(text):
        number = match.group(1)
        if number not in seen:
            seen.append(number)
    return seen


def strip_citations(text: str) -> str:
    """剥离引用标记，只用于业务数字抽取。"""
    return CITATION_RE.sub("", text)


def extract_numbers(text: str) -> list[str]:
    """抽取摘要中的业务数字 token（含单位），保持出现顺序。

    引用标记内的条款序号不计入业务数字：它是标识符而不是业务量，
    由 :func:`verify_citation_numbers` 按条款编号登记簿单独核验。
    两类数字都有校验路径，不存在被跳过的数字。
    """
    return [match.group(0) for match in NUMBER_RE.finditer(strip_citations(text))]


def verify_citation_numbers(text: str, contract: Contract) -> tuple[list[str], list[str]]:
    """核验引用中的条款序号，返回 (存在, 不存在)。

    条款序号不能用「是否出现在条款正文」判断——正文通常不写自己的编号，
    因此改用合同维护的条款编号登记簿做逐字相等比对。这比子串匹配更严：
    写成「第十三条」而合同只有「第十条」即判 clause_reference_not_found。
    """
    existing: list[str] = []
    unknown: list[str] = []
    numbers = contract.clause_numbers()
    for citation in extract_citations(text):
        target = existing if citation in numbers else unknown
        if citation not in target:
            target.append(citation)
    return existing, unknown


def parse_segments(text: str) -> list[tuple[str, str]]:
    """把摘要文本拆成 (段标签, 段正文)。"""
    body = text.strip().rstrip("。")
    parts = [part.strip() for part in body.split("；") if part.strip()]
    parsed: list[tuple[str, str]] = []
    for part in parts:
        label, sep, content = part.partition("：")
        parsed.append((label.strip() if sep else "", content.strip() if sep else part))
    return parsed


@dataclass
class SummaryCheck:
    """一次摘要校验的完整结果。"""

    segments: list[SegmentResult] = field(default_factory=list)
    issue_codes: list[str] = field(default_factory=list)

    @property
    def blocking_codes(self) -> list[str]:
        return [code for code in self.issue_codes if code in BLOCKING_CODES]

    @property
    def blocked(self) -> bool:
        return bool(self.blocking_codes)


def _check_numbers(
    segment_text: str,
    contract: Contract,
) -> tuple[list[str], list[str], list[str]]:
    codes: list[str] = []
    missing: list[str] = []
    if not extract_citations(segment_text):
        codes.append("citation_missing")
        return codes, [], []

    existing, unknown = verify_citation_numbers(segment_text, contract)
    clause_texts = contract.clause_map()
    for number in unknown:
        codes.append("clause_reference_not_found")
        missing.append(number)

    source = normalize("".join(clause_texts[number] for number in existing))
    tokens = extract_numbers(segment_text)
    offenders = [token for token in tokens if normalize(token) not in source]
    if offenders:
        codes.append("number_not_in_source")
    return codes, missing, offenders


def check_contract_summary(
    text: str,
    contract: Contract,
    *,
    max_chars: int,
) -> SummaryCheck:
    """校验整份摘要：结构、引用、长度、数字一致性。"""
    check = SummaryCheck()
    if text.strip() == NOT_FOUND_TEXT:
        check.issue_codes.append("not_found")
        return check

    parsed = parse_segments(text)
    labels = [label for label, _ in parsed]
    if labels != list(SEGMENT_LABELS):
        check.issue_codes.append("segment_structure_invalid")

    for label, content in parsed:
        codes, missing, offenders = _check_numbers(content, contract)
        flagged = bool(codes)
        segment = SegmentResult(
            label=label,
            text=f"{label}：{content}" if label else content,
            citations=extract_citations(content),
            flagged=flagged,
            color="red" if flagged else "black",
            issue_codes=codes,
            offending_tokens=offenders,
        )
        if missing:
            segment.offending_tokens.extend(f"[{number}]" for number in missing)
        check.segments.append(segment)
        for code in codes:
            if code not in check.issue_codes:
                check.issue_codes.append(code)

    if len(text) > max_chars:
        check.issue_codes.append("summary_too_long")
    if len(check.segments) != len(SEGMENT_LABELS) and "segment_structure_invalid" not in check.issue_codes:
        check.issue_codes.append("segment_count_invalid")

    return check


def collect_clause_texts(clauses: list[Clause]) -> dict[str, str]:
    """辅助函数：条款列表转编号到正文的映射。"""
    return {clause.number: clause.text for clause in clauses}
