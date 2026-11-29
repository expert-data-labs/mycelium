"""Tree rules for topics inside a graph. Pure functions: plain data in, plain data out.

The storage layer supplies the facts (a node, its new parent, the new parent's ancestor chain,
a subtree); these functions decide what is allowed and what should change. That keeps the
rules trivially unit-testable and makes the backend, not the UI, the source of truth.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


@dataclass(frozen=True, slots=True)
class NodeRef:
    id: UUID
    graph_id: UUID
    parent_id: UUID | None
    title: str = ""


class TreeRuleViolation(Exception):
    """A requested change would break a tree invariant. `code` is stable for clients."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def validate_reparent(
    node: NodeRef,
    new_parent: NodeRef | None,
    new_parent_chain: Collection[UUID],
) -> None:
    """Raise TreeRuleViolation unless `node` may move under `new_parent`.

    `new_parent_chain` is the ids from the root down to `new_parent`, inclusive. Moving a node
    under any node in its own subtree would create a cycle, and that is exactly the case where
    `node.id` appears in the new parent's ancestor chain. `None` means "make it a root".
    """
    if new_parent is None:
        return
    if new_parent.id == node.id:
        raise TreeRuleViolation("self_parent", f'"{node.title}" can\'t be its own parent.')
    if new_parent.graph_id != node.graph_id:
        raise TreeRuleViolation(
            "cross_graph",
            f'"{new_parent.title}" is in a different graph. '
            "A topic's parent must be in the same graph.",
        )
    if node.id in new_parent_chain:
        raise TreeRuleViolation(
            "cycle",
            f'Can\'t move "{node.title}" under "{new_parent.title}", '
            f'because "{new_parent.title}" is inside "{node.title}".',
        )


class DeleteMode(StrEnum):
    PROMOTE = "promote"  # children move up to the deleted node's parent
    CASCADE = "cascade"  # the whole subtree is deleted


@dataclass(frozen=True, slots=True)
class DeletePlan:
    delete_ids: frozenset[UUID]
    promote_ids: frozenset[UUID]
    new_parent_id: UUID | None


def plan_delete(
    target: NodeRef,
    descendants: Mapping[UUID, UUID | None],
    mode: DeleteMode,
) -> DeletePlan:
    """Decide which nodes to delete and which children to re-attach.

    `descendants` maps every node below `target` (not including it) to its parent id.
    Promoted children go to `target.parent_id`; if `target` was a root they become roots.
    """
    if target.id in descendants:
        raise ValueError("descendants must not include the target itself")

    if mode is DeleteMode.CASCADE:
        return DeletePlan(
            delete_ids=frozenset({target.id, *descendants}),
            promote_ids=frozenset(),
            new_parent_id=target.parent_id,
        )

    children = frozenset(node_id for node_id, parent in descendants.items() if parent == target.id)
    return DeletePlan(
        delete_ids=frozenset({target.id}),
        promote_ids=children,
        new_parent_id=target.parent_id,
    )
