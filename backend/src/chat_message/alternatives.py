"""Message-alternative (swipe) management, split out of ChatMessageService.

Regeneration preserves the prior reply (including its reasoning) as an
alternative and lets the user switch between them under a short write lock.
"""

from src.chat_message.models import Message
from src.chat_message.repository_async import (
    AsyncMessageAlternativeRepository,
    AsyncMessageRepository,
)
from src.chat_session.repository_async import AsyncChatRepository
from src.core.exceptions import NotFoundError, ValidationError
from src.core.persistence import AsyncUnitOfWork
from src.core.persistence.models import MessageAlternative


class AlternativesService:
    """Store / list / activate regeneration alternatives for a message."""

    def __init__(
        self,
        message_repo: AsyncMessageRepository,
        alt_repo: AsyncMessageAlternativeRepository | None,
        uow: AsyncUnitOfWork | None = None,
        chat_repo: AsyncChatRepository | None = None,
    ) -> None:
        self.message_repo = message_repo
        self.alt_repo = alt_repo
        self.chat_repo = chat_repo
        # Shares the parent's UoW (same session); fallback keeps direct construction valid.
        self.uow = uow or AsyncUnitOfWork(message_repo.db)

    async def store(
        self,
        message: Message,
        new_content: str,
        token_count: int,
        *,
        reasoning: str | None = None,
        tokenizer_name: str | None = None,
        content_hash: str | None = None,
        commit: bool = True,
    ) -> None:
        """Preserve old content + reasoning as an alternative and update the message in place."""
        if not self.alt_repo:
            return

        locked = await self.message_repo.lock_by_id_in_chat(message.id, message.chat_id)
        target = locked or message

        # On first regeneration, preserve original content and reasoning as ordinal 0.
        existing_count = await self.alt_repo.count_by_message_id(target.id)
        if existing_count == 0:
            await self.alt_repo.create(
                MessageAlternative(
                    message_id=target.id,
                    content=target.content,
                    token_count=target.token_count,
                    reasoning_content=target.reasoning_content,
                    ordinal=0,
                )
            )

        next_ordinal = await self.alt_repo.next_ordinal(target.id)
        await self.alt_repo.create(
            MessageAlternative(
                message_id=target.id,
                content=new_content,
                token_count=token_count,
                reasoning_content=reasoning,
                ordinal=next_ordinal,
            )
        )

        if target.content != new_content:
            target.content_revision += 1
            target.embedding_status = "pending"
            target.embedding_error = None
        target.content = new_content
        target.token_count = token_count
        target.token_count_tokenizer = tokenizer_name
        target.token_count_hash = content_hash
        target.reasoning_content = reasoning
        target.active_index = next_ordinal
        await self.message_repo.update(target)
        if target is not message:
            message.content = target.content
            message.token_count = target.token_count
            message.token_count_tokenizer = target.token_count_tokenizer
            message.token_count_hash = target.token_count_hash
            message.reasoning_content = target.reasoning_content
            message.active_index = target.active_index
            message.content_revision = target.content_revision
            message.embedding_status = target.embedding_status
            message.embedding_error = target.embedding_error
        if commit:
            await self.uow.commit()

    async def list(self, chat_id: str, message_id: str) -> list[MessageAlternative]:
        """List all alternatives for a message."""
        message = await self.message_repo.find_by_id_in_chat(message_id, chat_id)
        if not message:
            raise NotFoundError(f"Message '{message_id}' not found")
        if not self.alt_repo:
            return []
        return await self.alt_repo.find_by_message_id(message_id)

    async def activate(self, chat_id: str, message_id: str, alternative_id: str) -> Message:
        """Switch the active alternative (content, tokens, and reasoning) on a message."""
        chat = await self.chat_repo.lock_by_id(chat_id) if self.chat_repo is not None else None
        message = await self.message_repo.lock_by_id_in_chat(message_id, chat_id)
        if not message:
            raise NotFoundError(f"Message '{message_id}' not found")
        if not self.alt_repo:
            raise ValidationError("Alternatives system not available")
        alt = await self.alt_repo.find_by_id(alternative_id)
        if not alt or alt.message_id != message_id:
            raise NotFoundError(
                f"Alternative '{alternative_id}' not found for message '{message_id}'"
            )
        if message.content != alt.content:
            message.content_revision += 1
            message.embedding_status = "pending"
            message.embedding_error = None
        message.content = alt.content
        message.token_count = alt.token_count
        # Invalidate tokenizer metadata so prompt budgeting recounts for the active model.
        message.token_count_tokenizer = None
        message.token_count_hash = None
        # Clear reasoning when activating legacy alternatives that recorded none.
        message.reasoning_content = alt.reasoning_content
        message.active_index = alt.ordinal
        await self.message_repo.update(message)

        if chat is not None:
            chat.transcript_revision += 1
            latest = await self.message_repo.find_latest_by_chat_id(chat_id, limit=1)
            if latest and latest[0].id == message.id:
                chat.preview = alt.content[:50]

        await self.uow.commit()
        return message
