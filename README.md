# 合同条款摘要生成与数字一致性校验（S5-DOC-016）

面向商务会员空间平台的合同文档自动化模块：从合同条款中定位「续约」与「违约」候选条款，调用本地大模型生成三段式摘要，
并对摘要中的**每个数字**做逐字一致性校验、对**条款引用**做存在性校验；摘要只进入人工复核队列，不对外发送。

- 语言 / 运行时：Python 3.11+（仅标准库，无第三方运行时依赖）
- 测试：pytest（57 项，全部通过，零第三方依赖）
- 虚构数据：12 份合同条款夹具，无任何真实企业或个人信息

## 1. 需求映射

| 需求要点 | 实现位置 |
| --- | --- |
| 关键词定位候选条款（1–3 条，取分最高） | `src/contract_summary/clause_index.py`（不同关键词个数优先于单关键词重复次数） |
| 提示词模板（带 `prompt_version`） | `src/contract_summary/prompts.py` |
| 调用本地大模型生成摘要（每份 ≤ 120 字，三段） | `src/contract_summary/generator.py` |
| 数字一致性校验（`number_not_in_source`） | `src/contract_summary/validator.py` |
| 条款编号存在性校验（不存在则拒收并重试） | `src/contract_summary/validator.py` + `generator.py` |
| 未找到条款时输出「未识别到相关条款」+ `not_found` | `src/contract_summary/generator.py` |
| 人工复核队列（不得直接对外发送） | `src/contract_summary/review_queue.py` |
| 复核队列持久化（进程重启不丢） | `src/contract_summary/store.py` |
| 12 份虚构条款夹具与 mock 输出 | `fixtures/contracts.json`、`fixtures/mock_summaries.json` |
| 协议无关的请求处理层（可挂任意 Web 框架） | `src/contract_summary/handlers.py` |

## 2. 目录结构

```text
.
├── fixtures/
│   ├── contracts.json          # 12 份虚构合同（含条款编号 / 标题 / 正文）
│   └── mock_summaries.json     # 预置的 mock 大模型输出，key 为 合同号:类型
├── scripts/
│   └── run_fixtures.py         # 跑完 12 份夹具，打印长度表并生成 reports/summary_report.json
├── src/contract_summary/
│   ├── __init__.py
│   ├── models.py               # Clause / Contract / SegmentResult / SummaryResult
│   ├── clause_index.py         # 关键词打分（不同关键词个数优先）与 Top-N 定位
│   ├── prompts.py              # 提示词模板与 PROMPT_VERSION
│   ├── llm.py                  # LLMClient 协议 + 确定性 MockLLMClient（记录每次调用）
│   ├── validator.py            # 业务数字抽取、条款序号核验、结构 / 长度校验
│   ├── generator.py            # 定位 → 生成 → 校验 → 重试 / 拒收
│   ├── review_queue.py         # 人工复核队列，未复核通过禁止发送
│   ├── store.py                # 复核队列仓储：内存 / SQLite（标准库 sqlite3）
│   └── handlers.py             # 协议无关的请求处理层（dict 进、状态码+dict 出）
└── tests/                      # pytest：AC1–AC4 + 校验单测 + 流程 + 接口
```

## 3. 运行与测试

```bash
# 仅跑测试（无需安装任何运行时依赖）
python -m pytest -q

# 查看 AC4 的长度表（pytest -s 才会打印）
python -m pytest -q -s tests/test_ac4_length_budget.py

# 单独跑 12 份夹具并生成 JSON 报告
python scripts/run_fixtures.py

# 处理层没有 Web 框架依赖，接线方式见第 9 节；核心模块不需要任何服务进程
```

`pytest.ini` 已配置 `pythonpath = src`，无需 `pip install -e .` 即可导入包。

## 4. 处理流程

