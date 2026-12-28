"""Assembles the provider ``api_messages`` for a chat turn.

Owns the lore-activation + RAG-retrieval + prompt-rendering pipeline that turns a
chat snapshot and its message snapshots into the message list sent to the provider.
"""

from collections.abc import Sequence
from functools import partial
from typing import Any

from anyio import to_thread

from src.chat_message.models import Message
from src.chat_message.snapshot import ChatSnapshot, MessageSnapshot
from src.chat_session.models import Chat
from src.core.logging.logger_config import get_logger
from src.lore.activation_engine import ActivatedEntry
from src.lore.service import LoreService
from src.prompt_template.prompt_builder import PromptBuilder
from src.rag.retrieval_service import RetrievalService

logger = get_logger(__name__)


class MessageContextBuilder:
    """Builds ``api_messages`` (lore + RAG + prompt render) for a chat turn."""

    def __init__(
        self,
        prompt_builder: PromptBuilder,
        lore_service: LoreService | None = None,
        retrieval_service: RetrievalService | None = None,
    ):
        self.prompt_builder = prompt_builder
        self.lore_service = lore_service
        self.retrieval_service = retrieval_service

    def get_activated_lore(
        self,
        chat: Chat | ChatSnapshot,
        messages: Sequence[Message | MessageSnapshot],
    ) -> list[ActivatedEntry] | None:
        """Run the lore activation engine against recent messages and release the read txn."""
        if not self.lore_service:
            return None
        scan_text = " ".join(msg.content for msg in messages[-20:])
        try:
            return self.lore_service.get_activated_entries(
                character_id=chat.character_id, scan_text=scan_text
            )
        finally:
            self.lore_service.release_read_transaction()

    async def retrieve_rag_context(
        self,
        chat: Chat | ChatSnapshot,
        messages: Sequence[Message | MessageSnapshot],
    ) -> list[Any] | None:
        """Retrieve relevant context via RAG (semantic search over history + data bank)."""
        if not self.retrieval_service:
            return None
        try:
            query_text = " ".join(msg.content for msg in messages[-2:])
            return await self.retrieval_service.retrieve(
                chat_id=chat.id, query_text=query_text, character_id=chat.character_id
            )
        except Exception:
            logger.warning("rag_retrieval_failed", exc_info=True)
            return None

    async def assemble(
        self,
        chat: Chat | ChatSnapshot,
        messages: Sequence[Message | MessageSnapshot],
        *,
        extra_instruction: str | None = None,
    ) -> list[dict[str, Any]]:
        """Assemble the provider ``api_messages`` for a turn: activate lore + RAG
        over ``messages``, then render via the prompt builder (zero open txns)."""
        activated_lore = await to_thread.run_sync(self.get_activated_lore, chat, messages)
        rag_results = await self.retrieve_rag_context(chat, messages)
        return await to_thread.run_sync(
            partial(
                self.prompt_builder.build_api_messages,
                chat,
                list(messages),
                activated_lore=activated_lore,
                rag_results=rag_results,
                extra_instruction=extra_instruction,
            )
        )
