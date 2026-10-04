from uuid import UUID

from fastapi import APIRouter, status

from mycelium.api.deps import OwnerDep, SessionDep
from mycelium.api.errors import ERROR_RESPONSES, TREE_ERROR_RESPONSES
from mycelium.api.schemas import (
    GraphCreate,
    GraphNodesOut,
    GraphOut,
    GraphUpdate,
    NodeCreate,
    NodeOut,
)
from mycelium.services import graphs as graph_service
from mycelium.services import nodes as node_service

router = APIRouter(prefix="/graphs", tags=["graphs"])


@router.get("", operation_id="listGraphs")
async def list_graphs(session: SessionDep, owner_id: OwnerDep) -> list[GraphOut]:
    graphs = await graph_service.list_graphs(session, owner_id)
    return [GraphOut.model_validate(g) for g in graphs]


@router.post("", operation_id="createGraph", status_code=status.HTTP_201_CREATED)
async def create_graph(body: GraphCreate, session: SessionDep, owner_id: OwnerDep) -> GraphOut:
    graph = await graph_service.create_graph(session, owner_id, body.title)
    return GraphOut.model_validate(graph)


@router.patch("/{graph_id}", operation_id="renameGraph", responses=ERROR_RESPONSES)
async def rename_graph(
    graph_id: UUID, body: GraphUpdate, session: SessionDep, owner_id: OwnerDep
) -> GraphOut:
    graph = await graph_service.rename_graph(session, graph_id, owner_id, body.title)
    return GraphOut.model_validate(graph)


@router.delete(
    "/{graph_id}",
    operation_id="deleteGraph",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=ERROR_RESPONSES,
)
async def delete_graph(graph_id: UUID, session: SessionDep, owner_id: OwnerDep) -> None:
    await graph_service.delete_graph(session, graph_id, owner_id)


@router.get("/{graph_id}/nodes", operation_id="getGraphNodes", responses=ERROR_RESPONSES)
async def get_graph_nodes(graph_id: UUID, session: SessionDep, owner_id: OwnerDep) -> GraphNodesOut:
    graph, nodes = await graph_service.graph_with_nodes(session, graph_id, owner_id)
    return GraphNodesOut(
        graph=GraphOut.model_validate(graph),
        nodes=[NodeOut.model_validate(n) for n in nodes],
    )


@router.post(
    "/{graph_id}/nodes",
    operation_id="createNode",
    status_code=status.HTTP_201_CREATED,
    responses=TREE_ERROR_RESPONSES,
)
async def create_node(
    graph_id: UUID, body: NodeCreate, session: SessionDep, owner_id: OwnerDep
) -> NodeOut:
    node = await node_service.create_node(
        session,
        graph_id,
        owner_id,
        node_service.NewNode(**body.model_dump()),
    )
    return NodeOut.model_validate(node)
