"""本地大模型调用的最小抽象与确定性 mock 实现。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable


@dataclass(frozen=True)
class LLMCall:
    """一次模型调用的记录，用于断言重试行为。"""

    key: str
    prompt_version: str
    attempt: int
    prompt: str


@runtime_checkable
class LLMClient(Protocol):
    """模型客户端协议：接入真实本地模型时实现该方法即可。"""

    def complete(self, prompt: str, *, prompt_version: str, key: str, attempt: int) -> str:
        ...


class MockLLMClient:
    """按 key 返回预置摘要的确定性 mock 客户端。

    ``responses`` 的 key 形如 ``C-001:breach``；value 可以是单条字符串，
    也可以是按调用次序消费的字符串列表（列表耗尽后重复最后一条），
    便于构造「先失败、重试后成功」的测试场景。
    """

    def __init__(
        self,
        responses: Mapping[str, str | Sequence[str]] | None = None,
        *,
        default: str | None = None,
    ) -> None:
        self._responses: dict[str, list[str]] = {
            key: [value] if isinstance(value, str) else list(value)
            for key, value in (responses or {}).items()
        }
        self._default = default
        self._cursor: dict[str, int] = {}
        self.calls: list[LLMCall] = []

    @classmethod
    def from_json_file(cls, path: str | Path, *, default: str | None = None) -> "MockLLMClient":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("mock 摘要文件必须是 JSON 对象")
        return cls(payload, default=default)

    def complete(self, prompt: str, *, prompt_version: str, key: str, attempt: int) -> str:
        self.calls.append(
            LLMCall(key=key, prompt_version=prompt_version, attempt=attempt, prompt=prompt)
        )
        queue = self._responses.get(key)
        if not queue:
            if self._default is None:
                raise KeyError(f"没有为 {key!r} 准备 mock 摘要")
            return self._default
        index = min(self._cursor.get(key, 0), len(queue) - 1)
        self._cursor[key] = index + 1
        return queue[index]

    @property
    def call_count(self) -> int:
        return len(self.calls)

    def as_dicts(self) -> list[dict[str, Any]]:
        return [
            {
                "key": call.key,
                "prompt_version": call.prompt_version,
                "attempt": call.attempt,
            }
            for call in self.calls
        ]
