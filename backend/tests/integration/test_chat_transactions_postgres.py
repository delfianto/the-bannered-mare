"""PostgreSQL integration tests for BE-01 (turn serialization) and BE-02 (TX release)."""

from __future__ import annotations

import asyncio
import importlib.util
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import sqlalchemy as sa
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool, QueuePool
from src.chat_message.alternatives import AlternativesService
from src.chat_message.models import ChatGenerationClaim, Message, MessageRole
from src.chat_message.repository_async import (
    AsyncGenerationClaimRepository,
    AsyncMessageAlternativeRepository,
    AsyncMessageRepository,
)
from src.chat_message.service import ChatMessageService
from src.chat_session.models import Chat
from src.chat_session.repository_async import AsyncChatRepository
from src.core.exceptions import ConflictError, ProviderException
from src.core.persistence.database import get_async_db_url
from src.core.persistence.enums import ProviderType
from src.core.persistence.models import (
    Character,
    MessageAlternative,
    ModelFamily,
    ModelRegistry,
    ModelRoute,
    PromptTemplate,
    Provider,
)
from src.lore.repository import LoreEntryRepository, LoreRepository
from src.lore.service import LoreService
from src.prompt_template.prompt_builder import PromptBuilder
from src.prompt_template.repository import PromptTemplateRepository
from src.provider.adapters.base import CompletionResponse, StreamChunk, TokenUsage

pytestmark = [pytest.mark.postgres, pytest.mark.integration]


def _pg_url() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith("postgresql"):
        pytest.skip("DATABASE_URL not set to a PostgreSQL instance")
    return url


async def _seed_chat_graph(
    session_factory: async_sessionmaker[AsyncSession],
) -> tuple[str, str]:
    """Create an isolated character + provider + model + template + chat; return (chat_id, char_id)."""
    async with session_factory() as s:
        provider = Provider(name=f"PGTest-{id(s)}", provider_type=ProviderType.OPENAI)
        family = ModelFamily(
            name="PGTest GPT",
            family_identifier=f"pgtest.gpt.{id(s)}",
            provider_types=["openai"],
            parameters={"temperature": {"type": "float", "default": 0.7}},
        )
        char = Character(name="Lyra", description="A test bard")
        template = PromptTemplate(
            name=f"PGTest Tpl {id(s)}",
            system_template="You are {{char}}.",
            is_default=False,
        )
        s.add_all([provider, family, char, template])
        await s.flush()

        model = ModelRegistry(
            slug=f"pgtest-model-{id(s)}",
            display_name="PGTest Model",
            original_identifier="pgtest-model",
            model_family_id=family.id,
            template_id=template.id,
        )
        s.add(model)
        await s.flush()

        route = ModelRoute(
            model_registry_id=model.id,
            provider_id=provider.id,
            model_identifier="pgtest-model",
        )
        s.add(route)
        await s.flush()
        model.active_route_id = route.id

        chat = Chat(character_id=char.id, model_id=model.id, template_id=template.id)
        s.add(chat)
        await s.commit()
        return chat.id, char.id


async def _cleanup_character(
    session_factory: async_sessionmaker[AsyncSession], chat_id: str, char_id: str
) -> None:
    async with session_factory() as s:
        chat = await s.get(Chat, chat_id)
        model_id = chat.model_id if chat else None
        template_id = chat.template_id if chat else None
        await s.execute(delete(Chat).where(Chat.id == chat_id))
        await s.execute(delete(Character).where(Character.id == char_id))
        if model_id:
            model = await s.get(ModelRegistry, model_id)
            if model:
                family_id = model.model_family_id
                await s.execute(delete(ModelRoute).where(ModelRoute.model_registry_id == model_id))
                await s.execute(delete(ModelRegistry).where(ModelRegistry.id == model_id))
                await s.execute(delete(ModelFamily).where(ModelFamily.id == family_id))
        if template_id:
            await s.execute(delete(PromptTemplate).where(PromptTemplate.id == template_id))
        await s.execute(delete(Provider).where(Provider.name.like("PGTest-%")))
        await s.commit()


def _make_service(
    async_session: AsyncSession,
    sync_session: Any,
    session_factory: async_sessionmaker[AsyncSession],
) -> ChatMessageService:
    return ChatMessageService(
        message_repo=AsyncMessageRepository(async_session),
        chat_repo=AsyncChatRepository(async_session),
        prompt_builder=PromptBuilder(PromptTemplateRepository(sync_session)),
        lore_service=LoreService(LoreRepository(sync_session), LoreEntryRepository(sync_session)),
        alt_repo=AsyncMessageAlternativeRepository(async_session),
        claim_repo=AsyncGenerationClaimRepository(async_session),
        async_session_factory=session_factory,
    )


