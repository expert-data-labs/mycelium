"""Chat endpoints against real Postgres, with a scripted fake in place of the LLM gateway."""

import json
from collections.abc import AsyncGenerator, Iterator, Sequence
from typing import Any, cast
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mycelium.db.models import LlmCall
from mycelium.db.session import get_sessionmaker
from mycelium.llm.gateway import (
    ChatMessage,
    Completion,
    LLMError,
    StreamEnd,
    StreamEvent,
    StreamStart,
    TextDelta,
    get_gateway,
)
from mycelium.services.chat import TurnStarted, TurnToken, build_prompt, run_turn
from mycelium.settings import get_settings
from tests.integration.conftest import RunDb
from tests.integration.helpers import new_graph, new_node

pytestmark = pytest.mark.integration


class FakeGateway:
    def __init__(
        self,
        tokens: Sequence[str] = ("Raft ", "elects ", "a leader."),
        *,
        error: LLMError | None = None,
        fail_after: int | None = None,
    ) -> None:
        """`error` with `fail_after=None` fails before streaming; otherwise after N tokens."""
        self.tokens = tokens
        self.error = error
        self.fail_after = fail_after
        self.prompts: list[list[ChatMessage]] = []

    async def stream_chat(
        self, messages: Sequence[ChatMessage]
    ) -> AsyncGenerator[StreamEvent, None]:
        self.prompts.append(list(messages))
        if self.error and self.fail_after is None:
            raise self.error
        yield StreamStart(provider="fake", model="fake/model-1")
        for i, token in enumerate(self.tokens):
            if self.error and self.fail_after == i:
                raise self.error
            yield TextDelta(token)
        yield StreamEnd(prompt_tokens=12, completion_tokens=3)

    async def complete(self, messages: Sequence[ChatMessage]) -> Completion:
        raise NotImplementedError


RATE_LIMITED = LLMError("rate_limited", "Slow down.", provider="fake", model="fake/model-1")


@pytest.fixture
def gateway(client: TestClient) -> Iterator[FakeGateway]:
    fake = FakeGateway()
    app = cast(FastAPI, client.app)
    app.dependency_overrides[get_gateway] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_gateway, None)


def send(client: TestClient, node_id: str, content: str) -> list[dict[str, Any]]:
    res = client.post(f"/nodes/{node_id}/messages", json={"content": content})
    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith("text/event-stream")
    events = []
    for block in res.text.split("\n\n"):
        if block.strip():
            assert block.startswith("data: ")
            events.append(json.loads(block.removeprefix("data: ")))
    return events


def messages(client: TestClient, node_id: str) -> list[dict[str, Any]]:
    res = client.get(f"/nodes/{node_id}/messages")
    assert res.status_code == 200, res.text
    return list(res.json()["messages"])


def calls(run_db: RunDb, node_id: str) -> list[LlmCall]:
    async def go(session: AsyncSession) -> list[LlmCall]:
        stmt = select(LlmCall).where(LlmCall.node_id == UUID(node_id))
        return list((await session.execute(stmt)).scalars())

    result: list[LlmCall] = run_db(go)
    return result


def topic(client: TestClient) -> str:
    return new_node(client, new_graph(client), "Raft")


# ---------------------------------------------------------------- happy path


def test_streams_and_saves_the_turn(
    client: TestClient, gateway: FakeGateway, run_db: RunDb
) -> None:
    node = topic(client)
    events = send(client, node, "  What is Raft?  ")

    assert [e["type"] for e in events] == ["start", "token", "token", "token", "done"]
    assert events[0] == {"type": "start", "provider": "fake", "model": "fake/model-1"}
    assert "".join(e["text"] for e in events if e["type"] == "token") == "Raft elects a leader."

    saved = messages(client, node)
    assert [(m["role"], m["content"]) for m in saved] == [
        ("user", "What is Raft?"),
        ("assistant", "Raft elects a leader."),
    ]
    assert (saved[0]["provider"], saved[0]["model"]) == (None, None)
    assert (saved[1]["provider"], saved[1]["model"]) == ("fake", "fake/model-1")
    assert events[-1]["assistant_message"]["id"] == saved[1]["id"]

    [call] = calls(run_db, node)
    assert (call.status, call.prompt_tokens, call.completion_tokens) == ("ok", 12, 3)
    assert call.first_token_ms is not None and call.latency_ms >= call.first_token_ms
    assert call.context_bundle["messages"][-1] == {"role": "user", "content": "What is Raft?"}


