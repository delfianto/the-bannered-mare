"""Chat, Message, and MessageAlternative ORM models."""

# Bidirectional ORM relationships form TYPE_CHECKING-only import cycles with no
# runtime import edge; the file-level cycle report would be a false positive here.
# pyright: reportImportCycles=false
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, final

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.persistence.base_model import Base, utc_now
from src.core.persistence.enums import MessageRole
from src.core.persistence.models._base import BaseModel
from src.core.persistence.utils import gen_id

if TYPE_CHECKING:
    from src.core.persistence.models.character import Character
    from src.core.persistence.models.model import ModelRegistry
    from src.core.persistence.models.persona import Persona
    from src.core.persistence.models.preset import Preset
    from src.core.persistence.models.prompt import PromptTemplate


@final
class Message(BaseModel):
    """Individual message within a chat conversation"""

    __tablename__ = "messages"
    # Serves the hot history query (WHERE chat_id = ? ORDER BY created_at ...);
    # the single-column chat_id index below is kept for the FK, mirroring the
    # llm_audit_logs convention.
    __table_args__ = (Index("ix_messages_chat_created", "chat_id", "created_at"),)

    chat_id: Mapped[str] = mapped_column(
        String(12),
        ForeignKey("chats.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Unique identifier of the chat this message belongs to",
    )
    role: Mapped[MessageRole] = mapped_column(
        Enum(MessageRole, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        comment="Role of the message sender (user, assistant, system)",
    )
    content: Mapped[str] = mapped_column(
        Text, nullable=False, comment="Full text content of the message"
    )
    token_count: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="Cached token count for this message"
    )
    token_count_tokenizer: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
        comment="Tokenizer identifier that produced token_count",
    )
    token_count_hash: Mapped[str | None] = mapped_column(
        String(16),
        nullable=True,
        comment="Digest of the content that produced token_count",
    )
    reasoning_content: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Reasoning/thinking content from the model"
    )
    active_index: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
        comment="Index of the currently active alternative (0 = original)",
    )

    is_bookmarked: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )

    chapter_title: Mapped[str | None] = mapped_column(String(160))
    chapter_location: Mapped[str | None] = mapped_column(String(120))
    chapter_time: Mapped[str | None] = mapped_column(String(120))

    content_revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
        comment="Monotonic counter incremented whenever visible message content changes",
    )
    embedding_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
        comment="Indexing status: pending, indexed, failed",
    )
    embedding_error: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Last indexing failure message for retry diagnostics"
    )
    embedding_config_key: Mapped[str | None] = mapped_column(
        String(160),
        nullable=True,
        comment="Embedding configuration key of the currently indexed revision",
    )

    chat: Mapped[Chat] = relationship(back_populates="messages")
    alternatives: Mapped[list[MessageAlternative]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
        order_by="MessageAlternative.ordinal",
    )


@final
class MessageAlternative(BaseModel):
    """Alternative response for a message (swipe)"""

    __tablename__ = "message_alternatives"
    __table_args__ = (
        UniqueConstraint("message_id", "ordinal", name="uq_message_alternatives_message_ordinal"),
    )

    message_id: Mapped[str] = mapped_column(
        String(12),
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Parent message this alternative belongs to",
    )
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="Alternative response text")
    token_count: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="Cached token count"
    )
    reasoning_content: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Reasoning/thinking content for this alternative"
    )
    ordinal: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, comment="Position in the alternatives list (0-based)"
    )

    message: Mapped[Message] = relationship(back_populates="alternatives")


@final
class ChatGenerationClaim(Base):
    """Database-enforced lease ensuring one active generation per chat across workers."""

    __tablename__ = "chat_generation_claims"

    chat_id: Mapped[str] = mapped_column(
        String(12),
        ForeignKey("chats.id", ondelete="CASCADE"),
        primary_key=True,
        comment="Chat currently leased for generation",
    )
    claim_id: Mapped[str] = mapped_column(
        String(12),
        default=gen_id,
        unique=True,
        nullable=False,
        comment="Unique owner token for this generation attempt",
    )
    source_message_id: Mapped[str] = mapped_column(
        String(12),
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        comment="Turn this generation responds to",
    )
    target_message_id: Mapped[str | None] = mapped_column(
        String(12),
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=True,
        comment="Existing assistant message being regenerated, or NULL for a new reply",
    )
    expected_revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Chat transcript_revision required when finalizing this generation",
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        comment="When this generation claim was acquired (UTC)",
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="When an abandoned generation claim becomes eligible for recovery (UTC)",
    )


@final
class Chat(BaseModel):
    """Conversation session between user and character using a specific model"""

    __tablename__ = "chats"

    character_id: Mapped[str] = mapped_column(
        String(12),
        ForeignKey("characters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Unique identifier of the character being roleplayed",
    )
    parent_chat_id: Mapped[str | None] = mapped_column(
        String(12),
        ForeignKey("chats.id", ondelete="SET NULL", name="chats_parent_chat_id_fkey"),
        index=True,
    )
    branch_from_message_id: Mapped[str | None] = mapped_column(String(12))
    is_bookmarked: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
        comment="Whether the chat session is bookmarked",
    )
    model_id: Mapped[str | None] = mapped_column(
        String(12),
        ForeignKey("model_registry.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Canonical model (registry) used for this chat",
    )
    task_model_id: Mapped[str | None] = mapped_column(
        String(12),
        ForeignKey("model_registry.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Optional cheaper canonical model for auxiliary calls (titles, suggestions); "
        "falls back to model_id when unset",
    )
    title: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
        comment="User-defined or auto-generated title for the conversation",
    )
    preview: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Short text snippet of the last message for list display",
    )
    model_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        comment="Snapshot of the model name used (persists even if model is deleted)",
    )
    template_id: Mapped[str | None] = mapped_column(
        String(12),
        ForeignKey("prompt_templates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Prompt template (uses default if None)",
    )
    persona_id: Mapped[str | None] = mapped_column(
        String(12),
        ForeignKey("personas.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="User persona (uses default if None)",
    )
    preset_id: Mapped[str | None] = mapped_column(
        String(12),
        ForeignKey("presets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Parameter preset (uses model defaults if None)",
    )
    initial_profile_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        comment="Name of the profile this chat was created with (provenance snapshot, immutable)",
    )
    last_profile_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        comment="Name of the most recently applied profile (provenance snapshot, not an FK)",
    )
    transcript_revision: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
        comment="Monotonic counter incremented on every transcript mutation in this chat",
    )

    character: Mapped[Character] = relationship(back_populates="chats")
    model: Mapped[ModelRegistry | None] = relationship(
        back_populates="chats", foreign_keys=[model_id]
    )
    # One-way: the task model is a plain reference, no reverse collection on ModelRegistry.
    task_model: Mapped[ModelRegistry | None] = relationship(foreign_keys=[task_model_id])
    template: Mapped[PromptTemplate | None] = relationship(back_populates="chats")
    persona: Mapped[Persona | None] = relationship(back_populates="chats")
    preset: Mapped[Preset | None] = relationship(back_populates="chats")
    messages: Mapped[list[Message]] = relationship(
        back_populates="chat", cascade="all, delete-orphan"
    )
