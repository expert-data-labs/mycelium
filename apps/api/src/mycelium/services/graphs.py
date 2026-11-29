from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mycelium.db.models import Graph, Node
from mycelium.services.errors import NotFoundError


async def get_graph(
    session: AsyncSession, graph_id: UUID, owner_id: UUID, *, lock: bool = False
) -> Graph:
    """Load a graph the owner can see. `lock=True` takes a row lock (SELECT ... FOR UPDATE).

    Structural changes (re-parent, delete) lock the graph row first, so two concurrent moves
    in the same graph run one after the other. Without that, "A under B" and "B under A" could
    each pass the cycle check on their own snapshot and together create a cycle.
    """
    stmt = select(Graph).where(Graph.id == graph_id, Graph.owner_id == owner_id)
    if lock:
        stmt = stmt.with_for_update()
    graph = (await session.execute(stmt)).scalar_one_or_none()
    if graph is None:
        raise NotFoundError("graph", graph_id)
    return graph


async def list_graphs(session: AsyncSession, owner_id: UUID) -> list[Graph]:
    stmt = select(Graph).where(Graph.owner_id == owner_id).order_by(Graph.created_at)
    return list((await session.execute(stmt)).scalars())


async def create_graph(session: AsyncSession, owner_id: UUID, title: str) -> Graph:
    graph = Graph(owner_id=owner_id, title=title)
    session.add(graph)
    await session.commit()
    await session.refresh(graph)
    return graph


async def rename_graph(session: AsyncSession, graph_id: UUID, owner_id: UUID, title: str) -> Graph:
    graph = await get_graph(session, graph_id, owner_id)
    graph.title = title
    await session.commit()
    await session.refresh(graph)
    return graph


async def delete_graph(session: AsyncSession, graph_id: UUID, owner_id: UUID) -> None:
    graph = await get_graph(session, graph_id, owner_id)
    await session.delete(graph)  # nodes go with it (ON DELETE CASCADE)
    await session.commit()


async def graph_with_nodes(
    session: AsyncSession, graph_id: UUID, owner_id: UUID
) -> tuple[Graph, list[Node]]:
    graph = await get_graph(session, graph_id, owner_id)
    stmt = select(Node).where(Node.graph_id == graph_id).order_by(Node.created_at)
    return graph, list((await session.execute(stmt)).scalars())
