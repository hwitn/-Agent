# Dev_B 分工文档

> 项目：企业售后服务智能工单与客户问题解决 Agent
> 角色：后端开发者 B（合作者，个人分支 `dev-b/*`，集成分支 `xiaoyan`）
> 负责块：**块 2（数据层+工具 API 的「工单核心/知识/横切」域）** + **块 4（RAG 知识检索）**
> 协作者：Dev_A（负责块 2 的「权限/主数据/客户合同」域 + 块 3 Agent）

---

## 一、职责总览

| 块 | 负责内容 | 状态 |
| --- | --- | --- |
| 块 2 · 域二 | 工单核心 + 升级反馈 + 知识：9 张业务表 + 2 张横切表（`ticket_status_history` / `external_id_mappings`）的 ORM / 迁移 / Repository / Service / 10 个工具 API / 对应测试与种子 | ⏳ 待启动（前置：MySQL 连通 + Dev_A 先生成迁移） |
| 块 4 | RAG 知识检索：文档加载解析、分块嵌入、Chroma 向量索引、混合检索、重排与证据定位、缺失拒答 | 🔲 依赖块 2 的 `knowledge_articles` 接口 |

**核心定位**：Dev_B 是「业务流水 + 知识引擎」的负责人——管住工单从创建到关闭的全生命周期状态机、服务动作与审计、以及知识库的检索能力。

---

## 二、块 2 详细任务（域二：工单核心 / 知识 / 横切）

### 2.1 负责的数据表（9 张业务表 + 2 张横切表，共 11 张）

| 分组 | 表名 | 说明 |
| --- | --- | --- |
| 工单核心 | `service_requests` / `service_tickets` / `ticket_messages` / `ticket_assignments` / `service_actions` / `service_action_parts` | 服务请求、工单、消息、派单、服务动作、动作配件（独立关联表） |
| 升级反馈 | `ticket_escalations` / `customer_feedbacks` | 工单升级、客户反馈 |
| 知识 | `knowledge_articles` | 知识文章元数据（向量走 Chroma） |
| 横切 | `ticket_status_history` / `external_id_mappings` | 工单状态变迁（追加）、外部系统 ID 映射 |

> `ticket_status_history` 由 Dev_B 在工单状态变更时追加写入；`external_id_mappings` 由 Dev_B 提供通用 `MappingRepository`，Dev_A 调用，双方共享。

### 2.2 负责的工具 API（10 个）

| 序号 | API | 用途 | 依赖表（含跨域只读） |
| --- | --- | --- | --- |
| 2 | `create_service_request` | 报障入库（客户报障原始入口，可衍生 0/1 工单） | `service_requests` / `customers`（只读 Dev_A） |
| 3 | `classify_service_request` | 服务请求分类 | `service_requests` |
| 4 | `search_support_knowledge` | 知识检索（RAG，块 4 实现） | `knowledge_articles` / `products`（只读 Dev_A） |
| 5 | `create_ticket` | 创建工单 | `service_tickets` / `customers` / `service_contracts` / `products`（后三者只读 Dev_A） |
| 7 | `assign_ticket` | 派单 | `ticket_assignments` / `staff`（只读 Dev_A） |
| 8 | `record_service_action` | 记录服务动作（含配件） | `service_actions` / `service_action_parts` |
| 10 | `escalate_ticket` | 工单升级 | `ticket_escalations` / `service_tickets` |
| 11 | `request_customer_confirmation` | 请求客户确认 | `customer_feedbacks` / `ticket_messages` |
| 12 | `reopen_ticket` | 重开工单 | `service_tickets`（状态流转） |
| 13 | `close_ticket` | 关闭工单 | `service_tickets`（状态流转，校验前置条件） |

> `create_ticket` / `assign_ticket` / `search_support_knowledge` 需只读访问 Dev_A 域的 `customers` / `service_contracts` / `products` / `staff`，通过 Dev_A 暴露的只读 Repository 方法调用，**不跨层直连**。

### 2.3 负责的横切基础设施

