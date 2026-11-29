"""Recursive CTEs over the node tree (ARCHITECTURE §3).

Both queries use Postgres 14+'s CYCLE clause as a seatbelt: even if a cycle somehow got into
the data, the recursion stops instead of running forever.
"""

from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import Uuid

_ANCESTOR_CHAIN = text(
    """
    WITH RECURSIVE chain(id, parent_id, depth) AS (
        SELECT id, parent_id, 0 FROM nodes WHERE id = :node_id
        UNION ALL
        SELECT n.id, n.parent_id, c.depth + 1
        FROM nodes n JOIN chain c ON n.id = c.parent_id
    ) CYCLE id SET is_cycle USING path
    SELECT id FROM chain WHERE NOT is_cycle ORDER BY depth DESC
    """
).bindparams(bindparam("node_id", type_=Uuid))

_DESCENDANTS = text(
    """
    WITH RECURSIVE subtree(id, parent_id) AS (
        SELECT id, parent_id FROM nodes WHERE parent_id = :node_id
        UNION ALL
        SELECT n.id, n.parent_id
        FROM nodes n JOIN subtree s ON n.parent_id = s.id
    ) CYCLE id SET is_cycle USING path
    SELECT id, parent_id FROM subtree WHERE NOT is_cycle
    """
).bindparams(bindparam("node_id", type_=Uuid))


async def ancestor_chain(session: AsyncSession, node_id: UUID) -> list[UUID]:
    """Ids from the root down to `node_id`, inclusive. Empty if the node doesn't exist."""
    result = await session.execute(_ANCESTOR_CHAIN, {"node_id": node_id})
    return [row.id for row in result]


async def descendants(session: AsyncSession, node_id: UUID) -> dict[UUID, UUID | None]:
    """Every node below `node_id` (not including it), mapped to its parent id."""
    result = await session.execute(_DESCENDANTS, {"node_id": node_id})
    return {row.id: row.parent_id for row in result}