def test_history_is_sent_on_the_next_turn(client: TestClient, gateway: FakeGateway) -> None:
    node = topic(client)
    send(client, node, "What is Raft?")
    send(client, node, "And Paxos?")

    second = gateway.prompts[1]
    assert second[0].role == "system" and "Raft" in second[0].content
    assert [(m.role, m.content) for m in second[1:]] == [
        ("user", "What is Raft?"),
        ("assistant", "Raft elects a leader."),
        ("user", "And Paxos?"),
    ]


def test_history_is_limited_to_the_most_recent_messages(
    client: TestClient, gateway: FakeGateway, run_db: RunDb
) -> None:
    node = topic(client)
    for i in range(3):
        send(client, node, f"question {i}")

    async def go(session: AsyncSession) -> list[ChatMessage]:
        return await build_prompt(session, UUID(node), get_settings().default_user_id, "next", 2)

    prompt: list[ChatMessage] = run_db(go)
    assert [m.content for m in prompt[1:]] == ["question 2", "Raft elects a leader.", "next"]


def test_messages_are_kept_per_topic(client: TestClient, gateway: FakeGateway) -> None:
    g = new_graph(client)
    raft, kafka = new_node(client, g, "Raft"), new_node(client, g, "Kafka")
    send(client, raft, "What is Raft?")
    assert messages(client, kafka) == []


# ---------------------------------------------------------------- failures save nothing


def test_provider_error_before_streaming(
    client: TestClient, gateway: FakeGateway, run_db: RunDb
) -> None:
    gateway.error = RATE_LIMITED
    node = topic(client)
    events = send(client, node, "What is Raft?")

    assert events == [{"type": "error", "code": "rate_limited", "message": "Slow down."}]
    assert messages(client, node) == []
    [call] = calls(run_db, node)
    assert (call.status, call.error_code) == ("error", "rate_limited")


def test_provider_error_mid_stream_discards_the_partial_reply(
    client: TestClient, gateway: FakeGateway
) -> None:
    gateway.error, gateway.fail_after = RATE_LIMITED, 2
    node = topic(client)
    events = send(client, node, "What is Raft?")

    assert [e["type"] for e in events] == ["start", "token", "token", "error"]
    assert messages(client, node) == []


def test_disconnect_mid_stream_saves_nothing(
    client: TestClient, gateway: FakeGateway, run_db: RunDb
) -> None:
    """ADR 0003: a client that stops reading never reaches the save. Closing the turn
    generator after its first token is exactly what happens on Stop or a closed tab."""
    node = topic(client)
    owner = get_settings().default_user_id

    async def stop_after_first_token() -> list[object]:
        seen: list[object] = []
        async with get_sessionmaker()() as session:
            prompt = await build_prompt(session, UUID(node), owner, "What is Raft?", 20)
        turn = run_turn(
            gateway, node_id=UUID(node), owner_id=owner, user_content="What is Raft?", prompt=prompt
        )
        async for event in turn:
            seen.append(event)
            if isinstance(event, TurnToken):
                break
        await turn.aclose()
        return seen

    assert client.portal is not None
    seen = client.portal.call(stop_after_first_token)
    assert isinstance(seen[0], TurnStarted) and isinstance(seen[-1], TurnToken)
    assert messages(client, node) == []
    assert calls(run_db, node) == []


# ---------------------------------------------------------------- request errors


def test_unknown_node_is_a_plain_404(client: TestClient, gateway: FakeGateway) -> None:
    missing = "00000000-0000-0000-0000-00000000dead"
    res = client.post(f"/nodes/{missing}/messages", json={"content": "hi"})
    assert res.status_code == 404
    assert res.json()["code"] == "not_found"
    assert client.get(f"/nodes/{missing}/messages").status_code == 404
    assert gateway.prompts == []


@pytest.mark.parametrize("content", ["", "   ", "x" * 20_001])
def test_invalid_content_is_rejected(
    client: TestClient, gateway: FakeGateway, content: str
) -> None:
    res = client.post(f"/nodes/{topic(client)}/messages", json={"content": content})
    assert res.status_code == 422
    assert gateway.prompts == []


# ---------------------------------------------------------------- deletes


def test_deleting_a_topic_deletes_its_messages_but_keeps_the_call_log(
    client: TestClient, gateway: FakeGateway, run_db: RunDb
) -> None:
    node = topic(client)
    send(client, node, "What is Raft?")
    assert client.delete(f"/nodes/{node}?children=cascade").status_code == 200

    async def go(session: AsyncSession) -> tuple[int, int]:
        orphans = select(func.count()).select_from(LlmCall).where(LlmCall.node_id.is_(None))
        total = await session.scalar(select(func.count()).select_from(LlmCall))
        return int(await session.scalar(orphans) or 0), int(total or 0)

    orphaned, total = run_db(go)
    assert orphaned >= 1 and total >= 1
