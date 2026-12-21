# Dev_A 分工文档

> 项目：企业售后服务智能工单与客户问题解决 Agent
> 角色：后端开发者 A（合作者，个人分支 `dev-a/*`，集成分支 `xiaoyan`）
> 负责块：**块 2（数据层+工具 API 的「权限/主数据/客户合同」域）** + **块 3（Agent 智能编排）**
> 协作者：Dev_B（负责块 2 的「工单/知识/横切」域 + 块 4 RAG）

---

## 一、职责总览

| 块 | 负责内容 | 状态 |
| --- | --- | --- |
| 块 2 · 域一 | 权限与主数据 + 客户合同：10 张业务表 + 2 张横切表（`audit_log` / `agent_tool_events`）的 ORM / 迁移 / Repository / Service / 3 个工具 API / RBAC 落地 / 对应测试与种子 | ⏳ 待启动（前置：MySQL 连通） |
| 块 3 | Agent 智能编排：状态图、主控、4 子 Agent、规则引擎、工具封装与审计链、LangGraph 联调 | 🔲 依赖块 2 |

**核心定位**：Dev_A 是「数据准入 + 智能大脑」的负责人——管住谁能进系统（RBAC）、客户与合同的真实数据、以及 Agent 如何思考与调度工具。

---

## 二、块 2 详细任务（域一：权限 / 主数据 / 客户合同）

### 2.1 负责的业务数据表（10 张）

| 分组 | 表名 | 说明 |
| --- | --- | --- |
| 权限 | `roles` / `permissions` / `role_permissions` | RBAC 三表 |
| 用户与人员 | `users` / `user_roles` / `staff` | 登录账号、用户角色、员工主数据 |
| 主数据 | `products` | 产品主数据（对接销售系统预留） |
| 客户与合同 | `customers` / `sla_policies` / `service_contracts` | 客户、SLA 策略、服务合同 |

### 2.2 负责的工具 API（3 个）

> 原工具 2 `get_service_contract`（合同查询）已确认由 `identify_customer` 返回的合同列表覆盖，不再单独暴露端点；其名额由 Dev_B 的 `create_service_request`（报障入库）替代，工具总数仍为 13（Dev_A 3 + Dev_B 10）。

| 序号 | API | 用途 | 依赖表 |
| --- | --- | --- | --- |
| 1 | `identify_customer` | 客户识别（按手机号/合同号/名称，含其合同列表） | `customers` / `service_contracts` |
| 2 | `check_sla_deadline` | 检查 SLA 时限（基于合同与工单创建时间） | `sla_policies` / `service_contracts` / `service_tickets`（只读 Dev_B 表） |
| 3 | `recommend_assignee` | 推荐处理人（基于技能、负载、区域） | `staff` / `ticket_assignments`（只读 Dev_B 表） |

> `check_sla_deadline` 与 `recommend_assignee` 需只读访问 Dev_B 域的 `service_tickets` / `ticket_assignments`，通过 Dev_B 暴露的只读 Repository 方法调用，**不跨层直连**。

### 2.3 负责的横切基础设施

| 项 | 说明 | 共享方式 |
| --- | --- | --- |
| RBAC 落地（小节 3e） | `users` 认证、JWT 签发/刷新、`require_roles` 依赖、角色权限中间件 | Dev_A 主导实现；Dev_B 在自己的 API 上直接引用 `require_roles` 装饰 |
| `audit_log` 表 | 全系统审计日志 | Dev_A 建表 + 提供 `AuditService.record()` 工具；Dev_B 调用，**不自行写表** |
| `agent_tool_events` 表 | Agent 工具调用事件（块 3 写入） | Dev_A 建表，块 3 由 Dev_A 写入；Dev_B 不写 |

### 2.4 任务分解（对应进度标记小节）

| 小节 | Dev_A 具体产出 |
| --- | --- |
| 3a ORM 建模 | 在 `app/models/` 下新建 `rbac.py`、`staff.py`、`products.py`、`customer.py` 四个模型文件，定义 9 张表的 ORM（继承 `PKeyMixin` + `AuditMixin`） |
| 3b 迁移生成 | **先于 Dev_B** 生成 Alembic 迁移：`alembic revision --autogenerate`，提交后通知 Dev_B pull；确保无外键顺序冲突（Dev_A 的表多为被引用方，先生成合理） |
| 3c Repository 层 | 为 9 张表各建 Repository，放在 `app/repositories/`；提供基础 CRUD + 领域查询（如 `CustomerRepository.find_by_phone`） |
| 3d Service 层与业务规则 | `AuthService` / `UserService` / `CustomerService` / `ContractService` / `SlaService` / `StaffService`；实现 3 个工具的业务逻辑（含幂等、超时先查状态、审计调用） |
| 3e 鉴权与 RBAC | 登录/登出/刷新端点、JWT 双 token + Redis 黑名单、`require_roles` 集成到 FastAPI 依赖；定义权限码常量（与 `permissions` 种子一致） |
| 3f 工具 API 端点 | `api/v1/endpoints/` 下 `auth.py`、`customers.py`（`identify_customer`），并在 `tickets.py` 中贡献 `check_sla_deadline` / `recommend_assignee` 两个只读端点；注册到 `router.py` |
| 3g 测试 | 单元测试（Service 业务规则）+ 集成测试（DB + 幂等 + RBAC 权限校验）→ 落 `tests/unit/` 与 `tests/integration/` |
| 3h 种子数据 | 角色/权限/管理员账号/SLA 策略/示例产品的种子脚本，放在 `app/db/` 或独立 seed 模块 |

