"""Request and response models. Response models have no defaults, so every field is
required in the generated TypeScript types."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, RootModel, StringConstraints, model_validator

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(max_length=5000)]


class ErrorOut(BaseModel):
    code: str
    message: str


# ---------------------------------------------------------------- graphs


class GraphCreate(BaseModel):
    title: Title


class GraphUpdate(BaseModel):
    title: Title


class GraphOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------- nodes


class NodeCreate(BaseModel):
    title: Title
    description: Description = ""
    parent_id: UUID | None = None
    pos_x: float | None = None
    pos_y: float | None = None


class NodeUpdate(BaseModel):
    """Partial update: only fields present in the request body are applied.

    `"parent_id": null` makes the node a root; leaving `parent_id` out leaves it alone.
    `"pos_x": null, "pos_y": null` clears the saved position so the canvas lays it out again.
    """

    title: Title | None = None
    description: Description | None = None
    parent_id: UUID | None = None
    pos_x: float | None = None
    pos_y: float | None = None

    @model_validator(mode="after")
    def _no_null_text(self) -> Self:
        for field in ("title", "description"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} can't be null")
        return self


class NodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    graph_id: UUID
    parent_id: UUID | None
    title: str
    description: str
    pos_x: float | None
    pos_y: float | None
    created_at: datetime
    updated_at: datetime


class GraphNodesOut(BaseModel):
    graph: GraphOut
    nodes: list[NodeOut]


class DeleteNodeOut(BaseModel):
    deleted_ids: list[UUID]
    promoted_ids: list[UUID]
    new_parent_id: UUID | None


# ---------------------------------------------------------------- messages

MessageContent = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)
]


class MessageCreate(BaseModel):
    content: MessageContent


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    node_id: UUID
    role: Literal["user", "assistant", "seed"]
    content: str
    # Which provider and model wrote an assistant message; null for user messages.
    provider: str | None
    model: str | None
    created_at: datetime


class MessagesOut(BaseModel):
    messages: list[MessageOut]


# SSE payloads for POST /nodes/{id}/messages (ADR 0003 §6). Each `data:` line is one of these.


class StreamStartEvent(BaseModel):
    type: Literal["start"]
    provider: str
    model: str


class StreamTokenEvent(BaseModel):
    type: Literal["token"]
    text: str


class StreamDoneEvent(BaseModel):
    type: Literal["done"]
    user_message: MessageOut
    assistant_message: MessageOut


class StreamErrorEvent(BaseModel):
    type: Literal["error"]
    code: str
    message: str


class ChatStreamEvent(
    RootModel[
        Annotated[
            StreamStartEvent | StreamTokenEvent | StreamDoneEvent | StreamErrorEvent,
            Field(discriminator="type"),
        ]
    ]
):
    """One server-sent event in a chat stream, tagged by `type`."""
