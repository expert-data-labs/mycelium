"""Chatting inside one topic (M2). No context inheritance yet; M3 swaps `build_prompt`.

The rollback rule (ADR 0003): a turn, meaning the user message plus the reply, is written in
one transaction *after* the last token has been handed to the client. `run_turn` is an async
generator, and the save sits after its final token `yield`. If the client stops reading
(Stop button, closed tab), the generator is closed at a `yield` and the save never runs.
"""

import time
from collections.abc import AsyncGenerator, Sequence
from contextlib import aclosing
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from mycelium.db.models import LlmCall, Message
from mycelium.db.session import get_sessionmaker
from mycelium.llm.gateway import (
    ChatMessage,
    Gateway,
    LLMError,
    Role,
    StreamEnd,
    StreamStart,
    TextDelta,
)
from mycelium.services.nodes import get_node

SYSTEM_PROMPT = (
    'You are a study partner helping the user learn about "{title}". '
    "Be accurate and concise, use concrete examples, and say so when you are unsure."
)

# Seed messages (M5) are text the assistant wrote in another topic.
_PROMPT_ROLE: dict[str, Role] = {"user": "user", "assistant": "assistant", "seed": "assistant"}


@dataclass(frozen=True, slots=True)
class MessageView:
    id: UUID
    node_id: UUID
    role: str
    content: str
    provider: str | None
    model: str | None
    created_at: datetime


async def list_messages(session: AsyncSession, node_id: UUID, owner_id: UUID) -> list[MessageView]:
    await get_node(session, node_id, owner_id)
    stmt = (
        select(Message, LlmCall.provider, LlmCall.model)
        .outerjoin(LlmCall, Message.llm_call_id == LlmCall.id)
        .where(Message.node_id == node_id)
        .order_by(Message.seq)
    )
    return [_view(m, provider, model) for m, provider, model in await session.execute(stmt)]


def _view(m: Message, provider: str | None, model: str | None) -> MessageView:
    return MessageView(
        id=m.id,
        node_id=m.node_id,
        role=m.role,
        content=m.content,
        provider=provider,
        model=model,
        created_at=m.created_at,
    )


async def build_prompt(
    session: AsyncSession, node_id: UUID, owner_id: UUID, user_content: str, history_limit: int
) -> list[ChatMessage]:
    """System prompt + the node's last `history_limit` messages + the new message.

    Raises NotFoundError for an unknown node, before any streaming starts.
    """
    node = await get_node(session, node_id, owner_id)
    stmt = (
        select(Message.role, Message.content)
        .where(Message.node_id == node_id)
        .order_by(Message.seq.desc())
        .limit(history_limit)
    )
    recent = list(await session.execute(stmt))
    recent.reverse()
    return [
        ChatMessage("system", SYSTEM_PROMPT.format(title=node.title)),
        *(ChatMessage(_PROMPT_ROLE[role], content) for role, content in recent),
        ChatMessage("user", user_content),
    ]


# ---------------------------------------------------------------- turn events


@dataclass(frozen=True, slots=True)
class TurnStarted:
    provider: str
    model: str


@dataclass(frozen=True, slots=True)
class TurnToken:
    text: str


@dataclass(frozen=True, slots=True)
class TurnSaved:
    user_message: MessageView
    assistant_message: MessageView


@dataclass(frozen=True, slots=True)
class TurnFailed:
    code: str
    message: str


TurnEvent = TurnStarted | TurnToken | TurnSaved | TurnFailed


def _bundle(prompt: Sequence[ChatMessage]) -> dict[str, Any]:
    return {"messages": [{"role": m.role, "content": m.content} for m in prompt]}


def _ms_since(start: float) -> int:
    return round((time.monotonic() - start) * 1000)


