"""The recursive CTEs, run against real Postgres."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from mycelium.db import tree_queries
from tests.integration.conftest import RunDb
from tests.integration.helpers import build_example_tree

pytestmark = pytest.mark.integration


def test_ancestor_chain_is_root_to_node(client: TestClient, run_db: RunDb) -> None:
    _, ids = build_example_tree(client)
    raft = UUID(ids["Raft"])

    chain = run_db(lambda s: tree_queries.ancestor_chain(s, raft))

    assert chain == [UUID(ids["Distributed Systems"]), UUID(ids["Consensus"]), raft]


def test_ancestor_chain_of_root_is_just_root(client: TestClient, run_db: RunDb) -> None:
    _, ids = build_example_tree(client)
    root = UUID(ids["Distributed Systems"])
    assert run_db(lambda s: tree_queries.ancestor_chain(s, root)) == [root]


def test_ancestor_chain_of_missing_node_is_empty(client: TestClient, run_db: RunDb) -> None:
    missing = UUID(int=42)
    assert run_db(lambda s: tree_queries.ancestor_chain(s, missing)) == []


def test_descendants_cover_the_whole_subtree_and_nothing_else(
    client: TestClient, run_db: RunDb
) -> None:
    _, ids = build_example_tree(client)
    u = {k: UUID(v) for k, v in ids.items()}

    below_root = run_db(lambda s: tree_queries.descendants(s, u["Distributed Systems"]))
    below_kafka = run_db(lambda s: tree_queries.descendants(s, u["Kafka"]))
    below_raft = run_db(lambda s: tree_queries.descendants(s, u["Raft"]))

    assert below_root == {
        u["Kafka"]: u["Distributed Systems"],
        u["Consumer Groups"]: u["Kafka"],
        u["Consensus"]: u["Distributed Systems"],
        u["Raft"]: u["Consensus"],
    }
    assert below_kafka == {u["Consumer Groups"]: u["Kafka"]}
    assert below_raft == {}
