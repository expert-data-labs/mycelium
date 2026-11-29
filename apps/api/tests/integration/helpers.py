"""Small HTTP helpers shared by the integration tests."""

from typing import Any

from fastapi.testclient import TestClient

def new_graph(client: TestClient, title: str = "System Design") -> str:
    res = client.post("/graphs", json={"title": title})
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


def new_node(client: TestClient, graph_id: str, title: str, parent_id: str | None = None) -> str:
    res = client.post(f"/graphs/{graph_id}/nodes", json={"title": title, "parent_id": parent_id})
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


def nodes_by_title(client: TestClient, graph_id: str) -> dict[str, dict[str, Any]]:
    res = client.get(f"/graphs/{graph_id}/nodes")
    assert res.status_code == 200, res.text
    return {n["title"]: n for n in res.json()["nodes"]}


def build_example_tree(client: TestClient) -> tuple[str, dict[str, str]]:
    """REQUIREMENTS §4.3. Returns (graph_id, {title: node_id})."""
    g = new_graph(client)
    ids: dict[str, str] = {}
    ids["Distributed Systems"] = new_node(client, g, "Distributed Systems")
    ids["Kafka"] = new_node(client, g, "Kafka", ids["Distributed Systems"])
    ids["Consumer Groups"] = new_node(client, g, "Consumer Groups", ids["Kafka"])
    ids["Consensus"] = new_node(client, g, "Consensus", ids["Distributed Systems"])
    ids["Raft"] = new_node(client, g, "Raft", ids["Consensus"])
    return g, ids