@pytest.mark.asyncio
async def test_pg_overlapping_sends_and_regenerations_serialize() -> None:
    url = _pg_url()
    async_engine = create_async_engine(get_async_db_url(url), poolclass=NullPool)
    sync_engine = sa.create_engine(url, poolclass=NullPool)
    async_factory = async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)
    sync_factory = sessionmaker(sync_engine, autocommit=False, autoflush=False)

    chat_id, char_id = await _seed_chat_graph(async_factory)
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_completion(_messages: list[dict[str, Any]]) -> CompletionResponse:
        started.set()
        await release.wait()
        return CompletionResponse(
            content="Reply to winner",
            reasoning="Winner thought",
            finish_reason="stop",
            usage=TokenUsage(output_tokens=4),
        )

    try:
        with (
            patch.object(Provider, "has_api_key", return_value=True),
            patch("src.chat_message.gateway_factory.ProviderGateway") as mock_gw,
        ):
            mock_client = AsyncMock()
            mock_client.chat_completion = AsyncMock(side_effect=slow_completion)
            mock_gw.return_value = mock_client

            async with async_factory() as s1, async_factory() as s2:
                with sync_factory() as syn1, sync_factory() as syn2:
                    svc1 = _make_service(s1, syn1, async_factory)
                    svc2 = _make_service(s2, syn2, async_factory)

                    task1 = asyncio.create_task(svc1.send_message(chat_id, "Prompt A"))
                    await started.wait()

                    with pytest.raises(ConflictError) as conflict_exc:
                        await svc2.send_message(chat_id, "Prompt B")
                    assert conflict_exc.value.detail == {"code": "generation_in_progress"}

                    release.set()
                    winner = await task1
                    assert winner.content == "Reply to winner"

        # Verify exact persisted transcript and preview.
        async with async_factory() as s:
            rows = list(
                (
                    await s.execute(
                        select(Message)
                        .where(Message.chat_id == chat_id)
                        .order_by(Message.created_at, Message.id)
                    )
                )
                .scalars()
                .all()
            )
            assert [(m.role, m.content) for m in rows] == [
                (MessageRole.USER, "Prompt A"),
                (MessageRole.ASSISTANT, "Reply to winner"),
            ]
            chat = await s.get(Chat, chat_id)
            assert chat is not None and chat.preview == "Reply to winner"

            # Direct concurrent AlternativesService.store calls serialize via row lock.
            assistant_id = rows[1].id

        async def store_alt(idx: int) -> None:
            async with async_factory() as s:
                alts = AlternativesService(
                    AsyncMessageRepository(s),
                    AsyncMessageAlternativeRepository(s),
                    chat_repo=AsyncChatRepository(s),
                )
                msg = await AsyncMessageRepository(s).find_by_id_in_chat(assistant_id, chat_id)
                assert msg is not None
                await alts.store(msg, f"Alt {idx}", 2, reasoning=f"Reason {idx}")

        await asyncio.gather(*(store_alt(i) for i in range(1, 4)))

        async with async_factory() as s:
            stored_alts = list(
                (
                    await s.execute(
                        select(MessageAlternative)
                        .where(MessageAlternative.message_id == assistant_id)
                        .order_by(MessageAlternative.ordinal)
                    )
                )
                .scalars()
                .all()
            )
            assert [a.ordinal for a in stored_alts] == [0, 1, 2, 3]
            assert stored_alts[0].content == "Reply to winner"
            assert stored_alts[0].reasoning_content == "Winner thought"
    finally:
        await _cleanup_character(async_factory, chat_id, char_id)
        await async_engine.dispose()
        sync_engine.dispose()


