from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from mycelium.db import tree_queries
from mycelium.db.models import Node
from mycelium.domain.tree import (
    DeleteMode,
    DeletePlan,
    NodeRef,
    TreeRuleViolation,
    plan_delete,
    validate_reparent,
)
from mycelium.services.errors import NotFoundError
from mycelium.services.graphs import get_graph


def _ref(node: Node) -> NodeRef:
    return NodeRef(id=node.id, graph_id=node.graph_id, parent_id=node.parent_id, title=node.title)


async def get_node(session: AsyncSession, node_id: UUID, owner_id: UUID) -> Node:
    stmt = select(Node).where(Node.id == node_id, Node.owner_id == owner_id)
    node = (await session.execute(stmt)).scalar_one_or_none()
    if node is None:
        raise NotFoundError("node", node_id)
    return node


@dataclass(frozen=True, slots=True)
class NewNode:
    title: str
    description: str = ""
    parent_id: UUID | None = None
    pos_x: float | None = None
    pos_y: float | None = None


async def create_node(session: AsyncSession, graph_id: UUID, owner_id: UUID, data: NewNode) -> Node:
    await get_graph(session, graph_id, owner_id)
    if data.parent_id is not None:
        parent = await get_node(session, data.parent_id, owner_id)
        if parent.graph_id != graph_id:
            raise TreeRuleViolation(
                "cross_graph",
                f'"{parent.title}" is in a different graph. '
                "A topic's parent must be in the same graph.",
            )
    node = Node(
        graph_id=graph_id,
        owner_id=owner_id,
        parent_id=data.parent_id,
        title=data.title,
        description=data.description,
        pos_x=data.pos_x,
        pos_y=data.pos_y,
    )
    session.add(node)
    await session.commit()
    await session.refresh(node)
    return node


_SIMPLE_FIELDS = frozenset({"title", "description", "pos_x", "pos_y"})


async def update_node(
    session: AsyncSession, node_id: UUID, owner_id: UUID, changes: dict[str, Any]
) -> Node:
    """Apply only the fields present in `changes`. `parent_id: None` makes the node a root."""
    node = await get_node(session, node_id, owner_id)

    if "parent_id" in changes:
        # Lock the graph, then re-read the node so the check runs on current data.
        await get_graph(session, node.graph_id, owner_id, lock=True)
        await session.refresh(node)
        new_parent_id: UUID | None = changes["parent_id"]
        new_parent: Node | None = None
        chain: list[UUID] = []
        if new_parent_id is not None:
            new_parent = await get_node(session, new_parent_id, owner_id)
            chain = await tree_queries.ancestor_chain(session, new_parent_id)
        validate_reparent(_ref(node), _ref(new_parent) if new_parent else None, chain)
        node.parent_id = new_parent_id

    for field in _SIMPLE_FIELDS & changes.keys():
        setattr(node, field, changes[field])

    await session.commit()
    await session.refresh(node)
    return node


async def delete_node(
    session: AsyncSession, node_id: UUID, owner_id: UUID, mode: DeleteMode
) -> DeletePlan:
    node = await get_node(session, node_id, owner_id)
    await get_graph(session, node.graph_id, owner_id, lock=True)
    await session.refresh(node)

    subtree = await tree_queries.descendants(session, node.id)
    plan = plan_delete(_ref(node), subtree, mode)

    if plan.promote_ids:
        await session.execute(
            update(Node)
            .where(Node.id.in_(plan.promote_ids))
            .values(parent_id=plan.new_parent_id)
            .execution_options(synchronize_session=False)
        )
    await session.execute(
        delete(Node)
        .where(Node.id.in_(plan.delete_ids))
        .execution_options(synchronize_session=False)
    )
    await session.commit()
    return plan
