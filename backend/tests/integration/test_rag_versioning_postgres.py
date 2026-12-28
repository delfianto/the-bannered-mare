"""PostgreSQL + VectorChord tests for BE-05 versioned embeddings & recoverable indexing."""

from __future__ import annotations

import asyncio
import os
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import sqlalchemy as sa
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool
from src.chat_message.alternatives import AlternativesService
from src.chat_message.repository_async import (
    AsyncGenerationClaimRepository,
    AsyncMessageAlternativeRepository,
    AsyncMessageRepository,
)
from src.chat_message.service import ChatMessageService
from src.chat_session.models import Chat
from src.chat_session.repository_async import AsyncChatRepository
from src.core.config import settings
from src.core.persistence.database import get_async_db_url
from src.core.persistence.enums import ProviderType
from src.core.persistence.models import (
    Character,
    DataBankEntry,
    MessageAlternative,
    ModelFamily,
    ModelRegistry,
    ModelRoute,
    PromptTemplate,
    Provider,
)
from src.prompt_template.prompt_builder import PromptBuilder
from src.prompt_template.repository import PromptTemplateRepository
from src.provider.adapters.base import StreamChunk
from src.rag.embedding_service import EmbeddingService
from src.rag.indexing import active_embedding_config, flush_index_tasks
from src.rag.repository import DataBankRepository
from src.rag.repository_async import AsyncEmbeddingRepository
from src.rag.retrieval_service import RetrievalService
from src.rag.service import DataBankService
from src.rag.write_service import DataBankWriteService

pytestmark = [pytest.mark.postgres, pytest.mark.integration]

DIM = 768


def _pad(prefix: list[float]) -> list[float]:
    return prefix + [0.0] * (DIM - len(prefix))


def _pg_url() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith("postgresql"):
        pytest.skip("DATABASE_URL not set to a PostgreSQL instance")
    return url


@pytest.mark.asyncio
async def test_pg_data_bank_failed_reindex_excludes_stale_and_recovers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = _pg_url()
    async_engine = create_async_engine(get_async_db_url(url), poolclass=NullPool)
    sync_engine = sa.create_engine(url, poolclass=NullPool)
    async_factory = async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)
    sync_factory = sessionmaker(sync_engine, autocommit=False, autoflush=False)

    monkeypatch.setattr(settings.rag.embedding, "provider", "llamacpp")
    monkeypatch.setattr(settings.rag.embedding, "model", "embed-a")
    monkeypatch.setattr(settings.rag.embedding, "dimensions", DIM)

    entry_id: str | None = None
    try:
        mock_embed = EmbeddingService.__new__(EmbeddingService)
        mock_embed.embed_documents = AsyncMock(return_value=[_pad([1.0, 0.0, 0.0])])
        mock_embed.embed_query = AsyncMock(return_value=_pad([1.0, 0.0, 0.0]))

        with sync_factory() as sync_s:
            async with async_factory() as async_s:
                retrieval = RetrievalService(
                    mock_embed,
                    AsyncEmbeddingRepository(async_s),
                    DataBankRepository(sync_s),
                    release_read_transactions=True,
                )
                writer = DataBankWriteService(
                    DataBankService(DataBankRepository(sync_s)), retrieval
                )
                entry = await writer.create(name="entry", content="old text", scope="global")
                entry_id = entry.id

                hits = await retrieval.retrieve(chat_id="unused", query_text="q", threshold=0.5)
                assert [h.content for h in hits] == ["old text"]

                # Update fails during embedding -> superseded "old text" must NEVER be retrieved.
                mock_embed.embed_documents = AsyncMock(side_effect=RuntimeError("embed offline"))
                await writer.update(entry_id=entry.id, content="new text")

                stale_hits = await retrieval.retrieve(
                    chat_id="unused", query_text="q", threshold=0.5
                )
                assert stale_hits == []

                saved = await async_s.get(DataBankEntry, entry.id)
                assert saved is not None
                assert saved.content == "new text"
                assert saved.content_revision == 2
                assert saved.embedding_status == "failed"
                assert "embed offline" in (saved.embedding_error or "")

                # An older revision job cannot overwrite revision 2.
                mock_embed.embed_documents = AsyncMock(return_value=[_pad([1.0, 0.0, 0.0])])
                cfg_key, model_name, dims = active_embedding_config()
                published_stale = await retrieval.vectorize_data_bank_entry(
                    entry_id=entry.id,
                    content="old text",
                    model_name=model_name,
                    dimensions=dims,
                    source_revision=1,
                    config_key=cfg_key,
                )
                assert published_stale is False

                # Retry makes "new text" searchable.
                summary = await retrieval.reindex_pending_and_stale()
                assert summary["data_bank_indexed"] >= 1
                recovered_hits = await retrieval.retrieve(
                    chat_id="unused", query_text="q", threshold=0.5
                )
                assert [h.content for h in recovered_hits] == ["new text"]

                # Same-dimension model switch excludes old vectors until rebuilt.
                monkeypatch.setattr(settings.rag.embedding, "model", "embed-b")
                switched_hits = await retrieval.retrieve(
                    chat_id="unused", query_text="q", threshold=0.5
                )
                assert switched_hits == []

                rebuilt = await retrieval.reindex_pending_and_stale()
                assert rebuilt["data_bank_indexed"] >= 1
                rebuilt_hits = await retrieval.retrieve(
                    chat_id="unused", query_text="q", threshold=0.5
                )
                assert [h.content for h in rebuilt_hits] == ["new text"]
    finally:
        if entry_id:
            async with async_factory() as s:
                await s.execute(delete(DataBankEntry).where(DataBankEntry.id == entry_id))
                await s.commit()
        await async_engine.dispose()
        sync_engine.dispose()


