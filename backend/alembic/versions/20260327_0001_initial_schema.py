"""initial schema

Revision ID: 20260327_0001
Revises:
Create Date: 2026-03-27 15:00:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20260327_0001"
down_revision: str | None = None
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


conversation_state = sa.Enum(
    "ATENDIMENTO",
    "AGENDAMENTO",
    "ENCERRADA",
    name="conversation_state",
    native_enum=False,
)
conversation_end_reason = sa.Enum(
    "HANDOFF_HUMAN",
    "HANDOFF_SECTOR",
    "FINANCING_SENT",
    "USER_CANCELLED",
    "COMPLETED",
    name="conversation_end_reason",
    native_enum=False,
)
conversation_channel = sa.Enum(
    "WEBCHAT",
    "WHATSAPP",
    "INSTAGRAM",
    name="conversation_channel",
    native_enum=False,
)
message_author = sa.Enum(
    "CLIENT",
    "AI",
    "SYSTEM",
    name="message_author",
    native_enum=False,
)
message_content_type = sa.Enum(
    "TEXT",
    name="message_content_type",
    native_enum=False,
)
processing_cycle_status = sa.Enum(
    "PENDING",
    "RUNNING",
    "COMPLETED",
    "FAILED",
    name="processing_cycle_status",
    native_enum=False,
)
agent_run_status = sa.Enum(
    "PENDING",
    "COMPLETED",
    "FAILED",
    name="agent_run_status",
    native_enum=False,
)


def upgrade() -> None:
    op.create_table(
        "contacts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "conversations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("contact_id", sa.String(length=36), nullable=False),
        sa.Column("state", conversation_state, nullable=False),
        sa.Column("ai_active", sa.Boolean(), nullable=False),
        sa.Column("channel", conversation_channel, nullable=False),
        sa.Column("end_reason", conversation_end_reason, nullable=True),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conversations_contact_id", "conversations", ["contact_id"])

    op.create_table(
        "messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("author", message_author, nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_type", message_content_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"])

    op.create_table(
        "conversation_context",
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("fifo_messages_json", sa.JSON(), nullable=False),
        sa.Column("message_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"]),
        sa.PrimaryKeyConstraint("conversation_id"),
    )

    op.create_table(
        "evolution_list",
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("data_json", sa.JSON(), nullable=False),
        sa.Column("active_chunks_json", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"]),
        sa.PrimaryKeyConstraint("conversation_id"),
    )

    op.create_table(
        "processing_cycles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("status", processing_cycle_status, nullable=False),
        sa.Column("score_updated", sa.Boolean(), nullable=False),
        sa.Column("list_info_updated", sa.Boolean(), nullable=False),
        sa.Column("maestro_ran", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_processing_cycles_conversation_id", "processing_cycles", ["conversation_id"])

    op.create_table(
        "maestro_outputs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("cycle_id", sa.String(length=36), nullable=True),
        sa.Column("command", sa.String(length=100), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("raw_output", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"]),
        sa.ForeignKeyConstraint(["cycle_id"], ["processing_cycles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_maestro_outputs_conversation_id", "maestro_outputs", ["conversation_id"])

    op.create_table(
        "agent_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("agent_name", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=50), nullable=True),
        sa.Column("input_snapshot", sa.JSON(), nullable=False),
        sa.Column("output_snapshot", sa.JSON(), nullable=True),
        sa.Column("status", agent_run_status, nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_runs_conversation_id", "agent_runs", ["conversation_id"])


def downgrade() -> None:
    op.drop_index("ix_agent_runs_conversation_id", table_name="agent_runs")
    op.drop_table("agent_runs")
    op.drop_index("ix_maestro_outputs_conversation_id", table_name="maestro_outputs")
    op.drop_table("maestro_outputs")
    op.drop_index("ix_processing_cycles_conversation_id", table_name="processing_cycles")
    op.drop_table("processing_cycles")
    op.drop_table("evolution_list")
    op.drop_table("conversation_context")
    op.drop_index("ix_messages_conversation_id", table_name="messages")
    op.drop_table("messages")
    op.drop_index("ix_conversations_contact_id", table_name="conversations")
    op.drop_table("conversations")
    op.drop_table("contacts")
