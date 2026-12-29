"""Concurrent streaming tests: independent chats succeed; same-chat overlaps serialize."""

import asyncio
import json
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool
from src.chat_message.models import Message, MessageRole
from src.chat_session.models import Chat
from src.core.persistence import get_async_db, get_db
from src.main import app
from src.provider import Provider
from src.provider.text.adapters import StreamChunk
from src.rag.dependencies import get_retrieval_service

_CONCURRENCY = 10


def _parse_sse_events(lines: list[str]) -> list[dict[str, Any]]:
    """Decode the ``data: {json}`` lines of an SSE stream into event dicts."""
    return [json.loads(line[6:]) for line in lines if line.startswith("data: ")]


def _make_overrides(db_engine: Engine, async_db_engine: AsyncEngine):
    concurrent_sync_engine = create_engine(
        db_engine.url,
        connect_args={"check_same_thread": False, "timeout": 30.0},
        poolclass=NullPool,
    )
    concurrent_async_engine = create_async_engine(
        async_db_engine.url,
        connect_args={"check_same_thread": False, "timeout": 30.0},
        poolclass=NullPool,
    )
    sync_session_local = sessionmaker(
        bind=concurrent_sync_engine, autocommit=False, autoflush=False
    )
    async_session_local = async_sessionmaker(
        bind=concurrent_async_engine, class_=AsyncSession, expire_on_commit=False
    )

    def override_get_db():
        session = sync_session_local()
        try:
            yield session
        finally:
            session.close()

    async def override_get_async_db():
        async with async_session_local() as session:
            yield session

    return concurrent_sync_engine, concurrent_async_engine, override_get_db, override_get_async_db


@pytest.mark.asyncio
async def test_concurrent_streaming_independent_chats(
    async_sample_character: Any,
    async_sample_model: Any,
    test_api_key_env: None,
    async_db_session: AsyncSession,
    db_engine: Engine,
    async_db_engine: AsyncEngine,
):
    """Ten concurrent streams across independent chats must all succeed and persist."""
    chats = [
        Chat(character_id=async_sample_character.id, model_id=async_sample_model.id)
        for _ in range(_CONCURRENCY)
    ]
    async_db_session.add_all(chats)
    await async_db_session.commit()
    chat_ids = [c.id for c in chats]

    async def mock_stream(api_messages: list[dict[str, Any]]):
        await asyncio.sleep(0.01)
        yield StreamChunk(content="Response")
        yield StreamChunk(content=" chunk")
        yield StreamChunk(finish_reason="stop", is_terminal=True)

    sync_engine, conc_async_engine, override_get_db, override_get_async_db = _make_overrides(
        db_engine, async_db_engine
    )

    async def stream_request(client: AsyncClient, chat_id: str, idx: int) -> list[dict[str, Any]]:
        response = await client.post(
            f"/api/chats/{chat_id}/messages?stream=true",
            json={"content": f"Request {idx}"},
        )
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        return _parse_sse_events([line async for line in response.aiter_lines()])

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_async_db] = override_get_async_db
    app.dependency_overrides[get_retrieval_service] = lambda: None
    try:
        with (
            patch.object(Provider, "has_api_key", return_value=True),
            patch("src.chat_message.gateway_factory.ProviderGateway") as mock_gateway_class,
        ):
            mock_client = AsyncMock()
            mock_client.chat_completion_stream = mock_stream
            mock_gateway_class.return_value = mock_client

            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport, base_url="http://test", timeout=30.0
            ) as client:
                streams = await asyncio.gather(
                    *(stream_request(client, cid, i) for i, cid in enumerate(chat_ids))
                )
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_async_db, None)
        app.dependency_overrides.pop(get_retrieval_service, None)
        sync_engine.dispose()
        await conc_async_engine.dispose()

    streamed_message_ids: set[str] = set()
    for events in streams:
        assert events
        assert events[-1]["type"] == "done"
        assert [e for e in events if e["type"] == "error"] == []
        assert events[0]["type"] == "start"
        streamed_message_ids.add(events[0]["message_id"])
        assert "".join(e["content"] for e in events if e["type"] == "text") == "Response chunk"

    assert len(streamed_message_ids) == _CONCURRENCY

    result = await async_db_session.execute(
        select(Message.id).where(Message.role == MessageRole.ASSISTANT)
    )
    persisted_ids = set(result.scalars().all())
    assert persisted_ids == streamed_message_ids


@pytest.mark.asyncio
async def test_overlapping_streams_on_same_chat_serialize(
    async_test_chat_id: str,
    test_api_key_env: None,
    async_db_session: AsyncSession,
    db_engine: Engine,
    async_db_engine: AsyncEngine,
):
    """Overlapping streams on one chat admit exactly one winner and reject the rest."""
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_stream(api_messages: list[dict[str, Any]]):
        started.set()
        await release.wait()
        yield StreamChunk(content="Winner reply")
        yield StreamChunk(finish_reason="stop", is_terminal=True)

    sync_engine, conc_async_engine, override_get_db, override_get_async_db = _make_overrides(
        db_engine, async_db_engine
    )

    async def stream_request(client: AsyncClient, idx: int) -> list[dict[str, Any]]:
        response = await client.post(
            f"/api/chats/{async_test_chat_id}/messages?stream=true",
            json={"content": f"Attempt {idx}"},
        )
        assert response.status_code == 200
        return _parse_sse_events([line async for line in response.aiter_lines()])

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_async_db] = override_get_async_db
    app.dependency_overrides[get_retrieval_service] = lambda: None
    try:
        with (
            patch.object(Provider, "has_api_key", return_value=True),
            patch("src.chat_message.gateway_factory.ProviderGateway") as mock_gateway_class,
        ):
            mock_client = AsyncMock()
            mock_client.chat_completion_stream = slow_stream
            mock_gateway_class.return_value = mock_client

            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport, base_url="http://test", timeout=30.0
            ) as client:
                first = asyncio.create_task(stream_request(client, 0))
                await started.wait()
                competing = await asyncio.gather(*(stream_request(client, i) for i in range(1, 5)))
                release.set()
                winner = await first
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_async_db, None)
        app.dependency_overrides.pop(get_retrieval_service, None)
        sync_engine.dispose()
        await conc_async_engine.dispose()

    assert winner[-1]["type"] == "done"
    assert not any(e["type"] == "error" for e in winner)

    for events in competing:
        assert len(events) == 1
        assert events[0]["type"] == "error"
        assert events[0]["code"] == "generation_in_progress"

    rows = list(
        (
            await async_db_session.execute(
                select(Message)
                .where(Message.chat_id == async_test_chat_id)
                .order_by(Message.created_at, Message.id)
            )
        )
        .scalars()
        .all()
    )
    assert [(m.role, m.content) for m in rows] == [
        (MessageRole.USER, "Attempt 0"),
        (MessageRole.ASSISTANT, "Winner reply"),
    ]
