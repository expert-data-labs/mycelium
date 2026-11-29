"""A thin wrapper around LiteLLM: one interface for Gemini, Groq and Ollama.

The rest of the app sees plain dataclasses, never LiteLLM objects, so tests can swap in a fake
gateway (see `Gateway`) and a provider change is a config change.

Fallback (ADR 0003 §5): models are tried in order, but only until one produces its first piece
of text. After that the reply is committed to that model; a later failure is an error, not a
switch, because stitching two models' answers together would be worse than failing.
"""

import logging
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal, Protocol

from mycelium.settings import get_settings

log = logging.getLogger(__name__)

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class StreamStart:
    """The model that is actually answering (after any fallback)."""

    provider: str
    model: str


@dataclass(frozen=True, slots=True)
class TextDelta:
    text: str


@dataclass(frozen=True, slots=True)
class StreamEnd:
    prompt_tokens: int | None
    completion_tokens: int | None


StreamEvent = StreamStart | TextDelta | StreamEnd


@dataclass(frozen=True, slots=True)
class Completion:
    text: str
    provider: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None


class LLMError(Exception):
    """A provider call failed. `code` is stable for clients; `message` is shown to the user."""

    def __init__(self, code: str, message: str, *, provider: str, model: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.provider = provider
        self.model = model


class Gateway(Protocol):
    def stream_chat(self, messages: Sequence[ChatMessage]) -> AsyncGenerator[StreamEvent, None]:
        """Yields one StreamStart, then TextDeltas, then one StreamEnd. Raises LLMError."""
        ...

    async def complete(self, messages: Sequence[ChatMessage]) -> Completion: ...


def provider_of(model: str) -> str:
    """LiteLLM model strings are "<provider>/<model-id>"; a bare id means OpenAI."""
    return model.split("/", 1)[0] if "/" in model else "openai"


# LiteLLM exception class name -> (code, user-facing message). Matched by name so this module
# doesn't need LiteLLM's exception types at import time.
_ERRORS: dict[str, tuple[str, str]] = {
    "RateLimitError": ("rate_limited", "{provider} is rate-limiting requests. Try again shortly."),
    "AuthenticationError": (
        "auth",
        "{provider} rejected the API key. Check the key in .env and restart the API.",
    ),
    "Timeout": ("timeout", "{provider} took too long to respond."),
    "NotFoundError": ("model_not_found", "{provider} doesn't recognise the model {model}."),
    "ContextWindowExceededError": ("context_too_long", "The conversation is too long."),
}


def to_llm_error(exc: Exception, model: str) -> LLMError:
    provider = provider_of(model)
    code, template = _ERRORS.get(
        type(exc).__name__, ("provider_error", "{provider} returned an error.")
    )
    return LLMError(
        code, template.format(provider=provider, model=model), provider=provider, model=model
    )


AcompletionFn = Callable[..., Awaitable[Any]]


def _text_of(chunk: Any) -> str:
    choices = getattr(chunk, "choices", None) or []
    if not choices:
        return ""
    delta = getattr(choices[0], "delta", None)
    return getattr(delta, "content", None) or ""


def _usage_of(obj: Any) -> tuple[int | None, int | None]:
    usage = getattr(obj, "usage", None)
    if usage is None:
        return None, None
    return getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None)


class LiteLLMGateway:
    def __init__(
        self,
        models: Sequence[str],
        *,
        timeout_seconds: float = 60.0,
        acompletion: AcompletionFn | None = None,
    ) -> None:
        if not models:
            raise ValueError("at least one model is required")
        self._models = list(models)
        self._timeout = timeout_seconds
        if acompletion is None:
            import litellm  # slow to import; only load it when a real gateway is built

            acompletion = litellm.acompletion
        self._acompletion = acompletion

    @staticmethod
    def _wire(messages: Sequence[ChatMessage]) -> list[dict[str, str]]:
        return [{"role": m.role, "content": m.content} for m in messages]

    async def stream_chat(
        self, messages: Sequence[ChatMessage]
    ) -> AsyncGenerator[StreamEvent, None]:
        wire = self._wire(messages)
        last_error: LLMError | None = None

        for model in self._models:
            # Phase 1: open the stream and wait for the first text. Failures here fall back.
            try:
                stream = await self._acompletion(
                    model=model,
                    messages=wire,
                    stream=True,
                    stream_options={"include_usage": True},
                    timeout=self._timeout,
                )
                chunks = aiter(stream)
                first_text = ""
                prompt_tokens: int | None = None
                completion_tokens: int | None = None
                while not first_text:
                    chunk = await anext(chunks)
                    first_text = _text_of(chunk)
                    prompt_tokens, completion_tokens = _usage_of(chunk)
            except StopAsyncIteration:
                last_error = LLMError(
                    "empty_reply",
                    f"{provider_of(model)} returned an empty reply.",
                    provider=provider_of(model),
                    model=model,
                )
                log.warning("llm.empty_reply", extra={"model": model})
                continue
            except Exception as exc:
                last_error = to_llm_error(exc, model)
                log.warning("llm.stream_open_failed", extra={"model": model}, exc_info=exc)
                continue

            # Phase 2: committed to this model. Failures here are errors, not fallbacks.
            yield StreamStart(provider=provider_of(model), model=model)
            yield TextDelta(first_text)
            try:
                async for chunk in chunks:
                    text = _text_of(chunk)
                    if text:
                        yield TextDelta(text)
                    p, c = _usage_of(chunk)
                    prompt_tokens = p if p is not None else prompt_tokens
                    completion_tokens = c if c is not None else completion_tokens
            except Exception as exc:
                log.warning("llm.stream_interrupted", extra={"model": model}, exc_info=exc)
                raise to_llm_error(exc, model) from exc
            yield StreamEnd(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
            return

        assert last_error is not None
        raise last_error

    async def complete(self, messages: Sequence[ChatMessage]) -> Completion:
        """Non-streaming call (summaries, from M4), with the same fallback order."""
        wire = self._wire(messages)
        last_error: LLMError | None = None
        for model in self._models:
            try:
                response = await self._acompletion(
                    model=model, messages=wire, timeout=self._timeout
                )
            except Exception as exc:
                last_error = to_llm_error(exc, model)
                log.warning("llm.complete_failed", extra={"model": model}, exc_info=exc)
                continue
            prompt_tokens, completion_tokens = _usage_of(response)
            return Completion(
                text=response.choices[0].message.content or "",
                provider=provider_of(model),
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
        assert last_error is not None
        raise last_error


@lru_cache
def get_gateway() -> Gateway:
    """FastAPI dependency. Tests override it with a scripted fake."""
    settings = get_settings()
    models = [m for m in (settings.chat_model, settings.chat_fallback_model) if m]
    return LiteLLMGateway(models, timeout_seconds=settings.llm_timeout_seconds)
