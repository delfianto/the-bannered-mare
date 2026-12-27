"""Saved message operations."""

from src.chat_message.models import Message
from src.chat_message.repository_async import AsyncMessageRepository
from src.core.exceptions import NotFoundError
from src.core.persistence import AsyncUnitOfWork


class MessageBookmarkService:
    def __init__(self, repository: AsyncMessageRepository) -> None:
        self.repository = repository
        self.uow = AsyncUnitOfWork(repository.db)

    async def list_saved(self, chat_id: str | None) -> list[Message]:
        """List saved passages, optionally limited to a tale."""
        return await self.repository.find_bookmarked(chat_id)

    async def set_saved(self, message_id: str, saved: bool) -> Message:
        """Set whether the current passage is saved."""
        message = await self.repository.find_by_id(message_id)
        if message is None:
            raise NotFoundError("Message not found")
        message.is_bookmarked = saved
        await self.repository.update(message)
        await self.uow.commit()
        return message