---

## 三、块 3 详细任务（Agent 智能编排）

> 依赖：块 2 的 13 个工具 API 全部可调用（可先用 mock 并行启动，联调时切真实）。

| 小节 | 内容 | 产出 |
| --- | --- | --- |
| 4a Agent 状态与图定义 | 定义 LangGraph `State`（工单上下文、对话历史、工具结果、决策轨迹）、节点/边、状态机；人工确认断点 | `app/agents/graph.py`、`app/agents/state.py` |
| 4b 主控 Service Desk Agent | 意图识别、路由到子 Agent、汇总回复、工具调用决策、人工接管判断 | `app/agents/agents/service_desk.py` |
| 4c 4 个专业子 Agent | Knowledge / Triage / Dispatch / SLA&Feedback，各负其责，结构化输出校验 | `app/agents/agents/*.py` |
| 4d 业务规则引擎 | 集中式规则：SLA 判定、派单策略、升级阈值、状态流转前置校验；**规则可配置、可审计** | `app/agents/rules/` |
| 4e 工具封装与审计链 | 把 13 个工具 API 封装为 LangChain Tool；每步调用写 `agent_tool_events`（trace_id / agent / tool / 输入摘要 / 输出摘要 / 规则校验 / 结果 / 耗时） | `app/agents/tools/` |
| 4f LangGraph 编排与联调 | 图编译、端到端对话联调、固定种子数据可复现、SSE 流式输出对接预留 | `app/agents/` 集成 + `tests/agents/` 测试 |

---

## 四、与 Dev_B 的协作边界（关键，避免冲突）

### 4.1 共享文件约定

| 文件 | 约定 |
| --- | --- |
| `app/db/base.py` / `app/core/*` / `app/main.py` | 块 2 启动后**冻结**，改动须双方同步 |
| `app/models/__init__.py` | 已改造为**目录自动发现**，无需手动 import（见下）；如未改造，合并时各加各的行，约定放固定区域 |
| `migrations/versions/` | **严格串行**：Dev_A 先生成并推送，Dev_B pull 后再生成；禁止同时 `autogenerate` |
| `app/api/v1/router.py` | 各自的 endpoints 各自写好，合并时在 router.py 各加一行 `include_router`，约定按字母序排列 |
| `app/schemas/common.py` | 通用 DTO 冻结；领域 DTO 各建各的文件（如 `schemas/customer.py`） |

### 4.2 跨域只读调用契约

Dev_A 的 `check_sla_deadline` / `recommend_assignee` 需读 Dev_B 表：
- Dev_B 须在 `TicketRepository` / `AssignmentRepository` 暴露**只读查询方法**（如 `get_ticket_created_at(ticket_id)`、`count_open_tickets(staff_id)`）；
- Dev_A 通过依赖注入调用这些 Repository，**不直接 import Dev_B 的 model 做查询**，保证分层单向。

### 4.3 共享服务调用

- `AuditService.record(actor, action, target, detail)`：Dev_A 实现，Dev_B 调用写审计；
- 权限码常量（`PERM_CREATE_TICKET` 等）：Dev_A 在 `app/core/constants.py` 定义并与种子同步，Dev_B 引用。

### 4.4 合并节奏

- 每人从 `xiaoyan` 切 `dev-a/xxx`、`dev-b/xxx` 分支；
- 合并到 `xiaoyan` 走 PR/MR，合并前 `git rebase xiaoyan` 解决冲突；
- 迁移文件是冲突高发区，**谁先生成谁先合**，另一方 rebase 后再生成。

---

## 五、质量门禁（合并到 xiaoyan 前必须全绿）

1. `ruff check` 零错误；
2. `mypy --strict` 零问题（全量 27+ 文件）；
3. `pytest` 自己负责的测试全过，且不破坏对方测试（合并后跑全量）；
4. 涉及 DB 的改动：`alembic upgrade head` 能干净建库，种子数据可导入；
5. 写操作工具：幂等、超时先查状态、审计、权限校验四项齐全并有测试覆盖。

---

## 六、交付物与验收标准

| 交付物 | 验收标准 |
| --- | --- |
| 块 2 域一 | 10 张业务表 + 2 张横切表可建、3 个工具 API 可调用、RBAC 能正确放行/拒绝、种子数据导入成功 |
| 块 3 Agent | 固定种子下对话端到端可复现、工具调用审计链完整可查、状态机无卡死、人工确认断点生效 |
| 文档 | 每个工具的 OpenAPI 描述准确、关键规则同步到 ADR |

---

## 七、前置依赖与风险

- **MySQL 连通**（当前阻塞）：根目录 `.env` 的 `MYSQL_PASSWORD` 未加载导致 `using password: NO`，修复前无法建表/跑集成测试；
- **DeepSeek API Key**：块 3 启动前需就绪；
- **与 Dev_B 的接口契约**：`check_sla_deadline` / `recommend_assignee` 的只读 Repository 方法需 Dev_B 优先提供，建议块 2 早期双方先对齐这两个接口签名。