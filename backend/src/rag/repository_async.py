"""Async data access layer for Embedding entities (vector queries)"""

from sqlalchemy import and_, delete, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging.logger_config import get_logger
from src.core.persistence import AsyncBaseRepository
from src.core.persistence.models import DataBankEntry, Message
from src.rag.indexing import active_embedding_config
from src.rag.models import Embedding

logger = get_logger(__name__)


class AsyncEmbeddingRepository(AsyncBaseRepository[Embedding]):
    """Async repository for Embedding data access with vector search"""

    def __init__(self, db: AsyncSession):
        super().__init__(db, Embedding)

    async def _apply_vchordrq_tuning(
        self,
        epsilon: float | None,
        max_scan_tuples: int | None,
        prefilter: bool | None = None,
    ) -> None:
        """Apply VectorChord vchordrq search GUCs for this transaction, best-effort.

        Each `SET LOCAL` runs inside its own savepoint so that a missing GUC (e.g.
        an older VectorChord, or SQLite in tests where this path is never hit on
        real PG) can never abort the surrounding retrieval transaction — it is
        skipped and the index falls back to its defaults. Values are typed
        (float/int/bool) at the call site, so string interpolation here is safe.
        """
        tunables: tuple[tuple[str, str | float | int | None], ...] = (
            ("vchordrq.epsilon", epsilon),
            ("vchordrq.max_scan_tuples", max_scan_tuples),
            (
                "vchordrq.prefilter",
                None if prefilter is None else ("on" if prefilter else "off"),
            ),
        )
        for name, value in tunables:
            if value is None:
                continue
            try:
                async with self.db.begin_nested():
                    await self.db.execute(text(f"SET LOCAL {name} = {value}"))
            except Exception:
                logger.debug("vchordrq_tuning_skipped", guc=name, exc_info=True)

    async def exists_by_hash(
        self, content_hash: int, source_type: str, chat_id: str | None = None
    ) -> bool:
        """Check if an embedding with this hash + source type already exists.

        ``chat_id`` scopes the dedup to a single chat — required for message
        embeddings, since identical content in two chats must be stored (and
        retrievable) separately now that retrieval is chat-scoped.
        """
        stmt = select(Embedding.id).where(
            Embedding.content_hash == content_hash,
            Embedding.source_type == source_type,
        )
        if chat_id is not None:
            stmt = stmt.where(Embedding.chat_id == chat_id)
        result = await self.db.execute(stmt)
        return result.first() is not None

    async def delete_by_source(self, source_type: str, source_id: str) -> None:
        """Delete all embeddings for a given source."""
        stmt = delete(Embedding).where(
            Embedding.source_type == source_type,
            Embedding.source_id == source_id,
        )
        await self.db.execute(stmt)
        await self.db.flush()

    async def lock_message_source(self, message_id: str) -> Message | None:
        """Lock a message row on PostgreSQL for compare-and-swap embedding publication."""
        stmt = (
            select(Message)
            .where(Message.id == message_id)
            .execution_options(populate_existing=True)
        )
        if self.db.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def lock_data_bank_source(self, entry_id: str) -> DataBankEntry | None:
        """Lock a data-bank entry row on PostgreSQL for compare-and-swap publication."""
        stmt = (
            select(DataBankEntry)
            .where(DataBankEntry.id == entry_id)
            .execution_options(populate_existing=True)
        )
        if self.db.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def list_messages_needing_index(
        self, config_key: str, *, limit: int = 200
    ) -> list[Message]:
        """Messages that are pending, failed, or indexed under a different embedding config."""
        stmt = (
            select(Message)
            .where(
                or_(
                    Message.embedding_status.in_(("pending", "failed")),
                    Message.embedding_config_key.is_(None),
                    Message.embedding_config_key != config_key,
                )
            )
            .order_by(Message.created_at.asc())
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def list_data_bank_needing_index(
        self, config_key: str, *, limit: int = 200
    ) -> list[DataBankEntry]:
        """Data-bank entries that are pending, failed, or indexed under a different config."""
        stmt = (
            select(DataBankEntry)
            .where(
                or_(
                    DataBankEntry.embedding_status.in_(("pending", "failed")),
                    DataBankEntry.embedding_config_key.is_(None),
                    DataBankEntry.embedding_config_key != config_key,
                )
            )
            .order_by(DataBankEntry.created_at.asc())
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def list_scoped_data_bank_ids(
        self, chat_id: str, character_id: str | None = None
    ) -> list[str]:
        """Return data-bank entry IDs visible to ``chat_id`` in a single async query."""
        clauses = [
            DataBankEntry.scope == "global",
            and_(DataBankEntry.scope == "chat", DataBankEntry.chat_id == chat_id),
        ]
        if character_id:
            clauses.append(
                and_(
                    DataBankEntry.scope == "character",
                    DataBankEntry.character_id == character_id,
                )
            )
        stmt = select(DataBankEntry.id).where(or_(*clauses))
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def search_similar(
        self,
        query_embedding: list[float],
        chat_id: str,
        data_bank_ids: list[str],
        limit: int,
        threshold: float,
        epsilon: float | None = None,
        max_scan_tuples: int | None = None,
        prefilter: bool | None = None,
        *,
        model_name: str | None = None,
        dimensions: int | None = None,
        config_key: str | None = None,
    ) -> list[dict]:
        """Semantic similarity search over current-revision, config-compatible vectors only."""
        await self._apply_vchordrq_tuning(epsilon, max_scan_tuples, prefilter)

        default_key, default_model, default_dims = active_embedding_config()
        resolved_key = default_key if config_key is None else config_key
        resolved_model = default_model if model_name is None else model_name
        resolved_dims = default_dims if dimensions is None else dimensions

        query_vec_str = "[" + ",".join(str(v) for v in query_embedding) + "]"

        stmt = text("""
            SELECT e.id, e.content, e.source_type, e.source_id, e.chunk_index,
                   1 - (e.embedding <=> :query_vec) AS score
            FROM embeddings e
            LEFT JOIN messages m
              ON e.source_type = 'message' AND m.id = e.source_id
            LEFT JOIN data_bank_entries d
              ON e.source_type = 'data_bank' AND d.id = e.source_id
            WHERE (
                (
                    e.source_type = 'message'
                    AND e.chat_id = :chat_id
                    AND m.id IS NOT NULL
                    AND e.source_revision = m.content_revision
                )
                OR (
                    e.source_type = 'data_bank'
                    AND e.source_id = ANY(:data_bank_ids)
                    AND d.id IS NOT NULL
                    AND e.source_revision = d.content_revision
                )
            )
            AND e.embedding_config_key = :config_key
            AND e.model_name = :model_name
            AND e.dimensions = :dimensions
            AND 1 - (e.embedding <=> :query_vec) >= :threshold
            ORDER BY e.embedding <=> :query_vec
            LIMIT :limit
        """)

        result = await self.db.execute(
            stmt,
            {
                "query_vec": query_vec_str,
                "chat_id": chat_id,
                "data_bank_ids": data_bank_ids,
                "config_key": resolved_key,
                "model_name": resolved_model,
                "dimensions": resolved_dims,
                "threshold": threshold,
                "limit": limit,
            },
        )
        rows = result.mappings().all()
        return [dict(row) for row in rows]
