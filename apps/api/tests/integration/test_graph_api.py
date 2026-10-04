"""Graph and node endpoints end to end: HTTP -> service -> domain -> Postgres."""

import pytest
from fastapi.testclient import TestClient

from tests.integration.helpers import build_example_tree, new_graph, new_node, nodes_by_title

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------- graphs


def test_graph_crud(client: TestClient) -> None:
    g = new_graph(client, "  Philosophy  ")

    listed = {x["id"]: x for x in client.get("/graphs").json()}
    assert listed[g]["title"] == "Philosophy"  # whitespace stripped

    res = client.patch(f"/graphs/{g}", json={"title": "Ethics"})
    assert res.status_code == 200
    assert res.json()["title"] == "Ethics"

    assert client.delete(f"/graphs/{g}").status_code == 204
    assert g not in {x["id"] for x in client.get("/graphs").json()}
    assert client.get(f"/graphs/{g}/nodes").status_code == 404


def test_empty_title_is_rejected(client: TestClient) -> None:
    assert client.post("/graphs", json={"title": "   "}).status_code == 422


def test_deleting_a_graph_deletes_its_nodes(client: TestClient) -> None:
    g, ids = build_example_tree(client)
    assert client.delete(f"/graphs/{g}").status_code == 204
    res = client.patch(f"/nodes/{ids['Raft']}", json={"title": "x"})
    assert res.status_code == 404
    assert res.json()["code"] == "not_found"


# ---------------------------------------------------------------- nodes


def test_build_example_tree_and_reload(client: TestClient) -> None:
    g, ids = build_example_tree(client)
    nodes = nodes_by_title(client, g)

    assert set(nodes) == {"Distributed Systems", "Kafka", "Consumer Groups", "Consensus", "Raft"}
    assert nodes["Distributed Systems"]["parent_id"] is None
    assert nodes["Raft"]["parent_id"] == ids["Consensus"]


def test_rename_describe_and_move(client: TestClient) -> None:
    g, ids = build_example_tree(client)

    res = client.patch(
        f"/nodes/{ids['Raft']}",
        json={"title": "Raft protocol", "description": "Leader election", "pos_x": 10, "pos_y": 20},
    )
    assert res.status_code == 200
    body = res.json()
    assert (body["title"], body["description"], body["pos_x"], body["pos_y"]) == (
        "Raft protocol",
        "Leader election",
        10,
        20,
    )
    assert body["parent_id"] == ids["Consensus"]  # untouched when not sent


def test_null_title_is_rejected(client: TestClient) -> None:
    _, ids = build_example_tree(client)
    assert client.patch(f"/nodes/{ids['Raft']}", json={"title": None}).status_code == 422


def test_clearing_position(client: TestClient) -> None:
    _, ids = build_example_tree(client)
    client.patch(f"/nodes/{ids['Raft']}", json={"pos_x": 1, "pos_y": 2})
    res = client.patch(f"/nodes/{ids['Raft']}", json={"pos_x": None, "pos_y": None})
    assert (res.json()["pos_x"], res.json()["pos_y"]) == (None, None)


def test_child_in_another_graph_is_rejected(client: TestClient) -> None:
    _, ids = build_example_tree(client)
    other = new_graph(client, "Other")
    res = client.post(f"/graphs/{other}/nodes", json={"title": "x", "parent_id": ids["Raft"]})
    assert res.status_code == 409
    assert res.json()["code"] == "cross_graph"


# ---------------------------------------------------------------- re-parent


def test_reparent_to_another_branch(client: TestClient) -> None:
    g, ids = build_example_tree(client)
    res = client.patch(f"/nodes/{ids['Raft']}", json={"parent_id": ids["Kafka"]})
    assert res.status_code == 200
    assert nodes_by_title(client, g)["Raft"]["parent_id"] == ids["Kafka"]


def test_reparent_to_root(client: TestClient) -> None:
    g, ids = build_example_tree(client)
    res = client.patch(f"/nodes/{ids['Consensus']}", json={"parent_id": None})
    assert res.status_code == 200
    nodes = nodes_by_title(client, g)
    assert nodes["Consensus"]["parent_id"] is None
    assert nodes["Raft"]["parent_id"] == ids["Consensus"]  # subtree moves with it


def test_reparent_onto_own_descendant_is_rejected_with_clear_message(client: TestClient) -> None:
    g, ids = build_example_tree(client)
    res = client.patch(f"/nodes/{ids['Distributed Systems']}", json={"parent_id": ids["Raft"]})

    assert res.status_code == 409
    assert res.json()["code"] == "cycle"
    assert "Distributed Systems" in res.json()["message"]
    assert "Raft" in res.json()["message"]
    assert nodes_by_title(client, g)["Distributed Systems"]["parent_id"] is None  # unchanged


def test_reparent_onto_self_is_rejected(client: TestClient) -> None:
    _, ids = build_example_tree(client)
    res = client.patch(f"/nodes/{ids['Raft']}", json={"parent_id": ids["Raft"]})
    assert res.status_code == 409
    assert res.json()["code"] == "self_parent"


def test_reparent_across_graphs_is_rejected(client: TestClient) -> None:
    _, ids = build_example_tree(client)
    other = new_graph(client, "Other")
    stranger = new_node(client, other, "Stranger")
    res = client.patch(f"/nodes/{ids['Raft']}", json={"parent_id": stranger})
    assert res.status_code == 409
    assert res.json()["code"] == "cross_graph"


# ---------------------------------------------------------------- delete


def test_delete_promote_moves_children_up(client: TestClient) -> None:
    g, ids = build_example_tree(client)
    res = client.delete(f"/nodes/{ids['Consensus']}", params={"children": "promote"})

    assert res.status_code == 200
    assert res.json()["deleted_ids"] == [ids["Consensus"]]
    assert res.json()["promoted_ids"] == [ids["Raft"]]
    nodes = nodes_by_title(client, g)
    assert "Consensus" not in nodes
    assert nodes["Raft"]["parent_id"] == ids["Distributed Systems"]


def test_delete_promote_on_root_makes_children_roots(client: TestClient) -> None:
    g, ids = build_example_tree(client)
    client.delete(f"/nodes/{ids['Distributed Systems']}", params={"children": "promote"})
    nodes = nodes_by_title(client, g)
    assert nodes["Kafka"]["parent_id"] is None
    assert nodes["Consensus"]["parent_id"] is None
    assert nodes["Raft"]["parent_id"] == ids["Consensus"]


def test_delete_cascade_removes_subtree_only(client: TestClient) -> None:
    g, ids = build_example_tree(client)
    res = client.delete(f"/nodes/{ids['Kafka']}", params={"children": "cascade"})

    assert res.status_code == 200
    assert sorted(res.json()["deleted_ids"]) == sorted([ids["Kafka"], ids["Consumer Groups"]])
    assert set(nodes_by_title(client, g)) == {"Distributed Systems", "Consensus", "Raft"}


def test_delete_requires_a_mode(client: TestClient) -> None:
    _, ids = build_example_tree(client)
    assert client.delete(f"/nodes/{ids['Raft']}").status_code == 422