async def run_turn(
    gateway: Gateway,
    *,
    node_id: UUID,
    owner_id: UUID,
    user_content: str,
    prompt: Sequence[ChatMessage],
) -> AsyncGenerator[TurnEvent, None]:
    """Stream one turn and save it whole, or save nothing (ADR 0003).

    Ends with exactly one TurnSaved or TurnFailed, unless the consumer stops early, in which
    case nothing is written. Uses its own database sessions (ADR 0003 §3).
    """
    started = time.monotonic()
    first_token_ms: int | None = None
    start: StreamStart | None = None
    end: StreamEnd | None = None
    parts: list[str] = []

    try:
        async with aclosing(gateway.stream_chat(prompt)) as stream:
            async for event in stream:
                if isinstance(event, StreamStart):
                    start = event
                    yield TurnStarted(provider=event.provider, model=event.model)
                elif isinstance(event, TextDelta):
                    if first_token_ms is None:
                        first_token_ms = _ms_since(started)
                    parts.append(event.text)
                    yield TurnToken(event.text)
                elif isinstance(event, StreamEnd):
                    end = event
    except LLMError as exc:
        await _log_failed_call(node_id, owner_id, prompt, exc, _ms_since(started))
        yield TurnFailed(exc.code, exc.message)
        return

    reply = "".join(parts)
    if start is None or end is None or not reply.strip():
        # A gateway that breaks its own contract; treat it like a provider failure.
        provider, model = (start.provider, start.model) if start else ("unknown", "unknown")
        error = LLMError(
            "empty_reply", "The model returned an empty reply.", provider=provider, model=model
        )
        await _log_failed_call(node_id, owner_id, prompt, error, _ms_since(started))
        yield TurnFailed(error.code, error.message)
        return

    # Every token has been delivered. Only now is the turn written, in one transaction.
    try:
        user_msg, assistant_msg = await _save_turn(
            node_id=node_id,
            owner_id=owner_id,
            user_content=user_content,
            reply=reply,
            prompt=prompt,
            start=start,
            end=end,
            latency_ms=_ms_since(started),
            first_token_ms=first_token_ms,
        )
    except IntegrityError:
        # The topic was deleted while its reply was streaming; nothing to attach the turn to.
        yield TurnFailed("node_deleted", "This topic was deleted, so the reply wasn't saved.")
        return

    yield TurnSaved(
        user_message=_view(user_msg, None, None),
        assistant_message=_view(assistant_msg, start.provider, start.model),
    )


async def _save_turn(
    *,
    node_id: UUID,
    owner_id: UUID,
    user_content: str,
    reply: str,
    prompt: Sequence[ChatMessage],
    start: StreamStart,
    end: StreamEnd,
    latency_ms: int,
    first_token_ms: int | None,
) -> tuple[Message, Message]:
    async with get_sessionmaker()() as session:
        call = LlmCall(
            owner_id=owner_id,
            node_id=node_id,
            purpose="chat",
            provider=start.provider,
            model=start.model,
            status="ok",
            context_bundle=_bundle(prompt),
            prompt_tokens=end.prompt_tokens,
            completion_tokens=end.completion_tokens,
            latency_ms=latency_ms,
            first_token_ms=first_token_ms,
        )
        session.add(call)
        await session.flush()
        user_msg = Message(node_id=node_id, role="user", content=user_content)
        session.add(user_msg)
        await session.flush()  # separate flush so seq orders user before assistant
        assistant_msg = Message(
            node_id=node_id, role="assistant", content=reply, llm_call_id=call.id
        )
        session.add(assistant_msg)
        await session.commit()
        await session.refresh(user_msg)
        await session.refresh(assistant_msg)
        return user_msg, assistant_msg


async def _log_failed_call(
    node_id: UUID,
    owner_id: UUID,
    prompt: Sequence[ChatMessage],
    error: LLMError,
    latency_ms: int,
) -> None:
    async with get_sessionmaker()() as session:
        session.add(
            LlmCall(
                owner_id=owner_id,
                node_id=node_id,
                purpose="chat",
                provider=error.provider,
                model=error.model,
                status="error",
                error_code=error.code,
                context_bundle=_bundle(prompt),
                latency_ms=latency_ms,
            )
        )
        try:
            await session.commit()
        except IntegrityError:
            pass  # the topic was deleted meanwhile; losing this log row is harmless
