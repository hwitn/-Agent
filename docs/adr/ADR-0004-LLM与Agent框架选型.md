# ADR-0004：LLM 与 Agent 框架选型

- 状态：Accepted
- 日期：2026-12-16
- 决策者：需求方指定 + 项目组技术判断

## 背景（Context）

需求方指定技术栈含 LangChain、LangGraph、DeepAgent、AgentScope，并指定 LLM 为 **DeepSeek**。需要明确：各框架的职责边界，避免重叠与冲突；确认每个框架是否真的需要，防止技术栈臃肿。

本系统 Agent 特征：1 个主控（Service Desk）+ 4 个专业 Agent（Knowledge / Triage / Dispatch / SLA&Feedback），需要可控的状态机编排、工具调用审计、结构化输出校验、人工确认断点。

## 决策（Decision）

### LLM
- 默认模型 **DeepSeek**（含 chat / 可选 embedding 模型），经 **LLM 适配器抽象**接入，密钥与模型配置走 env，不硬编码。
- 适配器保证：未来可切换其他供应商，业务/Prompt 代码不改。

### Agent 框架职责划分

| 框架 | 角色 | 是否引入 | 说明 |
| --- | --- | --- | --- |
| **LangGraph** | 主控状态机编排 | 必选（主力） | 负责端到端任务流状态机、节点调度、检查点/中断恢复、人工确认断点 |
| **LangChain** | 工具/Prompt/链路抽象 | 必选（主力） | 工具封装、Prompt 模板、链路组合，与 LangGraph 同生态原生集成 |
| **deepagents**（LangChain Deep Agents SDK） | 复杂任务深度规划 | 阶段 4 按需引入 | 构建于 LangChain+LangGraph 之上，非竞品；提供规划工具、子 Agent 派生、虚拟文件系统上下文、长期记忆。用于复杂故障诊断等多步深度规划任务 |
| **AgentScope** | 多智能体可视化/运行时 | 仅评估，不引入核心编排层 | 其核心编排层与 LangGraph 重叠，**不引入**避免冲突；仅在阶段 4 评估其 **Runtime / Studio**（兼容 LangGraph）是否用于可视化调试与分布式部署 |

### 强制约束
- 编排真相源唯一：**LangGraph**。AgentScope 不得接管任务流编排。
- 模型输出不视为授权（见 ADR-0001），所有状态变更经规则引擎校验。
- 结构化输出走 Pydantic 校验 + 有限修复，失败转人工。

## 替代方案（Alternatives）

- **用 AgentScope 核心编排替代 LangGraph**：被否决，会与既定主控冲突，且生态/资料不及 LangGraph 成熟。
- **全自研编排**：被否决，重复造轮子，不可控风险高。
- **不引入 deepagents，规划用 LangGraph 自定义节点实现**：作为保底方案；若 deepagents 集成验证不顺，则退回此方案。

## 后果（Consequences）

- 正面：LangGraph/LangChain 生态成熟、风险低；deepagents 原生集成无冲突；按需引入避免臃肿。
- 负面：AgentScope 的可视化能力暂不可用（需阶段 4 评估）；多框架并存需严格划清边界（见《开发指导》与架构文档）。
- 后续动作：阶段 4 启动时先做 deepagents 与 AgentScope Runtime 的**安装与最小集成验证**，输出验证结论；若验证失败则启用保底方案并更新本 ADR 状态为 Superseded。