| 项 | 说明 | 共享方式 |
| --- | --- | --- |
| `ticket_status_history` 表 | 工单每次状态变更追加一条记录 | Dev_B 建表 + 写入；Dev_A 不写 |
| `external_id_mappings` 表 | 外部销售系统 ID ↔ 本地 ID 映射 | Dev_B 建表 + 提供 `MappingRepository`；Dev_A 调用，**不自行写表** |
| 工单状态机 | 定义 `service_tickets` 合法状态流转（pending → assigned → processing → pending_confirmation → closed / reopened 等）与前置校验 | Dev_B 主导定义；规则引擎细节与 Dev_A 块 3 对齐（见 4.2） |

### 2.4 任务分解（对应进度标记小节）

| 小节 | Dev_B 具体产出 |
| --- | --- |
| 3a ORM 建模 | 在 `app/models/` 下新建 `ticket.py`、`knowledge.py`、`crosscutting.py` 模型文件，定义 11 张表的 ORM（`ticket_status_history` / `audit_log` 类用 `AppendOnlyMixin`） |
| 3b 迁移生成 | **后于 Dev_A**：pull Dev_A 的迁移后再 `alembic revision --autogenerate`；确保引用 Dev_A 表的外键顺序正确 |
| 3c Repository 层 | 为 11 张表各建 Repository，放在 `app/repositories/`；提供基础 CRUD + 工单状态查询 + `TicketRepository.get_ticket_created_at` / `AssignmentRepository.count_open_tickets` 等供 Dev_A 只读调用的方法 |
| 3d Service 层与业务规则 | `TicketService` / `RequestService` / `AssignmentService` / `ActionService` / `EscalationService` / `FeedbackService` / `KnowledgeService`；实现 10 个工具的业务逻辑 + 工单状态机校验（含幂等、超时先查状态、审计调用） |
| 3e 鉴权与 RBAC（应用侧） | 在自己的 10 个 API 端点上应用 Dev_A 提供的 `require_roles` 依赖；引用 Dev_A 定义的权限码常量 |
| 3f 工具 API 端点 | `api/v1/endpoints/` 下 `tickets.py`、`requests.py`、`assignments.py`、`actions.py`、`escalations.py`、`feedbacks.py`、`knowledge.py`、`tools_b.py`；注册到 `router.py` |
| 3g 测试 | 单元测试（状态机流转、业务规则）+ 集成测试（DB + 幂等 + 权限 + 跨域只读）→ 落 `tests/unit/` 与 `tests/integration/` |
| 3h 种子数据 | 示例工单/服务请求/派单/知识文章的种子脚本；`external_id_mappings` 示例映射 |

---

## 三、块 4 详细任务（RAG 知识检索）

> 依赖：块 2 的 `knowledge_articles` 接口可用 + Chroma 就绪 + DeepSeek Embedding API Key；可在块 2 末期并行启动。

| 小节 | 内容 | 产出 |
| --- | --- | --- |
| 5a 文档加载与解析 | 产品手册 / FAQ / 故障案例 / 服务政策 / SLA / 现场维修 SOP 的加载与解析（PDF/Markdown/Word），提取元数据（产品版本、合同等级、有效期） | `app/rag/loaders/` |
| 5b 分块与嵌入 | 语义分块（按章节/标题）、DeepSeek embedding、元数据打标 | `app/rag/splitters/`、`app/rag/embeddings/` |
| 5c 向量索引（Chroma） | Chroma 持久化、索引构建、按产品版本/合同等级/有效期过滤的元数据字段设计 | `app/rag/vectorstore/`（实现 `VectorStore` 适配器） |
| 5d 混合检索 | 关键词（BM25）+ 向量（Chroma）混合召回，RRF 融合 | `app/rag/retrievers/` |
| 5e 重排与证据定位 | 重排模型 / 规则重排；输出文档名、版本、章节/页码证据定位 | `app/rag/rerankers/` |
| 5f 缺失拒答 | 证据缺失 / 版本冲突 / 内容过期时拒答、追问或转人工的判定逻辑 | `app/rag/` 拒答模块 + `tests/rag/` 测试 |

---

## 四、与 Dev_A 的协作边界（关键，避免冲突）

### 4.1 共享文件约定

| 文件 | 约定 |
| --- | --- |
| `app/db/base.py` / `app/core/*` / `app/main.py` | 块 2 启动后**冻结**，改动须双方同步 |
| `app/models/__init__.py` | 已改造为**目录自动发现**，无需手动 import；如未改造，合并时各加各的行，约定放固定区域 |
| `migrations/versions/` | **严格串行**：Dev_A 先生成并推送，Dev_B pull 后再生成；禁止同时 `autogenerate` |
| `app/api/v1/router.py` | 各自的 endpoints 各自写好，合并时在 router.py 各加一行 `include_router`，约定按字母序排列 |
| `app/schemas/common.py` | 通用 DTO 冻结；领域 DTO 各建各的文件（如 `schemas/ticket.py`） |

