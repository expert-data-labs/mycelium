"""LiteLLMGateway with a fake `acompletion`: streaming, usage, fallback rules, error mapping."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any

import pytest

from mycelium.llm.gateway import (
    ChatMessage,
    LiteLLMGateway,
    LLMError,
    StreamEnd,
    StreamEvent,
    StreamStart,
    TextDelta,
    provider_of,
)

PROMPT = [ChatMessage("user", "What is Raft?")]


# Minimal stand-ins for LiteLLM's streaming chunk objects.
@dataclass
class Delta:
    content: str | None


@dataclass
class Choice:
    delta: Delta


@dataclass
class Usage:
    prompt_tokens: int
    completion_tokens: int


@dataclass
class Chunk:
    choices: list[Choice] = field(default_factory=list)
    usage: Usage | None = None


def text(t: str) -> Chunk:
    return Chunk(choices=[Choice(Delta(t))])


class RateLimitError(Exception):
    """Same class name as LiteLLM's, which is how the gateway maps errors."""


async def _chunks(items: Sequence[Chunk | Exception]) -> AsyncIterator[Chunk]:
    for item in items:
        if isinstance(item, Exception):
            raise item
        yield item


class FakeAcompletion:
    """Per model: an exception to raise on open, or the chunks (and exceptions) to stream."""

    def __init__(self, script: dict[str, Exception | Sequence[Chunk | Exception]]) -> None:
        self.script = script
        self.calls: list[str] = []

    async def __call__(self, *, model: str, **_: Any) -> AsyncIterator[Chunk]:
        self.calls.append(model)
        behaviour = self.script[model]
        if isinstance(behaviour, Exception):
            raise behaviour
        return _chunks(behaviour)


def collect(gateway: LiteLLMGateway) -> list[StreamEvent]:
    async def go() -> list[StreamEvent]:
        return [e async for e in gateway.stream_chat(PROMPT)]

    return asyncio.run(go())


def test_streams_start_text_and_usage() -> None:
    chunks = [text("Raft "), Chunk(), text("elects a leader."), Chunk(usage=Usage(9, 4))]
    fake = FakeAcompletion({"gemini/flash": chunks})
    events = collect(LiteLLMGateway(["gemini/flash"], acompletion=fake))
    assert events == [
        StreamStart(provider="gemini", model="gemini/flash"),
        TextDelta("Raft "),
        TextDelta("elects a leader."),
        StreamEnd(prompt_tokens=9, completion_tokens=4),
    ]


def test_falls_back_when_primary_fails_to_open() -> None:
    fake = FakeAcompletion({"gemini/flash": RateLimitError("429"), "groq/llama": [text("Hi")]})
    events = collect(LiteLLMGateway(["gemini/flash", "groq/llama"], acompletion=fake))
    assert fake.calls == ["gemini/flash", "groq/llama"]
    assert events[0] == StreamStart(provider="groq", model="groq/llama")


def test_falls_back_when_primary_fails_before_first_text() -> None:
    fake = FakeAcompletion(
        {"gemini/flash": [Chunk(), RuntimeError("reset")], "groq/llama": [text("Hi")]}
    )
    events = collect(LiteLLMGateway(["gemini/flash", "groq/llama"], acompletion=fake))
    assert events[0] == StreamStart(provider="groq", model="groq/llama")


def test_falls_back_on_empty_stream() -> None:
    fake = FakeAcompletion({"gemini/flash": [Chunk()], "groq/llama": [text("Hi")]})
    events = collect(LiteLLMGateway(["gemini/flash", "groq/llama"], acompletion=fake))
    assert events[0] == StreamStart(provider="groq", model="groq/llama")


def test_no_fallback_after_first_text() -> None:
    """Switching models mid-reply would stitch two answers together (ADR 0003 §5)."""
    fake = FakeAcompletion(
        {"gemini/flash": [text("Raft "), RuntimeError("reset")], "groq/llama": [text("Hi")]}
    )
    gateway = LiteLLMGateway(["gemini/flash", "groq/llama"], acompletion=fake)
    seen: list[StreamEvent] = []

    async def go() -> None:
        async for e in gateway.stream_chat(PROMPT):
            seen.append(e)

    with pytest.raises(LLMError) as info:
        asyncio.run(go())
    assert info.value.code == "provider_error"
    assert fake.calls == ["gemini/flash"]
    assert TextDelta("Raft ") in seen


def test_all_models_failing_raises_the_last_error() -> None:
    fake = FakeAcompletion(
        {"gemini/flash": RuntimeError("boom"), "groq/llama": RateLimitError("429")}
    )
    with pytest.raises(LLMError) as info:
        collect(LiteLLMGateway(["gemini/flash", "groq/llama"], acompletion=fake))
    assert (info.value.code, info.value.provider, info.value.model) == (
        "rate_limited",
        "groq",
        "groq/llama",
    )
    assert "groq" in info.value.message


def test_requires_a_model() -> None:
    with pytest.raises(ValueError):
        LiteLLMGateway([], acompletion=FakeAcompletion({}))


@pytest.mark.parametrize(
    ("model", "provider"),
    [("gemini/gemini-3.8-flash", "gemini"), ("ollama/phi3", "ollama"), ("gpt-4o", "openai")],
)
def test_provider_of(model: str, provider: str) -> None:
    assert provider_of(model) == provider
