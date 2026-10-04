"""Unit tests for domain/tree.py. No database: the tree is plain data.

Fixture tree (graph G):

    Distributed Systems
    ├── Kafka
    │   └── Consumer Groups
    └── Consensus
        └── Raft
"""

from uuid import UUID, uuid4

import pytest

from mycelium.domain.tree import (
    DeleteMode,
    NodeRef,
    TreeRuleViolation,
    plan_delete,
    validate_reparent,
)

G = uuid4()
OTHER_G = uuid4()

DS = NodeRef(uuid4(), G, None, "Distributed Systems")
KAFKA = NodeRef(uuid4(), G, DS.id, "Kafka")
CG = NodeRef(uuid4(), G, KAFKA.id, "Consumer Groups")
CONSENSUS = NodeRef(uuid4(), G, DS.id, "Consensus")
RAFT = NodeRef(uuid4(), G, CONSENSUS.id, "Raft")
ALL = {n.id: n for n in (DS, KAFKA, CG, CONSENSUS, RAFT)}


def chain(node: NodeRef) -> list[UUID]:
    """Root -> node inclusive, the same shape the ancestor CTE returns."""
    out: list[UUID] = []
    current: NodeRef | None = node
    while current is not None:
        out.append(current.id)
        current = ALL.get(current.parent_id) if current.parent_id else None
    return out[::-1]


def subtree(node: NodeRef) -> dict[UUID, UUID | None]:
    """Everything below node, the same shape the descendants CTE returns."""
    out: dict[UUID, UUID | None] = {}
    frontier = [node.id]
    while frontier:
        parent = frontier.pop()
        for n in ALL.values():
            if n.parent_id == parent:
                out[n.id] = n.parent_id
                frontier.append(n.id)
    return out


# ---------------------------------------------------------------- validate_reparent


class TestValidateReparent:
    def test_move_to_another_branch_is_allowed(self) -> None:
        validate_reparent(RAFT, KAFKA, chain(KAFKA))

    def test_make_root_is_allowed(self) -> None:
        validate_reparent(RAFT, None, [])

    def test_move_under_current_parent_is_a_no_op_and_allowed(self) -> None:
        validate_reparent(RAFT, CONSENSUS, chain(CONSENSUS))

    def test_own_parent_is_rejected(self) -> None:
        with pytest.raises(TreeRuleViolation) as err:
            validate_reparent(RAFT, RAFT, chain(RAFT))
        assert err.value.code == "self_parent"

    def test_direct_child_is_rejected(self) -> None:
        with pytest.raises(TreeRuleViolation) as err:
            validate_reparent(CONSENSUS, RAFT, chain(RAFT))
        assert err.value.code == "cycle"

    def test_deep_descendant_is_rejected(self) -> None:
        with pytest.raises(TreeRuleViolation) as err:
            validate_reparent(DS, CG, chain(CG))
        assert err.value.code == "cycle"
        assert "Distributed Systems" in err.value.message
        assert "Consumer Groups" in err.value.message

    def test_parent_in_another_graph_is_rejected(self) -> None:
        foreign = NodeRef(uuid4(), OTHER_G, None, "Philosophy")
        with pytest.raises(TreeRuleViolation) as err:
            validate_reparent(RAFT, foreign, [foreign.id])
        assert err.value.code == "cross_graph"

    def test_cross_graph_is_checked_before_cycle(self) -> None:
        # Even if ids collide across graphs, the graph check fires first.
        foreign = NodeRef(uuid4(), OTHER_G, None, "Elsewhere")
        with pytest.raises(TreeRuleViolation) as err:
            validate_reparent(RAFT, foreign, [RAFT.id, foreign.id])
        assert err.value.code == "cross_graph"


# ---------------------------------------------------------------- plan_delete


class TestPlanDelete:
    def test_cascade_deletes_whole_subtree(self) -> None:
        plan = plan_delete(DS, subtree(DS), DeleteMode.CASCADE)
        assert plan.delete_ids == set(ALL)
        assert plan.promote_ids == frozenset()

    def test_cascade_on_leaf_deletes_only_leaf(self) -> None:
        plan = plan_delete(RAFT, subtree(RAFT), DeleteMode.CASCADE)
        assert plan.delete_ids == {RAFT.id}

    def test_promote_moves_direct_children_to_grandparent(self) -> None:
        plan = plan_delete(CONSENSUS, subtree(CONSENSUS), DeleteMode.PROMOTE)
        assert plan.delete_ids == {CONSENSUS.id}
        assert plan.promote_ids == {RAFT.id}
        assert plan.new_parent_id == DS.id

    def test_promote_only_touches_direct_children(self) -> None:
        plan = plan_delete(DS, subtree(DS), DeleteMode.PROMOTE)
        assert plan.delete_ids == {DS.id}
        assert plan.promote_ids == {KAFKA.id, CONSENSUS.id}  # not CG or Raft

    def test_promote_from_root_makes_children_roots(self) -> None:
        plan = plan_delete(DS, subtree(DS), DeleteMode.PROMOTE)
        assert plan.new_parent_id is None

    def test_promote_on_leaf_promotes_nothing(self) -> None:
        plan = plan_delete(CG, subtree(CG), DeleteMode.PROMOTE)
        assert plan.delete_ids == {CG.id}
        assert plan.promote_ids == frozenset()

    def test_target_inside_its_own_descendants_is_a_programming_error(self) -> None:
        with pytest.raises(ValueError):
            plan_delete(DS, {DS.id: None}, DeleteMode.CASCADE)
