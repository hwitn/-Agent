# 架构决策记录（ADR）索引

本目录记录项目所有**重大技术与架构决策**，作为可追溯的决策真相源。每条决策独立成文，后续若推翻须新建 ADR 并标记原 ADR 为 Superseded，不得直接删除历史。

## 编写规范

- 文件名：`ADR-NNNN-<短标题>.md`，编号四位递增，不复用。
- 状态：`Proposed`（提议）→ `Accepted`（已采纳）→ `Superseded`（被取代）→ `Deprecated`（弃用）。
- 每条 ADR 必须包含：背景、决策、后果（正面 + 负面）、替代方案。
- 决策一旦影响代码/数据结构，须在对应章节引用相关 ADR 编号。

## 模板

```markdown
# ADR-NNNN：<标题>

- 状态：Accepted
- 日期：YYYY-MM-DD
- 决策者：<角色>

## 背景（Context）
<为什么需要做这个决策，面临什么约束与问题>

## 决策（Decision）
<明确的决策内容>

## 替代方案（Alternatives）
<曾考虑过的其他选项及不选理由>

## 后果（Consequences）
- 正面：...
- 负面：...
- 后续动作：...
```

## 决策列表

| 编号 | 标题 | 状态 | 摘要 |
| --- | --- | --- | --- |
| [ADR-0001](./ADR-0001-项目定位与开发原则.md) | 项目定位与开发原则 | Accepted | 商业级、对接真实销售系统、避免 MVP、精细化打磨 |
| [ADR-0002](./ADR-0002-后端技术栈选型.md) | 后端技术栈选型 | Accepted | FastAPI + MySQL + SQLAlchemy + Alembic |
| [ADR-0003](./ADR-0003-向量存储策略.md) | 向量存储策略 | Accepted | Chroma + VectorStore 适配器，弃用 pgvector |
| [ADR-0004](./ADR-0004-LLM与Agent框架选型.md) | LLM 与 Agent 框架选型 | Accepted | DeepSeek + LangGraph/LangChain 主力，deepagents 按需，AgentScope Runtime 评估中 |
| [ADR-0005](./ADR-0005-鉴权与会话管理.md) | 鉴权与会话管理 | Accepted | JWT + refresh token + Redis 黑名单 |
| [ADR-0006](./ADR-0006-异步任务与缓存.md) | 异步任务与缓存 | Accepted | Celery + Redis |
| [ADR-0007](./ADR-0007-目录结构与分层.md) | 目录结构与分层 | Accepted | 单仓多模块，分层依赖单向 |
| [ADR-0008](./ADR-0008-数据建模关键决策.md) | 数据建模关键决策 | Accepted | 主键 BIGINT、staff/users 分表、配件关联表、products 主数据 |
| [ADR-0009](./ADR-0009-前后端职责划分.md) | 前后端职责划分 | Accepted | 后端只负责后端，前端 Vue 3 + Element Plus 由需求方负责 |