### 4.2 跨域只读调用契约（双向）

**Dev_B → Dev_A（只读）**：
- `create_ticket` 校验客户/合同/产品有效性 → 调用 Dev_A 的 `CustomerRepository` / `ContractRepository` / `ProductRepository` 只读方法；
- `assign_ticket` 查员工技能/状态 → 调用 Dev_A 的 `StaffRepository`；
- `search_support_knowledge` 按产品过滤 → 调用 Dev_A 的 `ProductRepository`。

**Dev_A → Dev_B（只读）**：
- Dev_A 的 `check_sla_deadline` 需 `service_tickets.created_at` → Dev_B 须在 `TicketRepository` 暴露 `get_ticket_created_at(ticket_id)`；
- Dev_A 的 `recommend_assignee` 需员工当前在途工单数 → Dev_B 须在 `AssignmentRepository` 暴露 `count_open_tickets(staff_id)`。

> 原则：双方都**不直接 import 对方的 model 做查询**，只通过对方 Repository 的只读方法，保证分层单向。建议块 2 早期先对齐这 4 个跨域接口签名。

### 4.3 共享服务调用

- `AuditService.record(...)`：Dev_A 实现，Dev_B 在工单写操作中调用写审计；
- 权限码常量：Dev_A 定义，Dev_B 引用；
- 工单状态机定义：Dev_B 在 `app/services/ticket_state_machine.py` 集中定义合法流转，Dev_A 块 3 的规则引擎读取同一状态机（避免两处定义不一致）。

### 4.4 合并节奏

- 每人从 `xiaoyan` 切 `dev-a/xxx`、`dev-b/xxx` 分支；
- 合并到 `xiaoyan` 走 PR/MR，合并前 `git rebase xiaoyan` 解决冲突；
- 迁移文件是冲突高发区，**Dev_A 先生成先合，Dev_B rebase 后再生成**。

---

## 五、质量门禁（合并到 xiaoyan 前必须全绿）

1. `ruff check` 零错误；
2. `mypy --strict` 零问题（全量 27+ 文件）；
3. `pytest` 自己负责的测试全过，且不破坏对方测试（合并后跑全量）；
4. 涉及 DB 的改动：`alembic upgrade head` 能干净建库（含 Dev_A 的迁移），种子数据可导入；
5. 写操作工具：幂等、超时先查状态、审计、权限校验四项齐全并有测试覆盖；
6. 工单状态机：所有非法流转必须被拒绝并有测试覆盖。

---

## 六、交付物与验收标准

| 交付物 | 验收标准 |
| --- | --- |
| 块 2 域二 | 9 张业务表 + 2 张横切表（共 11 张）可建、10 个工具 API 可调用、工单状态机合法流转全覆盖非法全拒绝、种子数据导入成功 |
| 块 4 RAG | 固定知识集下检索召回准确、证据定位（文档名/版本/章节）正确、缺失/过期/冲突时正确拒答或转人工 |
| 文档 | 每个工具的 OpenAPI 描述准确、状态机图同步到数据库设计文档、关键规则同步到 ADR |

---

## 七、前置依赖与风险

- **MySQL 连通**（当前阻塞）：根目录 `.env` 的 `MYSQL_PASSWORD` 未加载导致 `using password: NO`，修复前无法建表/跑集成测试；
- **Dev_A 迁移先行**：Dev_B 的表有外键引用 Dev_A 的 `customers` / `staff` / `products`，必须等 Dev_A 迁移合并到 `xiaoyan` 后再生成自己的迁移，否则外键找不到引用表；
- **DeepSeek Embedding / API Key**：块 4 启动前需就绪；
- **Chroma 存储位置**：向量库本地持久化路径需在配置中明确（建议项目外独立目录，不入库）；
- **与 Dev_A 的接口契约**：`create_ticket` / `assign_ticket` / `search_support_knowledge` 的跨域只读 Repository 方法需 Dev_A 优先提供，建议块 2 早期双方对齐。