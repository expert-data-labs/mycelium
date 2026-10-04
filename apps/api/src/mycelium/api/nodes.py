from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from mycelium.api.deps import OwnerDep, SessionDep
from mycelium.api.errors import TREE_ERROR_RESPONSES
from mycelium.api.schemas import DeleteNodeOut, NodeOut, NodeUpdate
from mycelium.domain.tree import DeleteMode
from mycelium.services import nodes as node_service

router = APIRouter(prefix="/nodes", tags=["nodes"])


@router.patch("/{node_id}", operation_id="updateNode", responses=TREE_ERROR_RESPONSES)
async def update_node(
    node_id: UUID, body: NodeUpdate, session: SessionDep, owner_id: OwnerDep
) -> NodeOut:
    """Rename, edit the description, move on the canvas, or re-parent (cycle-checked)."""
    changes = body.model_dump(include=body.model_fields_set)
    node = await node_service.update_node(session, node_id, owner_id, changes)
    return NodeOut.model_validate(node)


@router.delete("/{node_id}", operation_id="deleteNode", responses=TREE_ERROR_RESPONSES)
async def delete_node(
    node_id: UUID,
    session: SessionDep,
    owner_id: OwnerDep,
    children: Annotated[
        DeleteMode,
        Query(description="promote: move children up to this node's parent. cascade: delete them."),
    ],
) -> DeleteNodeOut:
    plan = await node_service.delete_node(session, node_id, owner_id, children)
    return DeleteNodeOut(
        deleted_ids=sorted(plan.delete_ids),
        promoted_ids=sorted(plan.promote_ids),
        new_parent_id=plan.new_parent_id,
    )
