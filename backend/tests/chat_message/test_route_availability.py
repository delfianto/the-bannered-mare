"""Tests for BE-08 unified model/route/provider dispatch eligibility enforcement."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from src.chat_message.models import Message, MessageRole
from src.chat_message.repository_async import AsyncMessageRepository
from src.chat_message.schemas import SuggestionMode
from src.chat_message.service import ChatMessageService
from src.chat_session.models import Chat
from src.chat_session.repository_async import AsyncChatRepository
from src.core.exceptions import ValidationError
from src.core.persistence.models import ModelFamily, ModelRegistry, ModelRoute, Provider
from src.prompt_template.prompt_builder import PromptBuilder
from src.prompt_template.repository import PromptTemplateRepository


@pytest.mark.asyncio
@pytest.mark.parametrize("disabled_level", ["model", "route", "provider", "key"])
async def test_disabling_any_level_blocks_json_sse_and_auxiliary_without_dispatch(
    async_db_session: AsyncSession,
    db: Session,
    async_sample_character: Any,
    async_sample_provider: Provider,
    async_sample_model: ModelRegistry,
    disabled_level: str,
) -> None:
    route = await async_db_session.get(ModelRoute, async_sample_model.active_route_id)
    assert route is not None
    if disabled_level == "model":
        async_sample_model.enabled = False
    elif disabled_level == "route":
        route.enabled = False
    elif disabled_level == "provider":
        async_sample_provider.enabled = False
    await async_db_session.commit()

    chat = Chat(character_id=async_sample_character.id, model_id=async_sample_model.id)
    async_db_session.add(chat)
    await async_db_session.commit()
    async_db_session.add(Message(chat_id=chat.id, role=MessageRole.USER, content="Hello?"))
    await async_db_session.commit()

    service = ChatMessageService(
        AsyncMessageRepository(async_db_session),
        AsyncChatRepository(async_db_session),
        PromptBuilder(PromptTemplateRepository(db)),
    )

    has_key = disabled_level != "key"
    expected_msg = {
        "model": "is disabled",
        "route": "route",
        "provider": "disabled",
        "key": "API key",
    }[disabled_level]

    with (
        patch.object(Provider, "has_api_key", return_value=has_key),
        patch("src.chat_message.gateway_factory.ProviderGateway") as mock_gw,
    ):
        # Blocking JSON send
        with pytest.raises(ValidationError, match=expected_msg):
            await service.send_message(chat.id, "Blocked")

        # Streaming SSE send (ValidationError raised before stream starts)
        with pytest.raises(ValidationError, match=expected_msg):
            _ = [e async for e in service.send_message_stream(chat.id, "Blocked")]

        # Blocking & streaming regenerate
        with pytest.raises(ValidationError, match=expected_msg):
            await service.regenerate(chat.id)
        with pytest.raises(ValidationError, match=expected_msg):
            _ = [e async for e in service.regenerate_stream(chat.id)]

        # Auxiliary flows (reply, tones, impersonate, title)
        for mode in (SuggestionMode.REPLY, SuggestionMode.TONES, SuggestionMode.IMPERSONATE):
            with pytest.raises(ValidationError, match=expected_msg):
                await service.generate_suggestions(chat.id, mode=mode)
        with pytest.raises(ValidationError, match=expected_msg):
            await service.generate_title(chat.id)

        mock_gw.assert_not_called()

    # Catalog advertised provider_enabled aligns with route + provider enablement.
    loaded = await AsyncChatRepository(async_db_session).find_by_id_with_relations(chat.id)
    assert loaded is not None and loaded.model is not None
    expected_chain = disabled_level not in {"route", "provider"}
    assert loaded.model.provider_enabled is expected_chain


@pytest.mark.asyncio
async def test_unavailable_configured_task_model_fails_instead_of_falling_back(
    async_db_session: AsyncSession,
    db: Session,
    async_sample_character: Any,
    async_sample_provider: Provider,
    async_sample_family: ModelFamily,
    async_sample_model: ModelRegistry,
) -> None:
    """When task_model is explicitly configured and disabled, never silently bill main model."""
    task_model = ModelRegistry(
        slug="disabled-task",
        display_name="Disabled Task",
        original_identifier="disabled-task",
        model_family_id=async_sample_family.id,
        enabled=False,
    )
    async_db_session.add(task_model)
    await async_db_session.flush()
    task_route = ModelRoute(
        model_registry_id=task_model.id,
        provider_id=async_sample_provider.id,
        model_identifier="disabled-task",
    )
    async_db_session.add(task_route)
    await async_db_session.flush()
    task_model.active_route_id = task_route.id

    chat = Chat(
        character_id=async_sample_character.id,
        model_id=async_sample_model.id,
        task_model_id=task_model.id,
    )
    async_db_session.add(chat)
    await async_db_session.commit()
    async_db_session.add(Message(chat_id=chat.id, role=MessageRole.USER, content="Hi"))
    await async_db_session.commit()

    service = ChatMessageService(
        AsyncMessageRepository(async_db_session),
        AsyncChatRepository(async_db_session),
        PromptBuilder(PromptTemplateRepository(db)),
    )

    with (
        patch.object(Provider, "has_api_key", return_value=True),
        patch("src.chat_message.gateway_factory.ProviderGateway") as mock_gw,
    ):
        with pytest.raises(ValidationError, match="Disabled Task.*disabled"):
            await service.generate_suggestions(chat.id, mode=SuggestionMode.REPLY)
        with pytest.raises(ValidationError, match="Disabled Task.*disabled"):
            await service.generate_title(chat.id)
        mock_gw.assert_not_called()