1. **定位**：对每份合同按类型关键词打分（续约：续签 / 续约 / 到期前 / 自动顺延 / 优先续租；
   违约：违约 / 违约金 / 解除合同 / 赔偿 / 滞纳金），取分数最高的 1–3 条。
   打分口径是「命中的**不同关键词个数** × 10 + min(命中总次数, 9)」，即命中面优先于单关键词重复次数：
   一条只反复出现「违约」的条文（1 个词 × 9 次 = 19）不会压过同时命中「违约 + 违约金」的条文（2 个词 = 20+）。
   匹配采用最长优先、互不重叠，避免「违约金」被同时算成「违约金」和「违约」两次。
   无任何命中时直接返回 `status=not_found`、正文「未识别到相关条款」，**不调用模型**。
2. **生成**：把候选条款原文与硬性规则拼进提示词（`PROMPT_VERSION = clause-summary.v1`），调用注入的 `LLMClient`。
3. **校验**（`validator.check_contract_summary`）：
   - 结构：必须恰好三段，标签顺序为 触发条件 / 通知期限 / 后果；
   - 引用：每段末尾必须有 `[第X条]`，且 X 必须在合同条款集合中；
   - 长度：全文（含标点与引用）≤ 120 字；
   - 数字：去掉引用标记后抽取全部数字 token（天数 / 比例 / 金额 / 次数 / 时长），逐个在被引用条款原文中做 NFKC 归一后的**逐字子串**匹配。
4. **分支**：
   - 轮次内无阻塞问题 → `status=ok`；数字不匹配的段标红并记 `number_not_in_source`（不重试，交人工复核）；
   - 存在阻塞问题（引用不存在 / 缺引用 / 结构错误 / 超长）→ 带问题反馈重试，最多 2 次；仍失败则 `status=rejected` 并拒收；
   - 被拒收的摘要不得进入复核队列（`ReviewQueue.enqueue` 抛 `ValueError`）。
5. **复核**：所有 `ok` / `not_found` 结果进入复核队列，`dispatch()` 在人工 `approve()` 之前抛 `DirectDispatchForbidden`。队列默认走内存仓储；`ReviewQueue.with_sqlite(path)` 换用 SQLite 持久化（标准库 sqlite3），进程重启后条目、复核状态、发送标记都还在。

## 5. 数据契约

```jsonc
// fixtures/contracts.json
{
  "version": 1,
  "contracts": [
    {
      "contract_id": "C-001",
      "title": "商务会员空间服务合同（虚构）",
      "clauses": [{ "number": "第十条", "title": "续约", "text": "……" }]
    }
  ]
}
```

```jsonc
// 摘要结果（SummaryResult.as_dict()）
{
  "contract_id": "C-001",
  "kind": "breach",
  "field": "breach_clause_summary",
  "status": "ok",
  "text": "触发条件：……[第十八条]；通知期限：……[第十八条]；后果：……[第十八条]。",
  "length": 59,
  "prompt_version": "clause-summary.v1",
  "attempts": 1,
  "issue_codes": [],
  "flagged": false,
  "review_status": "pending_review",
  "review_item_id": "review-0001",
  "segments": [
    { "label": "触发条件", "text": "触发条件：……[第十八条]", "citations": ["第十八条"], "flagged": false, "color": "black", "issue_codes": [], "offending_tokens": [] }
  ]
}
```

## 6. 校验规则细节

| 问题码 | 触发条件 | 是否阻塞（重试） |
| --- | --- | --- |
| `number_not_in_source` | 段内数字 token 未逐字出现在被引用条款原文中 | 否（标红，交人工复核） |
| `clause_reference_not_found` | 引用的条款编号不在合同条款集合中 | 是 |
| `citation_missing` | 某段没有 `[第X条]` 引用 | 是 |
| `segment_structure_invalid` | 段标签缺失或顺序不是 触发条件 / 通知期限 / 后果 | 是 |
| `summary_too_long` | 全文超过 120 字 | 是 |
| `not_found` | 关键词定位不到任何候选条款 | 不适用（直接返回固定文案） |

摘要里的数字分两类，**两类都必须核验，没有第三类被跳过**：

