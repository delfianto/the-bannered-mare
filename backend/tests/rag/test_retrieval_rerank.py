"""Tests for RetrievalService's rerank, CAS publish, and revision/config semantics."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from src.rag.indexing import active_embedding_config
from src.rag.retrieval_service import RetrievalService, _content_hash
from src.rag.schemas import RetrievedChunk

_INT64_MAX = 2**63 - 1


def test_content_hash_fits_signed_bigint():
    for i in range(500):
        assert 0 <= _content_hash(f"sample entry {i}") <= _INT64_MAX


def _chunk(content: str, score: float = 0.5) -> RetrievedChunk:
    return RetrievedChunk(
        content=content,
        source_type="data_bank",
        source_id="src",
        score=score,
        chunk_index=0,
    )


def _service(rerank: object) -> RetrievalService:
    return RetrievalService(
        embedding_service=MagicMock(),
        embedding_repo=MagicMock(),
        data_bank_repo=MagicMock(),
        rerank_service=rerank,  # type: ignore[arg-type]
    )


def _mock_source(*, revision: int = 1):
    source = MagicMock()
    source.content_revision = revision
    source.embedding_status = "pending"
    source.embedding_error = None
    source.embedding_config_key = None
    return source


@pytest.mark.asyncio
async def test_rerank_reorders_drops_below_threshold_and_stamps_score():
    rerank = AsyncMock()
    rerank.rerank.return_value = [(1, 0.91), (0, 0.12)]
    service = _service(rerank)
    chunks = [_chunk("A", score=0.5), _chunk("B", score=0.5)]

    out = await service._rerank("q", chunks, top_n=5, score_threshold=0.3)

    assert [c.content for c in out] == ["B"]
    assert out[0].score == pytest.approx(0.91)


@pytest.mark.asyncio
async def test_rerank_fails_open_to_vector_order():
    rerank = AsyncMock()
    rerank.rerank.side_effect = RuntimeError("reranker down")
    service = _service(rerank)
    chunks = [_chunk("A"), _chunk("B")]

    out = await service._rerank("q", chunks, top_n=5, score_threshold=0.3)

    assert out == chunks


@pytest.mark.asyncio
async def test_vectorize_message_stamps_revision_config_and_status():
    cfg_key, model_name, dims = active_embedding_config()
    source = _mock_source(revision=3)
    embedding_repo = MagicMock()
    embedding_repo.lock_message_source = AsyncMock(return_value=source)
    embedding_repo.delete_by_source = AsyncMock()
    embedding_repo.create = AsyncMock()
    embedding_repo.db = AsyncMock()
    embedding_service = MagicMock()
    embedding_service.embed_documents = AsyncMock(return_value=[[0.1] * dims])

    service = RetrievalService(
        embedding_service=embedding_service,
        embedding_repo=embedding_repo,
        data_bank_repo=MagicMock(),
    )

    published = await service.vectorize_message(
        message_id="m1",
        chat_id="cA",
        content="hello",
        model_name=model_name,
        dimensions=dims,
        source_revision=3,
        config_key=cfg_key,
    )

    assert published is True
    embedding_repo.delete_by_source.assert_awaited_once_with("message", "m1")
    stored = embedding_repo.create.await_args.args[0]
    assert stored.source_type == "message"
    assert stored.source_id == "m1"
    assert stored.chat_id == "cA"
    assert stored.source_revision == 3
    assert stored.embedding_config_key == cfg_key
    assert source.embedding_status == "indexed"
    assert source.embedding_error is None
    assert source.embedding_config_key == cfg_key


@pytest.mark.asyncio
async def test_vectorize_message_discards_stale_revision_and_keeps_index_on_error():
    cfg_key, model_name, dims = active_embedding_config()
    source = _mock_source(revision=2)
    embedding_repo = MagicMock()
    embedding_repo.lock_message_source = AsyncMock(return_value=source)
    embedding_repo.delete_by_source = AsyncMock()
    embedding_repo.create = AsyncMock()
    embedding_repo.db = AsyncMock()
    embedding_service = MagicMock()
    embedding_service.embed_documents = AsyncMock(return_value=[[0.1] * dims])

    service = RetrievalService(
        embedding_service=embedding_service,
        embedding_repo=embedding_repo,
        data_bank_repo=MagicMock(),
    )

    # Stale job (revision 1) arrives after source moved to revision 2 -> discarded.
    published = await service.vectorize_message(
        message_id="m1",
        chat_id="cA",
        content="stale",
        model_name=model_name,
        dimensions=dims,
        source_revision=1,
        config_key=cfg_key,
    )
    assert published is False
    embedding_repo.delete_by_source.assert_not_awaited()
    embedding_repo.create.assert_not_awaited()

    # Provider failure on current revision marks source failed without deleting prior rows.
    embedding_service.embed_documents = AsyncMock(side_effect=RuntimeError("embed down"))
    with pytest.raises(RuntimeError, match="embed down"):
        await service.vectorize_message(
            message_id="m1",
            chat_id="cA",
            content="current",
            model_name=model_name,
            dimensions=dims,
            source_revision=2,
            config_key=cfg_key,
        )
    assert source.embedding_status == "failed"
    assert "embed down" in (source.embedding_error or "")
    embedding_repo.delete_by_source.assert_not_awaited()


@pytest.mark.asyncio
async def test_vectorize_data_bank_entry_stamps_owning_entry_fk_and_revision():
    cfg_key, model_name, dims = active_embedding_config()
    source = _mock_source(revision=2)
    embedding_repo = MagicMock()
    embedding_repo.lock_data_bank_source = AsyncMock(return_value=source)
    embedding_repo.delete_by_source = AsyncMock()
    embedding_repo.create = AsyncMock()
    embedding_repo.db = AsyncMock()
    embedding_service = MagicMock()
    embedding_service.embed_documents = AsyncMock(return_value=[[0.1] * dims])

    service = RetrievalService(
        embedding_service=embedding_service,
        embedding_repo=embedding_repo,
        data_bank_repo=MagicMock(),
    )

    published = await service.vectorize_data_bank_entry(
        entry_id="e1",
        content="some knowledge",
        model_name=model_name,
        dimensions=dims,
        source_revision=2,
        config_key=cfg_key,
    )

    assert published is True
    stored = embedding_repo.create.await_args.args[0]
    assert stored.source_type == "data_bank"
    assert stored.source_id == "e1"
    assert stored.data_bank_entry_id == "e1"
    assert stored.source_revision == 2
    assert stored.embedding_config_key == cfg_key
    assert source.embedding_status == "indexed"


@pytest.mark.asyncio
async def test_retrieve_scopes_messages_by_chat_and_config_key():
    cfg_key, model_name, dims = active_embedding_config()
    embedding_service = MagicMock()
    embedding_service.embed_query = AsyncMock(return_value=[0.1] * dims)
    embedding_repo = MagicMock()
    embedding_repo.search_similar = AsyncMock(return_value=[])
    data_bank_repo = MagicMock()
    entry = MagicMock()
    entry.id = "db1"
    data_bank_repo.find_by_scope.return_value = [entry]

    service = RetrievalService(
        embedding_service=embedding_service,
        embedding_repo=embedding_repo,
        data_bank_repo=data_bank_repo,
    )

    await service.retrieve(chat_id="cA", query_text="q", character_id=None)

    kwargs = embedding_repo.search_similar.await_args.kwargs
    assert kwargs["chat_id"] == "cA"
    assert "db1" in kwargs["data_bank_ids"]
    assert kwargs["config_key"] == cfg_key
    assert kwargs["model_name"] == model_name
    assert kwargs["dimensions"] == dims