@pytest.mark.asyncio
async def test_pg_edit_and_swipe_invalidate_inflight_generation_and_release_connections() -> None:
    url = _pg_url()
    # Deliberately tiny pools (size=1, overflow=0) prove BE-02 releases connections before waiting.
    async_engine = create_async_engine(
        get_async_db_url(url), pool_size=1, max_overflow=0, pool_timeout=2.0
    )
    sync_engine = sa.create_engine(
        url, poolclass=QueuePool, pool_size=1, max_overflow=0, pool_timeout=2.0
    )
    async_factory = async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)
    sync_factory = sessionmaker(sync_engine, autocommit=False, autoflush=False)

    # Separate observer engine to inspect pg_stat_activity without touching the 1-slot pool.
    observer_engine = create_async_engine(get_async_db_url(url), poolclass=NullPool)

    chat_id, char_id = await _seed_chat_graph(async_factory)
    started = asyncio.Event()
    release = asyncio.Event()

    async def paused_completion(_messages: list[dict[str, Any]]) -> CompletionResponse:
        started.set()
        await release.wait()
        return CompletionResponse(
            content="Stale reply", finish_reason="stop", usage=TokenUsage(output_tokens=2)
        )

    try:
        with (
            patch.object(Provider, "has_api_key", return_value=True),
            patch("src.chat_message.gateway_factory.ProviderGateway") as mock_gw,
        ):
            mock_client = AsyncMock()
            mock_client.chat_completion = AsyncMock(side_effect=paused_completion)
            mock_gw.return_value = mock_client

            async with async_factory() as s_gen:
                with sync_factory() as syn_gen:
                    svc_gen = _make_service(s_gen, syn_gen, async_factory)
                    gen_task = asyncio.create_task(svc_gen.send_message(chat_id, "First prompt"))
                    await started.wait()

                    # BE-02 check: zero pooled connections held while waiting on the fake provider!
                    assert cast(QueuePool, async_engine.pool).checkedout() == 0
                    assert cast(QueuePool, sync_engine.pool).checkedout() == 0

                    # A concurrent DB read succeeds immediately through the same 1-connection pool.
                    async with async_factory() as s_reader:
                        read_chat = await s_reader.get(Chat, chat_id)
                        assert read_chat is not None
                        await s_reader.commit()

                    async with observer_engine.connect() as obs:
                        idle_in_tx = (
                            await obs.execute(
                                text(
                                    "SELECT count(*) FROM pg_stat_activity "
                                    "WHERE datname = current_database() "
                                    "AND state = 'idle in transaction' "
                                    "AND pid <> pg_backend_pid()"
                                )
                            )
                        ).scalar_one()
                        assert idle_in_tx == 0

                    # Edit the prompt while generation is paused -> finalization must conflict.
                    async with async_factory() as s_edit:
                        with sync_factory() as syn_edit:
                            svc_edit = _make_service(s_edit, syn_edit, async_factory)
                            msgs = await AsyncMessageRepository(s_edit).find_by_chat_id(chat_id)
                            assert len(msgs) == 1
                            await svc_edit.edit_message(chat_id, msgs[0].id, "Edited mid-flight")

                    release.set()
                    with pytest.raises(ConflictError) as exc_info:
                        await gen_task
                    assert exc_info.value.detail == {"code": "stale_generation"}

            # Claim released and dangling user turn preserved; retrying via JSON AND SSE works.
            async with async_factory() as s_check:
                assert (
                    await AsyncGenerationClaimRepository(s_check).find_by_chat_id(chat_id) is None
                )

            # Failure path preserves user turn and releases claim.
            mock_client.chat_completion = AsyncMock(side_effect=RuntimeError("provider down"))
            async with async_factory() as s_fail:
                with sync_factory() as syn_fail:
                    svc_fail = _make_service(s_fail, syn_fail, async_factory)
                    with pytest.raises(ProviderException):
                        await svc_fail.regenerate(chat_id)

            async with async_factory() as s_retry:
                assert (
                    await AsyncGenerationClaimRepository(s_retry).find_by_chat_id(chat_id) is None
                )

                async def recover_stream(_msgs: list[dict[str, Any]]):
                    yield StreamChunk(content="Recovered via SSE")
                    yield StreamChunk(finish_reason="stop", is_terminal=True)

                mock_client.chat_completion_stream = MagicMock(side_effect=recover_stream)
                with sync_factory() as syn_retry:
                    svc_retry = _make_service(s_retry, syn_retry, async_factory)
                    events = [e async for e in svc_retry.regenerate_stream(chat_id)]
                assert events[-1].type == "done"

            # Verify swipe during active generation invalidates stale completion too.
            async with async_factory() as s_alt:
                msg_rows = await AsyncMessageRepository(s_alt).find_by_chat_id(chat_id)
                assistant_msg = msg_rows[-1]
                s_alt.add_all(
                    [
                        MessageAlternative(
                            message_id=assistant_msg.id,
                            content="Recovered via SSE",
                            token_count=3,
                            reasoning_content="SSE reason",
                            ordinal=0,
                        ),
                        MessageAlternative(
                            message_id=assistant_msg.id,
                            content="Alt swipe",
                            token_count=2,
                            reasoning_content=None,
                            ordinal=1,
                        ),
                    ]
                )
                await s_alt.commit()
                alt_rows = list(
                    (
                        await s_alt.execute(
                            select(MessageAlternative)
                            .where(MessageAlternative.message_id == assistant_msg.id)
                            .order_by(MessageAlternative.ordinal)
                        )
                    )
                    .scalars()
                    .all()
                )
                swipe_alt_id = alt_rows[1].id
                assistant_id = assistant_msg.id

            started.clear()
            release.clear()
            mock_client.chat_completion = AsyncMock(side_effect=paused_completion)

            async with async_factory() as s_regen:
                with sync_factory() as syn_regen:
                    svc_regen = _make_service(s_regen, syn_regen, async_factory)
                    regen_task = asyncio.create_task(svc_regen.regenerate(chat_id))
                    await started.wait()

                    async with async_factory() as s_swipe:
                        with sync_factory() as syn_swipe:
                            svc_swipe = _make_service(s_swipe, syn_swipe, async_factory)
                            await svc_swipe.activate_alternative(
                                chat_id, assistant_id, swipe_alt_id
                            )

                    release.set()
                    with pytest.raises(ConflictError) as swipe_exc:
                        await regen_task
                    assert swipe_exc.value.detail == {"code": "stale_generation"}

            # Expired claim recovery + cancellation cleanup.
            async with async_factory() as s_exp:
                msg_rows = await AsyncMessageRepository(s_exp).find_by_chat_id(chat_id)
                s_exp.add(
                    ChatGenerationClaim(
                        chat_id=chat_id,
                        claim_id="expiredpg001",
                        source_message_id=msg_rows[-1].id,
                        expected_revision=0,
                        started_at=datetime.now(UTC) - timedelta(minutes=10),
                        expires_at=datetime.now(UTC) - timedelta(minutes=1),
                    )
                )
                await s_exp.commit()

                started.clear()
                release.clear()
                with sync_factory() as syn_exp:
                    cancel_task = asyncio.create_task(
                        _make_service(s_exp, syn_exp, async_factory).regenerate(chat_id)
                    )
                    await started.wait()
                    cancel_task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await cancel_task

                assert await AsyncGenerationClaimRepository(s_exp).find_by_chat_id(chat_id) is None
                await s_exp.commit()
                assert cast(QueuePool, async_engine.pool).checkedout() == 0
                assert cast(QueuePool, sync_engine.pool).checkedout() == 0
    finally:
        await _cleanup_character(async_factory, chat_id, char_id)
        await observer_engine.dispose()
        await async_engine.dispose()
        sync_engine.dispose()