@pytest.mark.asyncio
async def test_pg_message_edit_alt_activation_and_nonblocking_sse_done(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = _pg_url()
    async_engine = create_async_engine(get_async_db_url(url), poolclass=NullPool)
    sync_engine = sa.create_engine(url, poolclass=NullPool)
    async_factory = async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)
    sync_factory = sessionmaker(sync_engine, autocommit=False, autoflush=False)

    monkeypatch.setattr(settings.rag, "vectorize_messages", True)
    monkeypatch.setattr(settings.rag.embedding, "provider", "llamacpp")
    monkeypatch.setattr(settings.rag.embedding, "model", "embed-msg")
    monkeypatch.setattr(settings.rag.embedding, "dimensions", DIM)

    embed_started = asyncio.Event()
    embed_release = asyncio.Event()

    async def slow_embed(_texts: list[str]) -> list[list[float]]:
        embed_started.set()
        await embed_release.wait()
        return [_pad([1.0, 0.0, 0.0])]

    char_id: str | None = None
    chat_id: str | None = None
    try:
        async with async_factory() as s:
            provider = Provider(name=f"BGRag-{id(s)}", provider_type=ProviderType.OPENAI)
            family = ModelFamily(
                name="BGRag Family",
                family_identifier=f"bgrag.{id(s)}",
                provider_types=["openai"],
            )
            char = Character(name="Iris")
            tpl = PromptTemplate(name=f"BGRag Tpl {id(s)}", system_template="You are {{char}}.")
            s.add_all([provider, family, char, tpl])
            await s.flush()
            model = ModelRegistry(
                slug=f"bgrag-model-{id(s)}",
                display_name="BGRag Model",
                original_identifier="bgrag-model",
                model_family_id=family.id,
                template_id=tpl.id,
            )
            s.add(model)
            await s.flush()
            route = ModelRoute(
                model_registry_id=model.id,
                provider_id=provider.id,
                model_identifier="bgrag-model",
            )
            s.add(route)
            await s.flush()
            model.active_route_id = route.id
            chat = Chat(character_id=char.id, model_id=model.id, template_id=tpl.id)
            s.add(chat)
            await s.commit()
            char_id = char.id
            chat_id = chat.id

        mock_embed = EmbeddingService.__new__(EmbeddingService)
        mock_embed.embed_documents = AsyncMock(side_effect=slow_embed)
        mock_embed.embed_query = AsyncMock(return_value=_pad([1.0, 0.0, 0.0]))

        async def fast_stream(_msgs: list[dict[str, Any]]):
            yield StreamChunk(content="Original assistant reply")
            yield StreamChunk(finish_reason="stop", is_terminal=True)

        with (
            sync_factory() as sync_s,
            patch.object(Provider, "has_api_key", return_value=True),
            patch("src.chat_message.gateway_factory.ProviderGateway") as mock_gw,
        ):
            async with async_factory() as async_s:
                mock_client = AsyncMock()
                mock_client.chat_completion_stream = MagicMock(side_effect=fast_stream)
                mock_gw.return_value = mock_client

                retrieval = RetrievalService(
                    mock_embed,
                    AsyncEmbeddingRepository(async_s),
                    DataBankRepository(sync_s),
                    release_read_transactions=True,
                )
                service = ChatMessageService(
                    message_repo=AsyncMessageRepository(async_s),
                    chat_repo=AsyncChatRepository(async_s),
                    prompt_builder=PromptBuilder(PromptTemplateRepository(sync_s)),
                    alt_repo=AsyncMessageAlternativeRepository(async_s),
                    retrieval_service=retrieval,
                    claim_repo=AsyncGenerationClaimRepository(async_s),
                    async_session_factory=async_factory,
                )
                # SSE done arrives BEFORE paused embedding finishes!
                events = [e async for e in service.send_message_stream(chat_id, "First user text")]
                assert events[-1].type == "done"
                assert not embed_release.is_set()

                embed_release.set()
                await flush_index_tasks()

                # Both turns are searchable now.
                hits = await retrieval.retrieve(chat_id=chat_id, query_text="q", threshold=0.5)
                assert {"First user text", "Original assistant reply"} <= {h.content for h in hits}

                # Edit user turn -> old vector immediately excluded; reindex restores new text.
                msgs = await AsyncMessageRepository(async_s).find_by_chat_id(chat_id)
                user_msg_id, assistant_msg_id = msgs[0].id, msgs[1].id
                await service.edit_message(chat_id, user_msg_id, "Edited user text")
                await flush_index_tasks()
                hits_after_edit = await retrieval.retrieve(
                    chat_id=chat_id, query_text="q", threshold=0.5
                )
                assert "First user text" not in {h.content for h in hits_after_edit}
                assert "Edited user text" in {h.content for h in hits_after_edit}

                # Activate alternative -> old reply vector immediately excluded.
                async_s.add(
                    MessageAlternative(
                        message_id=assistant_msg_id,
                        content="Swiped reply",
                        token_count=2,
                        ordinal=0,
                    )
                )
                await async_s.commit()
                alt = (
                    await AlternativesService(
                        AsyncMessageRepository(async_s),
                        AsyncMessageAlternativeRepository(async_s),
                        chat_repo=AsyncChatRepository(async_s),
                    ).list(chat_id, assistant_msg_id)
                )[0]
                mock_embed.embed_documents = AsyncMock(side_effect=RuntimeError("down"))
                await service.activate_alternative(chat_id, assistant_msg_id, alt.id)
                await flush_index_tasks()
                hits_after_swipe = await retrieval.retrieve(
                    chat_id=chat_id, query_text="q", threshold=0.5
                )
                assert "Original assistant reply" not in {h.content for h in hits_after_swipe}
    finally:
        await flush_index_tasks()
        async with async_factory() as s:
            if chat_id:
                chat = await s.get(Chat, chat_id)
                model_id = chat.model_id if chat else None
                template_id = chat.template_id if chat else None
                await s.execute(delete(Chat).where(Chat.id == chat_id))
                if model_id:
                    model = await s.get(ModelRegistry, model_id)
                    if model:
                        family_id = model.model_family_id
                        await s.execute(
                            delete(ModelRoute).where(ModelRoute.model_registry_id == model_id)
                        )
                        await s.execute(delete(ModelRegistry).where(ModelRegistry.id == model_id))
                        await s.execute(delete(ModelFamily).where(ModelFamily.id == family_id))
                if template_id:
                    await s.execute(delete(PromptTemplate).where(PromptTemplate.id == template_id))
            if char_id:
                await s.execute(delete(Character).where(Character.id == char_id))
            await s.execute(delete(Provider).where(Provider.name.like("BGRag-%")))
            await s.commit()
        await async_engine.dispose()
        sync_engine.dispose()
