"""Pydantic schemas for Message API validation"""

from dataclasses import asdict, dataclass
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from src.chat_message.models import MessageRole
from src.core.schemas import PaginatedResponse


class MessageBase(BaseModel):
    """Base message schema with common fields"""

    role: MessageRole = Field(..., description="Message role (user/assistant/system)")
    content: str = Field(..., description="Message content")


class MessageCreate(BaseModel):
    """Schema for creating a new message (user message)"""

    content: str = Field(..., min_length=1, description="Message content")


class MessageUpdate(BaseModel):
    """Schema for editing a message"""

    content: str = Field(..., min_length=1, description="Updated message content")


class MessageResponse(MessageBase):
    """Schema for message responses"""

    id: str
    chat_id: str
    token_count: int | None = None
    reasoning_content: str | None = None
    active_index: int = 0
    is_bookmarked: bool = False
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChapterUpdate(BaseModel):
    """Set the chapter anchored to a passage, or clear it with a null title."""

    chapter_title: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
        | None
    )
    chapter_location: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None
    ) = None
    chapter_time: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None
    ) = None


class ChapterResponse(ChapterUpdate):
    """Chapter metadata and the ID of its start passage."""

    id: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AlternativeResponse(BaseModel):
    """Schema for a message alternative (swipe)"""

    id: str
    message_id: str
    content: str
    token_count: int | None = None
    reasoning_content: str | None = None
    ordinal: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# Paginated response type alias
MessageListResponse = PaginatedResponse[MessageResponse]


class SuggestionMode(StrEnum):
    """Which kind of next-turn suggestion to generate."""

    REPLY = "reply"
    IMPERSONATE = "impersonate"
    TONES = "tones"


class SuggestionRequest(BaseModel):
    """Request for next-turn suggestions.

    - ``reply``: propose several short, distinct messages the user could send next.
    - ``impersonate``: draft a single user message in the user's voice, optionally
      steered by ``tone`` (e.g. "defiant", "tender").
    - ``tones``: propose several short tone/approach labels for the current scene
      (used to populate the tone chips, each then feeding ``impersonate``).
    """

    mode: SuggestionMode = SuggestionMode.REPLY
    tone: str | None = Field(default=None, max_length=40, description="Tone to steer the draft")
    count: int = Field(default=3, ge=1, le=6, description="How many suggestions (reply/tones)")


class SuggestionResponse(BaseModel):
    """Generated suggestions. `reply` returns several; `impersonate` returns one."""

    suggestions: list[str]


class TitleResponse(BaseModel):
    """Result of auto-generating a chat title."""

    title: str


class PreviewMessage(BaseModel):
    """One assembled prompt-scaffolding message (role + rendered content)."""

    role: str
    content: str


class ChatPromptPreviewResponse(BaseModel):
    """What the chat currently resolves to: prompt scaffolding + effective params."""

    model_display_name: str | None = None
    provider_name: str | None = None
    model_identifier: str | None = None
    parameters: dict[str, Any]
    messages: list[PreviewMessage]


@dataclass
class StreamEvent:
    """Typed SSE event emitted by the streaming pipeline."""

    type: str  # "start" | "text" | "reasoning" | "usage" | "done" | "error"
    content: str | None = None
    message_id: str | None = None
    finish_reason: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    prompt_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_creation_tokens: int | None = None
    message: str | None = None
    code: str | None = None


def stream_event_to_dict(event: StreamEvent) -> dict:
    """Serialize a StreamEvent, omitting None fields for compact JSON."""
    return {k: v for k, v in asdict(event).items() if v is not None}