def test_migration_duplicate_ordinal_repair_preserves_visible_alternative(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The migration repair helper renumbers [0, 0, 1, 1] and tracks active_index."""
    migration_path = (
        Path(__file__).resolve().parents[2]
        / "alembic"
        / "versions"
        / "a1c2e3f4b5d6_serialize_chat_generations_and_alt_reasoning.py"
    )
    # backend/alembic/__init__.py shadows the alembic library inside pytest.
    monkeypatch.setitem(sys.modules, "alembic", SimpleNamespace(op=None))
    spec = importlib.util.spec_from_file_location("migration_be01", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    engine = sa.create_engine("sqlite:///:memory:")
    metadata = sa.MetaData()
    messages = sa.Table(
        "messages",
        metadata,
        sa.Column("id", sa.String(12), primary_key=True),
        sa.Column("content", sa.Text),
        sa.Column("active_index", sa.Integer),
    )
    alts = sa.Table(
        "message_alternatives",
        metadata,
        sa.Column("id", sa.String(12), primary_key=True),
        sa.Column("message_id", sa.String(12)),
        sa.Column("content", sa.Text),
        sa.Column("ordinal", sa.Integer),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    metadata.create_all(engine)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(messages.insert().values(id="m1", content="visible", active_index=1))
        conn.execute(
            alts.insert(),
            [
                {
                    "id": "a1",
                    "message_id": "m1",
                    "content": "first",
                    "ordinal": 0,
                    "created_at": base,
                },
                {
                    "id": "a2",
                    "message_id": "m1",
                    "content": "second",
                    "ordinal": 0,
                    "created_at": base + timedelta(seconds=1),
                },
                {
                    "id": "a3",
                    "message_id": "m1",
                    "content": "visible",
                    "ordinal": 1,
                    "created_at": base + timedelta(seconds=2),
                },
                {
                    "id": "a4",
                    "message_id": "m1",
                    "content": "fourth",
                    "ordinal": 1,
                    "created_at": base + timedelta(seconds=3),
                },
            ],
        )
        module._repair_duplicate_alternative_ordinals(conn)  # pyright: ignore[reportPrivateUsage]

        repaired = conn.execute(
            sa.select(alts.c.id, alts.c.content, alts.c.ordinal).order_by(alts.c.ordinal)
        ).all()
        active_index = conn.execute(
            sa.select(messages.c.active_index).where(messages.c.id == "m1")
        ).scalar_one()

    assert [r.ordinal for r in repaired] == [0, 1, 2, 3]
    assert repaired[active_index][1] == "visible"
    engine.dispose()
