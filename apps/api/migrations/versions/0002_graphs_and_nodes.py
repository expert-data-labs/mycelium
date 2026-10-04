"""Users, graphs and nodes; seed the single owner.

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-04
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Matches Settings.default_user_id. v1 is single-user; owner_id is there for later.
DEFAULT_USER_ID = "00000000-0000-0000-0000-000000000001"


def _timestamps() -> list[sa.Column[Any]]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
    )

    op.create_table(
        "graphs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_graphs"),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_graphs_owner_id_users", ondelete="CASCADE"
        ),
    )
    op.create_index("ix_graphs_owner_id", "graphs", ["owner_id"])

    op.create_table(
        "nodes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("graph_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("pos_x", sa.Float(), nullable=True),
        sa.Column("pos_y", sa.Float(), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_nodes"),
        sa.UniqueConstraint("graph_id", "id", name="uq_nodes_graph_id_id"),
        sa.ForeignKeyConstraint(
            ["graph_id"], ["graphs.id"], name="fk_nodes_graph_id_graphs", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_nodes_owner_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["graph_id", "parent_id"],
            ["nodes.graph_id", "nodes.id"],
            name="fk_nodes_parent_same_graph",
        ),
        sa.CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_nodes_not_own_parent"),
    )
    op.create_index("ix_nodes_graph_id", "nodes", ["graph_id"])
    op.create_index("ix_nodes_parent_id", "nodes", ["parent_id"])

    op.execute(f"INSERT INTO users (id, display_name) VALUES ('{DEFAULT_USER_ID}', 'Owner')")


def downgrade() -> None:
    op.drop_table("nodes")
    op.drop_table("graphs")
    op.drop_table("users")