1. **业务数字**（天数 / 比例 / 金额 / 次数 / 时长）：由 `extract_numbers` 抽取，逐个在被引用条款的原文里做 NFKC 归一后的子串比对，缺失即 `number_not_in_source`。
2. **条款序号**（`[第X条]` 里的 X）：由 `verify_citation_numbers` 单独核验，按 `Contract.clause_numbers()` 这份编号登记簿做逐字相等比对；不在登记簿里的判 `clause_reference_not_found`（阻塞、重试）。

为什么必须拆成两套：条款序号通常**不出现在条款正文里**，若沿用「是否出现在被引用条款原文中」这一条规则，`[第十二条]` 里的数字会被判成缺失，或者被整体剥离后完全不查。两种做法都不对。拆开之后，序号按编号登记簿核验、业务数字按正文逐字核验，各自有明确依据，也都有反向用例（见 `tests/test_citation_registry.py`）。

补充规则：

- **只做逐字比对，不做换算**：原文写「百分之二十」而摘要写「20%」会被判为 `number_not_in_source`；违约金比例与金额只允许抄录，模块内不存在任何金额计算逻辑。
- **编号只差一位也不放行**：合同有「第十八条」而摘要写「第十六条」，判 `clause_reference_not_found`。

## 7. 12 份虚构夹具

| 合同 | 场景 | 续约摘要 | 违约摘要 |
| --- | --- | --- | --- |
| C-001 | 标准续约 + 20% 违约金 | ok | ok |
| C-002 | 自动顺延 + 逾期 0.1% | ok | ok |
| C-003 | 优先续租，无违约条款 | ok | not_found |
| C-004 | 到期前 120 日征询 + 30% 赔偿上限 | ok | ok |
| C-005 | 仅违约金与解除权，无续约条款 | not_found | ok |
| C-006 | 仅滞纳金，无续约条款 | not_found | ok |
| C-007 | 续签 + 解除合同与 25% 赔偿 | ok | ok |
| C-008 | 仅保密与知识产权，两类均无 | not_found | not_found |
| C-009 | 仅续约，无违约条款 | ok | not_found |
| C-010 | 4 条候选，取分最高 3 条 | ok | ok |
| C-011 | 中文数字（百分之二十）逐字校验 | ok | ok |
| C-012 | 金额 50000 元 + 十日内付清 | ok | ok |

合计 24 份摘要：18 份 `ok`、6 份 `not_found`、0 份 `rejected`；最长摘要 73 字，全部 ≤ 120 字。

## 8. 测试覆盖（AC 对应）

| AC | 测试文件 | 断言要点 |
| --- | --- | --- |
| AC1 摘要出现原文没有的天数 → 该段 `number_not_in_source` | `tests/test_ac1_number_not_in_source.py` | 段级 `flagged=True`、`color=red`、`offending_tokens` 含违规 token，其余段不误报 |
| AC2 引用不存在的条款编号 → 拒收并重试 | `tests/test_ac2_clause_reference_retry.py` | 首次失败 + 第二次成功时 `attempts=2`；两次失败时 `status=rejected` 且不得入队 |
| AC3 无续约条款 → 「未识别到相关条款」+ `not_found` | `tests/test_ac3_not_found.py` | 6 组参数化断言，且 `client.call_count == 0`（不调模型编造） |
| AC4 12 份夹具摘要 ≤ 120 字 | `tests/test_ac4_length_budget.py` | 24 行长度表 + 逐行断言 |
| 条款序号核验 | `tests/test_citation_registry.py` | 序号不进业务数字集合、按登记簿逐字核验、差一位也拒收、两类校验合起来覆盖正文全部数字 |
| 等价写法反向对照 | `tests/test_equivalence_guard.py` | 「20%」与「百分之二十」、「90日」与「九十日」互不通用，归一化不做中文数字转写 |
| 候选定位打分 | `tests/test_clause_index.py` | 命中 2 个不同关键词必然高于只能命中 1 个词的同一条文；「违约金」不重复计入「违约」；同分保留合同顺序；无命中返回空 |
| 请求处理层 | `tests/test_handlers.py` | health / summarize / pending_reviews 三个方法的状态码与响应体 |
| 复核队列持久化 | `tests/test_review_persistence.py` | 关闭连接后重开同一 SQLite 文件，条目与状态仍在；业务表统一字段齐全；被拒收结果不入库 |

