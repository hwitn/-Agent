"""Agent 工具调用事件模型（11.22 agent_tool_events，仅追加表）。

全链路可还原的核心。禁止 UPDATE / DELETE。
``ticket_id`` 不建外键（事件可在工单创建前产生，且需高吞吐写入）。
"""

from datetime import datetime

from sqlalchemy import Boolean, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, UTC_DATETIME, AppendOnlyMixin, Base, PKeyMixin


class AgentToolEvent(Base, PKeyMixin, AppendOnlyMixin):
    """Agent 工具调用事件。"""

    __tablename__ = "agent_tool_events"
    __table_args__ = (
        Index("idx_agent_tool_events_ticket_created", "ticket_id", "created_at"),
        Index("idx_agent_tool_events_trace_id", "trace_id"),
        Index("idx_agent_tool_events_tool_status", "tool_name", "execution_status"),
    )

    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    ticket_id: Mapped[int | None] = mapped_column(PK_BIGINT, nullable=True)
    agent_name: Mapped[str] = mapped_column(String(32), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    input_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    rule_check_result: Mapped[str | None] = mapped_column(String(16), nullable=True)
    rule_check_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    execution_status: Mapped[str] = mapped_column(String(16), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    human_in_loop: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
