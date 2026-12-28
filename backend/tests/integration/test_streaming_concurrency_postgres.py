"""Focused PostgreSQL HTTP/SSE concurrency regressions (BE-10).

Exercises the real FastAPI app over independent PostgreSQL connections (not a
shared SQLite pool) with controlled latency and deterministic ordering, matching
every terminal SSE event to its exact persisted reply and transcript order.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
import sqlalchemy as sa
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool
from src.chat_message.models import Message, MessageRole
from src.chat_session.models import Chat
from src.core.persistence import get_async_db, get_db
from src.core.persistence.database import get_async_db_url
from src.core.persistence.enums import ProviderType
from src.core.persistence.models import (
    Character,
    ModelFamily,
    ModelRegistry,
    ModelRoute,
    PromptTemplate,
    Provider,
)
from src.main import app
from src.provider.adapters.base import StreamChunk
from src.rag.dependencies import get_retrieval_service

pytestmark = [pytest.mark.postgres, pytest.mark.integration]


def _pg_url() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith("postgresql"):
        pytest.skip("DATABASE_URL not set to a PostgreSQL instance")
    return url


def _parse_sse(lines: list[str]) -> list[dict[str, Any]]:
    return [json.loads(line[6:]) for line in lines if line.startswith("data: ")]


@pytest.mark.asyncio
async def test_pg_sse_independent_chats_and_same_chat_overlap_exact_outcomes() -> None:
    url = _pg_url()
    async_engine = create_async_engine(get_async_db_url(url), poolclass=NullPool)
    sync_engine = sa.create_engine(url, poolclass=NullPool)
    async_factory = async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)
    sync_factory = sessionmaker(sync_engine, autocommit=False, autoflush=False)

    created_chat_ids: list[str] = []
    char_id: str | None = None
    model_id: str | None = None
    family_id: str | None = None
    template_id: str | None = None

    def override_get_db():
        with sync_factory() as s:
            yield s

    async def override_get_async_db():
        async with async_factory() as s:
            yield s

    try:
        async with async_factory() as s:
            provider = Provider(name=f"BE10-{id(s)}", provider_type=ProviderType.OPENAI)
            family = ModelFamily(
                name="BE10 Family",
                family_identifier=f"be10.{id(s)}",
                provider_types=["openai"],
            )
            char = Character(name="Serana")
            tpl = PromptTemplate(name=f"BE10 Tpl {id(s)}", system_template="You are {{char}}.")
            s.add_all([provider, family, char, tpl])
            await s.flush()
            model = ModelRegistry(
                slug=f"be10-model-{id(s)}",
                display_name="BE10 Model",
                original_identifier="be10-model",
                model_family_id=family.id,
                template_id=tpl.id,
            )
            s.add(model)
            await s.flush()
            route = ModelRoute(
                model_registry_id=model.id,
                provider_id=provider.id,
                model_identifier="be10-model",
            )
            s.add(route)
            await s.flush()
            model.active_route_id = route.id

            chats = [
                Chat(character_id=char.id, model_id=model.id, template_id=tpl.id) for _ in range(7)
            ]
            s.add_all(chats)
            await s.commit()
            created_chat_ids = [c.id for c in chats]
            char_id = char.id
            model_id = model.id
            family_id = family.id
            template_id = tpl.id

        independent_ids = created_chat_ids[:6]
        overlap_id = created_chat_ids[6]

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_async_db] = override_get_async_db
        app.dependency_overrides[get_retrieval_service] = lambda: None

        # Part 1: 6 independent chats with staggered latency -> exact 6-for-6 persisted match.
        async def staggered_stream(api_messages: list[dict[str, Any]]):
            prompt = api_messages[-1]["content"]
            idx = int(prompt.split()[-1])
            await asyncio.sleep(0.01 * (6 - idx))
            yield StreamChunk(content=f"Reply {idx}")
            yield StreamChunk(finish_reason="stop", is_terminal=True)

        with (
            patch.object(Provider, "has_api_key", return_value=True),
            patch("src.chat_message.gateway_factory.ProviderGateway") as mock_gw,
        ):
            mock_client = AsyncMock()
            mock_client.chat_completion_stream = staggered_stream
            mock_gw.return_value = mock_client

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test", timeout=30.0
            ) as client:

                async def post_stream(chat_id: str, idx: int) -> list[dict[str, Any]]:
                    resp = await client.post(
                        f"/api/chats/{chat_id}/messages?stream=true",
                        json={"content": f"Prompt {idx}"},
                    )
                    assert resp.status_code == 200
                    return _parse_sse([line async for line in resp.aiter_lines()])

                results = await asyncio.gather(
                    *(post_stream(cid, i) for i, cid in enumerate(independent_ids))
                )

        async with async_factory() as s:
            for idx, (cid, events) in enumerate(zip(independent_ids, results, strict=True)):
                assert events[0]["type"] == "start"
                assert events[-1]["type"] == "done"
                assert not any(e["type"] == "error" for e in events)
                msg_id = events[0]["message_id"]
                rows = list(
                    (
                        await s.execute(
                            select(Message)
                            .where(Message.chat_id == cid)
                            .order_by(Message.created_at, Message.id)
                        )
                    )
                    .scalars()
                    .all()
                )
                assert [(m.role, m.content) for m in rows] == [
                    (MessageRole.USER, f"Prompt {idx}"),
                    (MessageRole.ASSISTANT, f"Reply {idx}"),
                ]
                assert rows[1].id == msg_id

        # Part 2: Overlapping send + regenerate on the SAME chat -> only A wins deterministically.
        started = asyncio.Event()
        release = asyncio.Event()

        async def paused_stream(_api_messages: list[dict[str, Any]]):
            started.set()
            await release.wait()
            yield StreamChunk(content="Reply A")
            yield StreamChunk(finish_reason="stop", is_terminal=True)

        with (
            patch.object(Provider, "has_api_key", return_value=True),
            patch("src.chat_message.gateway_factory.ProviderGateway") as mock_gw,
        ):
            mock_client = AsyncMock()
            mock_client.chat_completion_stream = paused_stream
            mock_gw.return_value = mock_client

            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test", timeout=30.0
            ) as client:

                async def run_req(url_path: str, payload: dict[str, Any] | None = None):
                    resp = await client.post(url_path, json=payload)
                    assert resp.status_code == 200
                    return _parse_sse([line async for line in resp.aiter_lines()])

                task_a = asyncio.create_task(
                    run_req(f"/api/chats/{overlap_id}/messages?stream=true", {"content": "A"})
                )
                await started.wait()
                events_b = await run_req(
                    f"/api/chats/{overlap_id}/messages?stream=true", {"content": "B"}
                )
                events_c = await run_req(
                    f"/api/chats/{overlap_id}/messages?stream=true&regenerate=true"
                )
                release.set()
                events_a = await task_a

        assert events_a[-1]["type"] == "done"
        assert events_b[0]["type"] == "error" and events_b[0]["code"] == "generation_in_progress"
        assert events_c[0]["type"] == "error" and events_c[0]["code"] == "generation_in_progress"

        async with async_factory() as s:
            rows = list(
                (
                    await s.execute(
                        select(Message)
                        .where(Message.chat_id == overlap_id)
                        .order_by(Message.created_at, Message.id)
                    )
                )
                .scalars()
                .all()
            )
            assert [(m.role, m.content) for m in rows] == [
                (MessageRole.USER, "A"),
                (MessageRole.ASSISTANT, "Reply A"),
            ]
            assert rows[1].id == events_a[0]["message_id"]
            chat = await s.get(Chat, overlap_id)
            assert chat is not None and chat.preview == "Reply A"
    finally:
        app.dependency_overrides.clear()
        async with async_factory() as s:
            if created_chat_ids:
                await s.execute(delete(Chat).where(Chat.id.in_(created_chat_ids)))
            if char_id:
                await s.execute(delete(Character).where(Character.id == char_id))
            if model_id:
                await s.execute(delete(ModelRoute).where(ModelRoute.model_registry_id == model_id))
                await s.execute(delete(ModelRegistry).where(ModelRegistry.id == model_id))
            if family_id:
                await s.execute(delete(ModelFamily).where(ModelFamily.id == family_id))
            if template_id:
                await s.execute(delete(PromptTemplate).where(PromptTemplate.id == template_id))
            await s.execute(delete(Provider).where(Provider.name.like("BE10-%")))
            await s.commit()
        await async_engine.dispose()
        sync_engine.dispose()
