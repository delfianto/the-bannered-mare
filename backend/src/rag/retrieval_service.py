"""Async retrieval service orchestrating the full RAG pipeline."""

import hashlib

from anyio import to_thread

from src.core.config import settings
from src.core.logging.logger_config import get_logger
from src.core.persistence import AsyncUnitOfWork, gen_id
from src.rag.chunker import chunk_text
from src.rag.embedding_service import EmbeddingService
from src.rag.indexing import active_embedding_config, embedding_config_key
from src.rag.models import DataBankEntry, Embedding
from src.rag.repository import DataBankRepository
from src.rag.repository_async import AsyncEmbeddingRepository
from src.rag.rerank_service import RerankService
from src.rag.schemas import RetrievedChunk

logger = get_logger(__name__)


def _content_hash(text: str) -> int:
    """Deterministic 63-bit hash for dedup.

    Masked to 63 bits so it always fits the signed BIGINT content_hash column:
    the top 16 hex digits of SHA-256 span the full *unsigned* 64-bit range and
    overflow Postgres int8 (asyncpg raises DataError) for ~half of all inputs,
    which silently dropped those chunks from the index.
    """
    return int(hashlib.sha256(text.encode()).hexdigest()[:16], 16) & 0x7FFFFFFFFFFFFFFF


