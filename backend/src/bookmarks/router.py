"""Bookmarks API endpoints for retrieving favorited items"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.character.schemas import CharacterResponse
from src.chat_message.bookmark_service import MessageBookmarkService
from src.chat_message.dependencies import AsyncMessageRepositoryDep
from src.chat_message.schemas import MessageResponse
from src.chat_session.dependencies import ChatServiceDep
from src.chat_session.schemas import ChatResponse
from src.core.schemas import PaginatedResponse, collection_response

router = APIRouter(prefix="/api/bookmarks", tags=["bookmarks"])


@router.get("/sessions", response_model=PaginatedResponse[ChatResponse])
def get_bookmarked_sessions(service: ChatServiceDep):
    """Get all bookmarked chat sessions"""
    chats = service.list_bookmarked()
    return collection_response([ChatResponse.model_validate(c) for c in chats])


@router.get("/characters", response_model=PaginatedResponse[CharacterResponse])
def get_bookmarked_characters():
    """Get all favorited characters (placeholder until favoriting lands)."""
    return collection_response([])


class MessageBookmarkUpdate(BaseModel):
    """Desired bookmark state for a passage."""

    is_bookmarked: bool


def get_message_bookmark_service(repository: AsyncMessageRepositoryDep) -> MessageBookmarkService:
    return MessageBookmarkService(repository)


MessageBookmarkServiceDep = Annotated[MessageBookmarkService, Depends(get_message_bookmark_service)]


@router.get("/messages", response_model=PaginatedResponse[MessageResponse])
async def get_bookmarked_messages(service: MessageBookmarkServiceDep, chat_id: str | None = None):
    """List saved passages, optionally scoped to one tale."""
    messages = await service.list_saved(chat_id)
    return collection_response([MessageResponse.model_validate(message) for message in messages])


@router.put("/messages/{message_id}", response_model=MessageResponse)
async def update_message_bookmark(
    message_id: str, update: MessageBookmarkUpdate, service: MessageBookmarkServiceDep
):
    """Save or unsave a passage."""
    return await service.set_saved(message_id, update.is_bookmarked)
