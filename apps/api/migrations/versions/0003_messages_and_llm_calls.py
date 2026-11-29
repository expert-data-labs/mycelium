"""Chat messages and the LLM call log (M2).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # One row per call to a model, finished or failed (ADR 0003 §4). Kept when its node is
    # deleted (node_id becomes NULL) so cost and reliability history survives for M7.
    op.create_table(
        "llm_calls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.Uuid(), nullable=True),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("context_bundle", postgresql.JSONB(), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("first_token_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_llm_calls"),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_llm_calls_owner_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["node_id"], ["nodes.id"], name="fk_llm_calls_node_id_nodes", ondelete="SET NULL"
        ),
        sa.CheckConstraint("purpose IN ('chat', 'summary')", name="ck_llm_calls_purpose"),
        sa.CheckConstraint("status IN ('ok', 'error')", name="ck_llm_calls_status"),
    )
    op.create_index("ix_llm_calls_node_id", "llm_calls", ["node_id"])
    op.create_index("ix_llm_calls_created_at", "llm_calls", ["created_at"])

    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.Uuid(), nullable=False),
        # Strict order within a node: a user message and its reply share created_at (ADR 0003 §7).
        sa.Column("seq", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("llm_call_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_messages"),
        sa.ForeignKeyConstraint(
            ["node_id"], ["nodes.id"], name="fk_messages_node_id_nodes", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["llm_call_id"],
            ["llm_calls.id"],
            name="fk_messages_llm_call_id_llm_calls",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint("role IN ('user', 'assistant', 'seed')", name="ck_messages_role"),
    )
    op.create_index("ix_messages_node_id_seq", "messages", ["node_id", "seq"])


def downgrade() -> None:
    op.drop_table("messages")
    op.drop_table("llm_calls")
