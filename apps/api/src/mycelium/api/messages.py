"""Chat endpoints. POST streams the reply as server-sent events (ADR 0003)."""

from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated, assert_never
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from mycelium.api.deps import OwnerDep, SessionDep
from mycelium.api.errors import ERROR_RESPONSES
from mycelium.api.schemas import (
    ChatStreamEvent,
    MessageCreate,
    MessageOut,
    MessagesOut,
    StreamDoneEvent,
    StreamErrorEvent,
    StreamStartEvent,
    StreamTokenEvent,
)
from mycelium.llm.gateway import Gateway, get_gateway
from mycelium.services import chat as chat_service
from mycelium.settings import get_settings

router = APIRouter(prefix="/nodes", tags=["messages"])

GatewayDep = Annotated[Gateway, Depends(get_gateway)]


class EventStreamResponse(StreamingResponse):
    media_type = "text/event-stream"


def sse(event: BaseModel) -> bytes:
    """One SSE event: a single `data:` line of JSON. JSON never contains a raw newline."""
    return f"data: {event.model_dump_json()}\n\n".encode()


def _to_sse(event: chat_service.TurnEvent) -> bytes:
    if isinstance(event, chat_service.TurnStarted):
        return sse(StreamStartEvent(type="start", provider=event.provider, model=event.model))
    if isinstance(event, chat_service.TurnToken):
        return sse(StreamTokenEvent(type="token", text=event.text))
    if isinstance(event, chat_service.TurnSaved):
        return sse(
            StreamDoneEvent(
                type="done",
                user_message=MessageOut.model_validate(event.user_message),
                assistant_message=MessageOut.model_validate(event.assistant_message),
            )
        )
    if isinstance(event, chat_service.TurnFailed):
        return sse(StreamErrorEvent(type="error", code=event.code, message=event.message))
    assert_never(event)


@router.get("/{node_id}/messages", operation_id="listMessages", responses=ERROR_RESPONSES)
async def list_messages(node_id: UUID, session: SessionDep, owner_id: OwnerDep) -> MessagesOut:
    messages = await chat_service.list_messages(session, node_id, owner_id)
    return MessagesOut(messages=[MessageOut.model_validate(m) for m in messages])


@router.post(
    "/{node_id}/messages",
    operation_id="sendMessage",
    response_class=EventStreamResponse,
    response_model=None,
    responses={
        200: {
            "model": ChatStreamEvent,
            "description": (
                "A stream of `data: <ChatStreamEvent JSON>` lines: one `start`, then `token`s, "
                "then exactly one `done` or `error`. The turn is saved only on `done`."
            ),
        },
        **ERROR_RESPONSES,
    },
)
async def send_message(
    node_id: UUID,
    body: MessageCreate,
    session: SessionDep,
    owner_id: OwnerDep,
    gateway: GatewayDep,
) -> EventStreamResponse:
    """Send a message to the topic's chat and stream the reply."""
    # Errors here (unknown node) are normal 404 responses: streaming hasn't started yet.
    prompt = await chat_service.build_prompt(
        session, node_id, owner_id, body.content, get_settings().chat_history_messages
    )
    # Don't hold a pooled connection for the length of the reply (ADR 0003 §3).
    await session.close()

    async def stream() -> AsyncIterator[bytes]:
        turn = chat_service.run_turn(
            gateway, node_id=node_id, owner_id=owner_id, user_content=body.content, prompt=prompt
        )
        # aclosing: if the client goes away, close the turn (and the provider stream) now,
        # rather than whenever the garbage collector gets to it.
        async with aclosing(turn):
            async for event in turn:
                yield _to_sse(event)

    return EventStreamResponse(
        stream(),
        # Ask proxies not to buffer, so tokens arrive as they are produced.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
