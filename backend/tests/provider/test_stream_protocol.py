"""Replay raw SSE protocol frames through the real ProviderGateway (BE-03)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from src.chat_message.completion_runner import close_async_iter
from src.chat_message.models import Message, MessageRole
from src.chat_message.repository_async import AsyncMessageRepository
from src.chat_message.service import ChatMessageService
from src.chat_session.models import Chat
from src.chat_session.repository_async import AsyncChatRepository
from src.core.exceptions import ProviderException, ProviderStreamInterruptedError
from src.core.persistence.enums import ProviderType
from src.prompt_template.prompt_builder import PromptBuilder
from src.prompt_template.repository import PromptTemplateRepository
from src.provider.models import Provider
from src.provider.text.gateway import ProviderGateway


class _ByteStream(httpx.AsyncByteStream):
    def __init__(self, frames: list[str]) -> None:
        self._frames = frames
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for frame in self._frames:
            yield frame.encode("utf-8")

    async def aclose(self) -> None:
        self.closed = True


def _make_gateway(
    provider_type: ProviderType, frames: list[str]
) -> tuple[ProviderGateway, _ByteStream, httpx.AsyncClient]:
    provider = MagicMock()
    provider.provider_type = provider_type
    provider.get_base_url.return_value = "https://example.test/v1"
    provider.get_api_key.return_value = "sk-test"
    provider.name = provider_type.value

    family = MagicMock()
    family.parameters = {}
    family.unsupported_parameters = []
    registry = MagicMock()
    registry.parameters = {}
    registry.resolved_capabilities = family

    stream = _ByteStream(frames)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200, headers={"content-type": "text/event-stream"}, stream=stream
        )
    )
    client = httpx.AsyncClient(transport=transport)
    return ProviderGateway(provider, registry, "test-model", client=client), stream, client


@pytest.mark.asyncio
async def test_openai_drains_trailing_usage_and_preserves_finish_reason() -> None:
    frames = [
        'data: {"choices":[{"delta":{"content":"Hello "},"finish_reason":null}]}\n\n',
        'data: {"choices":[{"delta":{"content":"world"},"finish_reason":"length"}]}\n\n',
        'data: {"choices":[],"usage":{"prompt_tokens":40,"completion_tokens":12,"total_tokens":52}}\n\n',
        "data: [DONE]\n\n",
    ]
    gateway, _, client = _make_gateway(ProviderType.OPENAI, frames)
    try:
        chunks = [
            c async for c in gateway.chat_completion_stream([{"role": "user", "content": "hi"}])
        ]
    finally:
        await client.aclose()

    assert "".join(c.content or "" for c in chunks) == "Hello world"
    assert [c.finish_reason for c in chunks if c.finish_reason] == ["length"]
    usages = [c.usage for c in chunks if c.usage]
    assert len(usages) == 1
    assert usages[0].total_tokens == 52
    assert chunks[-1].is_terminal is True
    assert chunks[-1].finish_reason is None


@pytest.mark.asyncio
async def test_anthropic_preserves_stop_reason_through_message_stop() -> None:
    frames = [
        'data: {"type":"message_start","message":{"usage":{"input_tokens":30}}}\n\n',
        'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Cut off"}}\n\n',
        'data: {"type":"message_delta","delta":{"stop_reason":"max_tokens"},"usage":{"output_tokens":9}}\n\n',
        'data: {"type":"message_stop"}\n\n',
    ]
    gateway, _, client = _make_gateway(ProviderType.ANTHROPIC, frames)
    try:
        chunks = [
            c async for c in gateway.chat_completion_stream([{"role": "user", "content": "hi"}])
        ]
    finally:
        await client.aclose()

    assert [c.finish_reason for c in chunks if c.finish_reason] == ["length"]
    assert any(c.usage and c.usage.input_tokens == 30 for c in chunks)
    assert any(c.usage and c.usage.output_tokens == 9 for c in chunks)
    assert chunks[-1].is_terminal is True


@pytest.mark.asyncio
async def test_gemini_single_frame_terminal_and_block_reason() -> None:
    frames = [
        'data: {"candidates":[{"content":{"parts":[{"text":"Done"}]},"finishReason":"STOP"}],"usageMetadata":{"promptTokenCount":10,"candidatesTokenCount":4,"totalTokenCount":14}}\n\n',
    ]
    gateway, _, client = _make_gateway(ProviderType.GOOGLE, frames)
    try:
        chunks = [
            c async for c in gateway.chat_completion_stream([{"role": "user", "content": "hi"}])
        ]
    finally:
        await client.aclose()

    assert len(chunks) == 1
    assert chunks[0].content == "Done"
    assert chunks[0].finish_reason == "stop"
    assert chunks[0].is_terminal is True
    assert chunks[0].usage is not None and chunks[0].usage.total_tokens == 14

    block_frames = ['data: {"candidates":[],"promptFeedback":{"blockReason":"SAFETY"}}\n\n']
    gateway2, _, client2 = _make_gateway(ProviderType.GOOGLE, block_frames)
    try:
        block_chunks = [
            c async for c in gateway2.chat_completion_stream([{"role": "user", "content": "hi"}])
        ]
    finally:
        await client2.aclose()

    assert len(block_chunks) == 1
    assert block_chunks[0].finish_reason == "content_filter"
    assert block_chunks[0].is_terminal is True


@pytest.mark.asyncio
async def test_premature_eof_malformed_and_error_frames_and_cancellation() -> None:
    # Premature EOF without [DONE]
    gw_eof, _, c_eof = _make_gateway(
        ProviderType.OPENAI,
        ['data: {"choices":[{"delta":{"content":"partial"},"finish_reason":null}]}\n\n'],
    )
    try:
        with pytest.raises(ProviderStreamInterruptedError):
            _ = [
                c async for c in gw_eof.chat_completion_stream([{"role": "user", "content": "hi"}])
            ]
    finally:
        await c_eof.aclose()

    # Malformed JSON frame
    gw_bad, _, c_bad = _make_gateway(ProviderType.OPENAI, ["data: {not-json\n\n"])
    try:
        with pytest.raises(ProviderStreamInterruptedError):
            _ = [
                c async for c in gw_bad.chat_completion_stream([{"role": "user", "content": "hi"}])
            ]
    finally:
        await c_bad.aclose()

    # In-stream error frame
    gw_err, _, c_err = _make_gateway(
        ProviderType.OPENAI, ['data: {"error":{"message":"overloaded"}}\n\n']
    )
    try:
        with pytest.raises(ProviderException, match="overloaded"):
            _ = [
                c async for c in gw_err.chat_completion_stream([{"role": "user", "content": "hi"}])
            ]
    finally:
        await c_err.aclose()

    # Early close / client cancellation closes upstream byte stream
    gw_cancel, stream, c_cancel = _make_gateway(
        ProviderType.OPENAI,
        [
            'data: {"choices":[{"delta":{"content":"one"},"finish_reason":null}]}\n\n',
            'data: {"choices":[{"delta":{"content":"two"},"finish_reason":null}]}\n\n',
            "data: [DONE]\n\n",
        ],
    )
    try:
        it = gw_cancel.chat_completion_stream([{"role": "user", "content": "hi"}])
        first = await anext(it)
        assert first.content == "one"
        await close_async_iter(it)
        assert stream.closed is True
    finally:
        await c_cancel.aclose()


@pytest.mark.asyncio
async def test_service_sse_replay_persists_usage_and_rejects_premature_eof(
    async_db_session: AsyncSession,
    db: Session,
    async_sample_character: Any,
    async_sample_model: Any,
) -> None:
    chat = Chat(character_id=async_sample_character.id, model_id=async_sample_model.id)
    async_db_session.add(chat)
    await async_db_session.commit()
    service = ChatMessageService(
        AsyncMessageRepository(async_db_session),
        AsyncChatRepository(async_db_session),
        PromptBuilder(PromptTemplateRepository(db)),
    )

    good_frames = [
        'data: {"choices":[{"delta":{"content":"Hi there"},"finish_reason":"length"}]}\n\n',
        'data: {"choices":[],"usage":{"prompt_tokens":15,"completion_tokens":5,"total_tokens":20}}\n\n',
        "data: [DONE]\n\n",
    ]
    gw_good, _, c_good = _make_gateway(ProviderType.OPENAI, good_frames)
    try:
        with (
            patch.object(Provider, "has_api_key", return_value=True),
            patch("src.chat_message.gateway_factory.ProviderGateway", return_value=gw_good),
            patch("src.chat_message.llm_audit.audit_logger") as mock_audit,
        ):
            mock_audit.log_llm_call = AsyncMock()
            events = [e async for e in service.send_message_stream(chat.id, "Hello")]
    finally:
        await c_good.aclose()

    assert events[-1].type == "done"
    assert events[-1].finish_reason == "length"
    usage_events = [e for e in events if e.type == "usage"]
    assert len(usage_events) == 1 and usage_events[0].total_tokens == 20
    audit_kwargs = mock_audit.log_llm_call.call_args.kwargs
    assert audit_kwargs["total_tokens"] == 20
    assert audit_kwargs["response_payload"]["finish_reason"] == "length"

    # Premature EOF emits interrupted error, audits interrupted, and persists no assistant reply.
    eof_frames = ['data: {"choices":[{"delta":{"content":"half"},"finish_reason":null}]}\n\n']
    gw_eof, _, c_eof = _make_gateway(ProviderType.OPENAI, eof_frames)
    try:
        with (
            patch.object(Provider, "has_api_key", return_value=True),
            patch("src.chat_message.gateway_factory.ProviderGateway", return_value=gw_eof),
            patch("src.chat_message.llm_audit.audit_logger") as mock_audit,
        ):
            mock_audit.log_llm_call = AsyncMock()
            eof_events = [e async for e in service.send_message_stream(chat.id, "Cut short")]
    finally:
        await c_eof.aclose()

    assert eof_events[-1].type == "error"
    assert eof_events[-1].code == "interrupted"
    assert mock_audit.log_llm_call.call_args.kwargs["status"] == "interrupted"

    rows = list(
        (
            await async_db_session.execute(
                select(Message).where(Message.chat_id == chat.id).order_by(Message.created_at)
            )
        )
        .scalars()
        .all()
    )
    assert [(m.role, m.content) for m in rows] == [
        (MessageRole.USER, "Hello"),
        (MessageRole.ASSISTANT, "Hi there"),
        (MessageRole.USER, "Cut short"),
    ]