实测结果（`work\1937\clean` 干净 clone + 新建虚拟环境 + 只 `pip install pytest`）：

```text
57 passed in 0.19s
```

### 8.1 AC4 的机器可读核对日志

`docs/checks/ac-lengths.log` 由 `python scripts/gen_ac_log.py` 从 `reports/summary_report.json` 生成，每份摘要一行，
字段固定为「AC | 状态项 | 期望值 | 实测值 | 证据文件 | 判定 | 状态」。24 行逐份长度加一行汇总，
最长 73 字、超 120 的 0 份；`reports/summary_report.json` 是同一份数据的 JSON 形态。

## 9. 与平台其他工单的对接点

- **模型客户端**：`contract_summary.llm.LLMClient` 是唯一协议，真实本地模型（如 vLLM / Ollama 暴露的 HTTP 接口）只需实现
  `complete(prompt, *, prompt_version, key, attempt) -> str`；当前仓库内为 `MockLLMClient`，从 `fixtures/mock_summaries.json` 取预置输出。
- **复核队列**：`ReviewQueue` 通过 `ReviewRepository` 协议解耦存储；仓库内提供内存实现与 SQLite 实现（`src/contract_summary/store.py`），后者已按统一约定建好 `id / org_id / site_id / created_at / created_by / updated_at / deleted_at` 等列。换 PostgreSQL 只需替换同一套 SQL 的连接层与 upsert 语法。
- **工单流转**：摘要结果 JSON 中的 `field` 字段固定为 `renewal_clause_summary` 或 `breach_clause_summary`，可直接映射到文档自动化模块的字段。
- **请求处理层**：`SummaryHandlers(service, queue=None)` 暴露 `health()` / `summarize(payload)` / `pending_reviews()`，每个方法返回 `(状态码, 响应体)`，不依赖任何 Web 框架。挂 FastAPI 只需把三个方法各自包一层返回 `JSONResponse(status_code=..., content=...)`；测试 `tests/test_handlers.py` 直接调用这三个方法，不需要启动服务。

## 10. 已知边界

1. 候选条款定位是**纯关键词规则**，不做语义召回；同义改写（如「顺延期限」）可能漏检，需要时可在 `clause_index.py` 扩展词表。
2. 数字校验是逐字子串匹配，**不接受任何等价写法**（「九十日」≠「90 日」，「20%」≠「百分之二十」）；这是刻意的保守策略，避免 AI 换算引入错误。
3. 中文数字仅识别到「百 / 千」量级且必须带单位，纯数字（如单独的「三十」）不会被当作业务数字。
4. 摘要长度按 Python `len()` 计字符（含标点与引用），不是按词数；若前端要求「不含引用」的长度口径，需要在 `validator` 中另加统计。
5. `not_found` 结果同样进入复核队列，但正文固定为「未识别到相关条款」，不生成三段结构。
6. 解析段落依赖中文分号「；」与中文冒号「：」；提示词已固定该格式，若接入的模型输出英文标点会被判为 `segment_structure_invalid` 并重试。
7. 本模块不做法条 / 法律效力判断，摘要仅供内部核对；对外发送必须经人工复核（`ReviewQueue.approve`）后调用 `dispatch`。
8. 持久化提供的是 SQLite 实现（标准库 sqlite3），用于满足「进程重启不丢」；生产环境的 PostgreSQL 16 与 Alembic 迁移脚本未包含，需按同一张表结构另行生成。
9. 模型侧为 `MockLLMClient`（读 `fixtures/mock_summaries.json`）；真实本地模型的接入点是 `LLMClient` 协议，真实输出质量与时延不在本单实测范围内。
10. 只提供协议无关的请求处理层，未内置 Web 框架适配代码与启动脚本。

## 11. 保密与合规

- 仓库内全部合同、条款、金额、人名均为虚构测试数据，不含任何真实企业或个人信息；
- 不引入任何向境外发送数据的第三方 SDK，模型调用走本地部署；
- 配置与密钥只从环境变量读取（当前实现无密钥需求）。