class RetrievalService:
    """Orchestrates embedding, storage, and semantic search."""

    def __init__(
        self,
        embedding_service: EmbeddingService,
        embedding_repo: AsyncEmbeddingRepository,
        data_bank_repo: DataBankRepository,
        rerank_service: RerankService | None = None,
        uow: AsyncUnitOfWork | None = None,
        *,
        release_read_transactions: bool = False,
    ):
        self.embedding_service = embedding_service
        self.embedding_repo = embedding_repo
        self.data_bank_repo = data_bank_repo
        self.rerank_service = rerank_service
        # Owns the embedding-write transaction boundary; wraps the async session the
        # embedding repo uses. Fallback keeps direct construction (tests) valid.
        self.uow = uow or AsyncUnitOfWork(embedding_repo.db)
        # True in production DI so read transactions close before embedding/reranking.
        self._release_read_transactions = release_read_transactions

    def _gather_scoped_entry_ids(self, chat_id: str, character_id: str | None) -> list[str]:
        """Collect data-bank entry IDs visible to this chat across global/character/chat scopes."""
        scopes = ["global"]
        if character_id:
            scopes.append("character")
        scopes.append("chat")

        gathered: list[DataBankEntry] = []
        try:
            for scope in scopes:
                if scope == "character" and character_id:
                    gathered.extend(
                        self.data_bank_repo.find_by_scope(scope, character_id=character_id)
                    )
                elif scope == "chat":
                    gathered.extend(self.data_bank_repo.find_by_scope(scope, chat_id=chat_id))
                else:
                    gathered.extend(self.data_bank_repo.find_by_scope(scope))
            return [e.id for e in gathered]
        finally:
            if self._release_read_transactions and self.data_bank_repo.db.in_transaction():
                self.data_bank_repo.db.rollback()

    def _search_params(self, max_results: int, threshold: float) -> tuple[int, float]:
        """Widen the vector search when a cross-encoder reranker will filter candidates."""
        if self.rerank_service is not None:
            return max(max_results, self.rerank_service.settings.candidates), 0.0
        return max_results, threshold

    async def _search_chunks(
        self,
        query_vec: list[float],
        chat_id: str,
        data_bank_ids: list[str],
        limit: int,
        threshold: float,
    ) -> list[RetrievedChunk]:
        """Query similar vectors and close the read transaction before external calls."""
        default_key, default_model, default_dims = active_embedding_config()
        try:
            rows = await self.embedding_repo.search_similar(
                query_embedding=query_vec,
                chat_id=chat_id,
                data_bank_ids=data_bank_ids,
                limit=limit,
                threshold=threshold,
                epsilon=settings.rag.vchordrq_epsilon,
                max_scan_tuples=settings.rag.vchordrq_max_scan_tuples,
                model_name=default_model,
                dimensions=default_dims,
                config_key=default_key,
            )
            return [
                RetrievedChunk(
                    content=row["content"],
                    source_type=row["source_type"],
                    source_id=row["source_id"],
                    score=row["score"],
                    chunk_index=row["chunk_index"],
                )
                for row in rows
            ]
        finally:
            if self._release_read_transactions and self.embedding_repo.db.in_transaction():
                await self.embedding_repo.db.rollback()

    async def retrieve(
        self,
        chat_id: str,
        query_text: str,
        character_id: str | None = None,
        max_results: int = 5,
        threshold: float = 0.3,
    ) -> list[RetrievedChunk]:
        """Embed query, search vectors, return top-K results."""
        query_vec = await self.embedding_service.embed_query(query_text)
        # find_by_scope is a synchronous (psycopg2) query run once per scope;
        # gather them in one worker thread so the loop isn't blocked on each.
        data_bank_ids = await to_thread.run_sync(
            self._gather_scoped_entry_ids, chat_id, character_id
        )
        search_limit, search_threshold = self._search_params(max_results, threshold)
        chunks = await self._search_chunks(
            query_vec, chat_id, data_bank_ids, search_limit, search_threshold
        )

        rerank_service = self.rerank_service
        if rerank_service is not None and chunks:
            chunks = await self._rerank(
                query_text, chunks, max_results, rerank_service.settings.score_threshold
            )

        return chunks[:max_results]

    async def _rerank(
        self,
        query_text: str,
        chunks: list[RetrievedChunk],
        top_n: int,
        score_threshold: float,
    ) -> list[RetrievedChunk]:
        """Reorder candidates with the cross-encoder, dropping those below threshold.

        Reranking is a quality boost, not a correctness requirement, so a down or
        slow reranker must never break retrieval — fall back to the vector ranking.
        Surviving chunks carry the reranker score so callers see the new basis for
        the order.
        """
        if self.rerank_service is None:
            return chunks
        try:
            ranked = await self.rerank_service.rerank(
                query_text, [c.content for c in chunks], top_n=top_n
            )
        except Exception:
            logger.warning("rerank_failed", exc_info=True)
            return chunks
        return [
            chunks[i].model_copy(update={"score": score})
            for i, score in ranked
            if score >= score_threshold
        ]

    def _resolve_target_config(
        self, model_name: str, dimensions: int, config_key: str | None
    ) -> str:
        if config_key is not None:
            return config_key
        return embedding_config_key(settings.rag.embedding.provider, model_name, dimensions)

    async def _record_message_failure(
        self, message_id: str, target_revision: int | None, error: Exception
    ) -> None:
        source = await self.embedding_repo.lock_message_source(message_id)
        if source is not None and (
            target_revision is None or source.content_revision == target_revision
        ):
            source.embedding_status = "failed"
            source.embedding_error = str(error)[:500]
            await self.uow.commit()
        else:
            await self.uow.rollback()

    async def _record_data_bank_failure(
        self, entry_id: str, target_revision: int | None, error: Exception
    ) -> None:
        source = await self.embedding_repo.lock_data_bank_source(entry_id)
        if source is not None and (
            target_revision is None or source.content_revision == target_revision
        ):
            source.embedding_status = "failed"
            source.embedding_error = str(error)[:500]
            await self.uow.commit()
        else:
            await self.uow.rollback()

    async def vectorize_message(
        self,
        message_id: str,
        chat_id: str,
        content: str,
        model_name: str,
        dimensions: int,
        *,
        source_revision: int | None = None,
        config_key: str | None = None,
    ) -> bool:
        """Compute message vector outside the DB write txn and publish via CAS.

        Returns ``True`` when this revision was published, or ``False`` when a
        newer revision or changed embedding config superseded it before commit.
        """
        target_key = self._resolve_target_config(model_name, dimensions, config_key)
        # Compute outside any write lock or transaction so slow embeddings never
        # hold row locks or delete the prior index on failure.
        try:
            embeddings = await self.embedding_service.embed_documents([content])
        except Exception as exc:
            await self._record_message_failure(message_id, source_revision, exc)
            raise

        source = await self.embedding_repo.lock_message_source(message_id)
        if source is None:
            await self.uow.rollback()
            return False

        expected_revision = source.content_revision if source_revision is None else source_revision
        active_key, _, _ = active_embedding_config()
        if source.content_revision != expected_revision or (
            config_key is not None and active_key != target_key
        ):
            await self.uow.rollback()
            return False

        await self.embedding_repo.delete_by_source("message", message_id)
        entity = Embedding(
            id=gen_id(),
            source_type="message",
            source_id=message_id,
            chat_id=chat_id,
            content_hash=_content_hash(content),
            content=content,
            chunk_index=0,
            model_name=model_name,
            dimensions=dimensions,
            source_revision=expected_revision,
            embedding_config_key=target_key,
            embedding=embeddings[0],
        )
        await self.embedding_repo.create(entity)
        source.embedding_status = "indexed"
        source.embedding_error = None
        source.embedding_config_key = target_key
        await self.uow.commit()
        return True

    async def vectorize_data_bank_entry(
        self,
        entry_id: str,
        content: str,
        model_name: str,
        dimensions: int,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        *,
        source_revision: int | None = None,
        config_key: str | None = None,
    ) -> bool:
        """Chunk and embed outside the write transaction, then publish via CAS."""
        target_key = self._resolve_target_config(model_name, dimensions, config_key)
        chunks = chunk_text(content, max_size=chunk_size, overlap=chunk_overlap)
        embeddings: list[list[float]] = []
        if chunks:
            try:
                embeddings = await self.embedding_service.embed_documents(chunks)
            except Exception as exc:
                await self._record_data_bank_failure(entry_id, source_revision, exc)
                raise

        source = await self.embedding_repo.lock_data_bank_source(entry_id)
        if source is None:
            await self.uow.rollback()
            return False

        expected_revision = source.content_revision if source_revision is None else source_revision
        active_key, _, _ = active_embedding_config()
        if source.content_revision != expected_revision or (
            config_key is not None and active_key != target_key
        ):
            await self.uow.rollback()
            return False

        await self.embedding_repo.delete_by_source("data_bank", entry_id)
        for idx, (chunk, vec) in enumerate(zip(chunks, embeddings, strict=True)):
            entity = Embedding(
                id=gen_id(),
                source_type="data_bank",
                source_id=entry_id,
                data_bank_entry_id=entry_id,
                content_hash=_content_hash(chunk),
                content=chunk,
                chunk_index=idx,
                model_name=model_name,
                dimensions=dimensions,
                source_revision=expected_revision,
                embedding_config_key=target_key,
                embedding=vec,
            )
            await self.embedding_repo.create(entity)

        source.embedding_status = "indexed"
        source.embedding_error = None
        source.embedding_config_key = target_key
        await self.uow.commit()
        return True

    async def reindex_pending_and_stale(self, *, limit_per_type: int = 200) -> dict[str, int]:
        """Retry pending/failed rows and rebuild rows from older embedding configs."""
        config_key, model_name, dimensions = active_embedding_config()
        messages = await self.embedding_repo.list_messages_needing_index(
            config_key, limit=limit_per_type
        )
        entries = await self.embedding_repo.list_data_bank_needing_index(
            config_key, limit=limit_per_type
        )
        # Snapshot scalar fields before releasing the read transaction so later
        # iterations never touch expired ORM attributes.
        message_items = [(m.id, m.chat_id, m.content, m.content_revision) for m in messages]
        entry_items = [(e.id, e.content, e.content_revision) for e in entries]
        await self.uow.release_read()

        counts = {"messages_indexed": 0, "data_bank_indexed": 0, "skipped_stale": 0, "failed": 0}
        for msg_id, chat_id, content, content_revision in message_items:
            try:
                published = await self.vectorize_message(
                    message_id=msg_id,
                    chat_id=chat_id,
                    content=content,
                    model_name=model_name,
                    dimensions=dimensions,
                    source_revision=content_revision,
                    config_key=config_key,
                )
                if published:
                    counts["messages_indexed"] += 1
                else:
                    counts["skipped_stale"] += 1
            except Exception:
                logger.warning("message_reindex_failed", message_id=msg_id, exc_info=True)
                counts["failed"] += 1

        for entry_id, content, content_revision in entry_items:
            try:
                published = await self.vectorize_data_bank_entry(
                    entry_id=entry_id,
                    content=content,
                    model_name=model_name,
                    dimensions=dimensions,
                    chunk_size=settings.rag.chunk_size,
                    chunk_overlap=settings.rag.chunk_overlap,
                    source_revision=content_revision,
                    config_key=config_key,
                )
                if published:
                    counts["data_bank_indexed"] += 1
                else:
                    counts["skipped_stale"] += 1
            except Exception:
                logger.warning("data_bank_reindex_failed", entry_id=entry_id, exc_info=True)
                counts["failed"] += 1

        return counts

    def with_async_session(self, session: object) -> RetrievalService:
        """Return a sibling RetrievalService bound to a fresh background AsyncSession."""
        from sqlalchemy.ext.asyncio import AsyncSession

        assert isinstance(session, AsyncSession)
        return RetrievalService(
            embedding_service=self.embedding_service,
            embedding_repo=AsyncEmbeddingRepository(session),
            data_bank_repo=self.data_bank_repo,
            rerank_service=self.rerank_service,
            release_read_transactions=self._release_read_transactions,
        )

    async def remove_embeddings(self, source_type: str, source_id: str) -> None:
        """Delete all stored embeddings for a source (e.g. a removed data-bank entry)."""
        await self.embedding_repo.delete_by_source(source_type, source_id)
        await self.uow.commit()
