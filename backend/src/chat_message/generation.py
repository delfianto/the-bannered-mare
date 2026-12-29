"""Generation claim coordination and snapshot-based transaction phases.

Splits chat generation into three short, explicit phases so no database
transaction stays open while waiting on an external LLM or embedding service:
1. Claim + read snapshot (short transaction, immediately committed).
2. Prompt assembly + provider call (zero open DB transactions).
3. Finalize reply against the claim + expected transcript revision (fresh short
   transaction; rejects stale or expired generations with a retryable conflict).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import anyio
from anyio import to_thread
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.chat_message import gateway_factory
from src.chat_message.alternatives import AlternativesService
from src.chat_message.models import ChatGenerationClaim, Message, MessageRole
from src.chat_message.repository_async import (
    AsyncGenerationClaimRepository,
    AsyncMessageRepository,
)
from src.chat_message.snapshot import (
    ChatSnapshot,
    MessageSnapshot,
    PromptTemplateSnapshot,
    snapshot_chat,
    snapshot_messages,
    snapshot_template,
)
from src.chat_session.models import Chat
from src.chat_session.repository_async import AsyncChatRepository
from src.core.config import settings
from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.core.persistence import AsyncUnitOfWork, gen_id
from src.core.tokenization import Tokenizer, get_tokenizer, narrative_digest
from src.prompt_template.prompt_builder import PromptBuilder


def _as_utc(value: datetime) -> datetime:
    """Normalize SQLite naive datetimes and Postgres aware datetimes to UTC."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _claim_conflict_error() -> ConflictError:
    return ConflictError(
        "A response is already being generated for this chat. "
        "Wait for it to finish or cancel it before starting another turn.",
        detail={"code": "generation_in_progress"},
    )


def _resolve_regenerate_target(
    messages: list[Message], last_message: Message
) -> tuple[str | None, list[Message], str, str]:
    """Determine target/prompt/source/message IDs for assistant regen vs user retry."""
    if last_message.role == MessageRole.ASSISTANT:
        prompt_entities = [m for m in messages if m.id != last_message.id]
        preceding_user = next(
            (m for m in reversed(prompt_entities) if m.role == MessageRole.USER),
            None,
        )
        source_message_id = preceding_user.id if preceding_user else last_message.id
        return last_message.id, prompt_entities, source_message_id, last_message.id

    # Dangling user turn recovery (e.g. previous attempt failed or was empty).
    return None, messages, last_message.id, gen_id()


def _stale_conflict_error(message: str) -> ConflictError:
    return ConflictError(message, detail={"code": "stale_generation"})


@dataclass(frozen=True, slots=True)
class GenerationPlan:
    """Detached lease and input snapshot produced by Phase 1."""

    claim_id: str
    chat_id: str
    source_message_id: str
    target_message_id: str | None
    expected_revision: int
    message_id: str
    chat: ChatSnapshot
    prompt_messages: list[MessageSnapshot]
    tokenizer: Tokenizer
    user_message_snapshot: MessageSnapshot | None = None


class GenerationCoordinator:
    """Owns claim acquisition, snapshot creation, finalization, and cleanup."""

    def __init__(
        self,
        message_repo: AsyncMessageRepository,
        chat_repo: AsyncChatRepository,
        claim_repo: AsyncGenerationClaimRepository,
        prompt_builder: PromptBuilder,
        alternatives: AlternativesService,
        uow: AsyncUnitOfWork,
        async_session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self.message_repo = message_repo
        self.chat_repo = chat_repo
        self.claim_repo = claim_repo
        self.prompt_builder = prompt_builder
        self.alternatives = alternatives
        self.uow = uow
        self._session_factory = async_session_factory

    def _build_session_factory(self) -> async_sessionmaker[AsyncSession] | None:
        if self._session_factory is not None:
            return self._session_factory
        bind = self.claim_repo.db.get_bind()
        if isinstance(bind, AsyncEngine):
            return async_sessionmaker(bind=bind, class_=AsyncSession, expire_on_commit=False)
        return None

    async def _load_fallback_template(self, chat: Chat) -> PromptTemplateSnapshot | None:
        """Load and immediately release the sync default-template lookup if needed."""
        if chat.template is not None:
            return None
        if chat.model is not None and chat.model.template is not None:
            return None
        raw = await to_thread.run_sync(self.prompt_builder.load_default_template_and_release)
        return snapshot_template(raw)

    async def _load_and_validate_chat(
        self, chat_id: str, *, need_fallback_template: bool = True
    ) -> tuple[Tokenizer, PromptTemplateSnapshot | None]:
        """Validate model/key, resolve tokenizer, and load fallback template outside lock."""
        try:
            chat = await self.chat_repo.find_by_id_with_relations(chat_id, populate_existing=True)
            if chat is None:
                raise NotFoundError(f"Chat with ID '{chat_id}' not found")
            gateway_factory.validate_model_and_key(chat)
            tokenizer = await to_thread.run_sync(
                get_tokenizer, chat.model.resolved_capabilities if chat.model else None
            )
            fallback_template = (
                await self._load_fallback_template(chat) if need_fallback_template else None
            )
            return tokenizer, fallback_template
        finally:
            await self.uow.release_read()

    async def _acquire_claim_row(
        self,
        *,
        chat_id: str,
        source_message_id: str,
        target_message_id: str | None,
        expected_revision: int,
    ) -> str:
        """Insert a claim row after expiring any abandoned lease (caller holds lock)."""
        now = datetime.now(UTC)
        existing = await self.claim_repo.find_by_chat_id(chat_id)
        if existing is not None:
            if _as_utc(existing.expires_at) > now:
                raise _claim_conflict_error()
            await self.claim_repo.delete(existing)

        claim_id = gen_id()
        expires_at = now + timedelta(seconds=settings.chat.generation_claim_ttl_seconds)
        await self.claim_repo.create(
            ChatGenerationClaim(
                chat_id=chat_id,
                claim_id=claim_id,
                source_message_id=source_message_id,
                target_message_id=target_message_id,
                expected_revision=expected_revision,
                started_at=now,
                expires_at=expires_at,
            )
        )
        return claim_id

    async def claim_send(self, chat_id: str, content: str) -> GenerationPlan:
        """Save the user turn, acquire the chat's generation claim, and snapshot inputs."""
        tokenizer, fallback_template = await self._load_and_validate_chat(chat_id)

        try:
            locked_chat = await self.chat_repo.lock_by_id(chat_id)
            if locked_chat is None:
                raise NotFoundError(f"Chat with ID '{chat_id}' not found")

            # Check for an active claim BEFORE inserting the user turn so a rejected
            # overlapping request never mutates the transcript.
            now = datetime.now(UTC)
            existing = await self.claim_repo.find_by_chat_id(chat_id)
            if existing is not None:
                if _as_utc(existing.expires_at) > now:
                    await self.uow.rollback()
                    raise _claim_conflict_error()
                await self.claim_repo.delete(existing)

            chat = await self.chat_repo.find_by_id_with_relations(chat_id, populate_existing=True)
            if chat is None:
                await self.uow.rollback()
                raise NotFoundError(f"Chat with ID '{chat_id}' not found")
            gateway_factory.validate_model_and_key(chat)

            user_message = Message(
                chat_id=chat_id,
                role=MessageRole.USER,
                content=content,
                token_count=tokenizer.count(content),
                token_count_tokenizer=tokenizer.name,
                token_count_hash=narrative_digest(content),
            )
            chat.preview = content[:50]
            chat.transcript_revision += 1
            created_user = await self.message_repo.create(user_message)

            claim_id = gen_id()
            expires_at = now + timedelta(seconds=settings.chat.generation_claim_ttl_seconds)
            await self.claim_repo.create(
                ChatGenerationClaim(
                    chat_id=chat_id,
                    claim_id=claim_id,
                    source_message_id=created_user.id,
                    target_message_id=None,
                    expected_revision=chat.transcript_revision,
                    started_at=now,
                    expires_at=expires_at,
                )
            )
            messages = await self.message_repo.find_by_chat_id(chat_id)
            chat_snap = snapshot_chat(chat, fallback_template=fallback_template)
            msg_snaps = snapshot_messages(messages)
            user_snap = MessageSnapshot(
                id=created_user.id,
                role=created_user.role,
                content=created_user.content,
                token_count=created_user.token_count,
                reasoning_content=created_user.reasoning_content,
                token_count_tokenizer=created_user.token_count_tokenizer,
                token_count_hash=created_user.token_count_hash,
                content_revision=created_user.content_revision,
            )
            expected_revision = chat.transcript_revision
            await self.uow.commit()
        except IntegrityError as exc:
            await self.uow.rollback()
            raise _claim_conflict_error() from exc
        except Exception:
            await self.uow.rollback()
            raise

        return GenerationPlan(
            claim_id=claim_id,
            chat_id=chat_id,
            source_message_id=user_snap.id,
            target_message_id=None,
            expected_revision=expected_revision,
            message_id=gen_id(),
            chat=chat_snap,
            prompt_messages=msg_snaps,
            tokenizer=tokenizer,
            user_message_snapshot=user_snap,
        )

    async def claim_regenerate(self, chat_id: str) -> GenerationPlan:
        """Acquire a generation claim to regenerate the tail assistant turn or retry a
        dangling user turn. Shared verbatim by blocking JSON and streaming SSE."""
        tokenizer, fallback_template = await self._load_and_validate_chat(chat_id)

        try:
            locked_chat = await self.chat_repo.lock_by_id(chat_id)
            if locked_chat is None:
                raise NotFoundError(f"Chat with ID '{chat_id}' not found")

            latest_messages = await self.message_repo.find_latest_by_chat_id(chat_id, limit=1)
            if not latest_messages:
                await self.uow.rollback()
                raise ValidationError("Cannot regenerate: No messages in chat")

            chat = await self.chat_repo.find_by_id_with_relations(chat_id, populate_existing=True)
            if chat is None:
                await self.uow.rollback()
                raise NotFoundError(f"Chat with ID '{chat_id}' not found")
            gateway_factory.validate_model_and_key(chat)

            messages = await self.message_repo.find_by_chat_id(chat_id)
            target_message_id, prompt_entities, source_message_id, message_id = (
                _resolve_regenerate_target(messages, latest_messages[0])
            )

            claim_id = await self._acquire_claim_row(
                chat_id=chat_id,
                source_message_id=source_message_id,
                target_message_id=target_message_id,
                expected_revision=chat.transcript_revision,
            )
            chat_snap = snapshot_chat(chat, fallback_template=fallback_template)
            msg_snaps = snapshot_messages(prompt_entities)
            expected_revision = chat.transcript_revision
            await self.uow.commit()
        except IntegrityError as exc:
            await self.uow.rollback()
            raise _claim_conflict_error() from exc
        except Exception:
            await self.uow.rollback()
            raise

        return GenerationPlan(
            claim_id=claim_id,
            chat_id=chat_id,
            source_message_id=source_message_id,
            target_message_id=target_message_id,
            expected_revision=expected_revision,
            message_id=message_id,
            chat=chat_snap,
            prompt_messages=msg_snaps,
            tokenizer=tokenizer,
        )

    async def _verify_claim_and_tail(self, plan: GenerationPlan, chat: Chat) -> ChatGenerationClaim:
        """Ensure the lease, transcript revision, and tail passage still match ``plan``."""
        claim = await self.claim_repo.find_by_chat_id(plan.chat_id)
        if claim is None or claim.claim_id != plan.claim_id:
            await self.uow.rollback()
            raise _stale_conflict_error(
                "This generation expired or was replaced before it finished. Please retry."
            )

        if chat.transcript_revision != plan.expected_revision:
            await self.claim_repo.delete(claim)
            await self.uow.commit()
            raise _stale_conflict_error(
                "The chat transcript changed while generating this response. Please retry."
            )

        latest = await self.message_repo.find_latest_by_chat_id(plan.chat_id, limit=1)
        expected_tail = plan.target_message_id or plan.source_message_id
        if not latest or latest[0].id != expected_tail:
            await self.claim_repo.delete(claim)
            await self.uow.commit()
            raise _stale_conflict_error(
                "The target turn changed while generating this response. Please retry."
            )
        return claim

    async def _persist_regenerated_message(
        self,
        plan: GenerationPlan,
        claim: ChatGenerationClaim,
        *,
        content: str,
        reasoning: str | None,
        token_count: int,
    ) -> Message:
        """Update an existing assistant turn (or append an alternative) without committing."""
        assert plan.target_message_id is not None
        existing = await self.message_repo.lock_by_id_in_chat(plan.target_message_id, plan.chat_id)
        if existing is None:
            await self.claim_repo.delete(claim)
            await self.uow.commit()
            raise _stale_conflict_error("The message being regenerated was removed. Please retry.")
        if self.alternatives.alt_repo is not None:
            await self.alternatives.store(
                existing,
                content,
                token_count,
                reasoning=reasoning,
                tokenizer_name=plan.tokenizer.name,
                content_hash=narrative_digest(content),
                commit=False,
            )
            return existing

        if existing.content != content:
            existing.content_revision += 1
            existing.embedding_status = "pending"
            existing.embedding_error = None
        existing.content = content
        existing.token_count = token_count
        existing.token_count_tokenizer = plan.tokenizer.name
        existing.token_count_hash = narrative_digest(content)
        existing.reasoning_content = reasoning
        return await self.message_repo.update(existing)

    async def finalize_reply(
        self,
        plan: GenerationPlan,
        *,
        content: str,
        reasoning: str | None,
        token_count: int,
    ) -> Message:
        """Persist a completed reply atomically iff its claim and revision still match."""
        try:
            chat = await self.chat_repo.lock_by_id(plan.chat_id)
            if chat is None:
                await self.uow.rollback()
                raise NotFoundError(f"Chat with ID '{plan.chat_id}' not found")

            claim = await self._verify_claim_and_tail(plan, chat)
            chat.preview = content[:50]
            chat.transcript_revision += 1

            if plan.target_message_id is not None:
                stored = await self._persist_regenerated_message(
                    plan, claim, content=content, reasoning=reasoning, token_count=token_count
                )
            else:
                stored = await self.message_repo.create(
                    Message(
                        id=plan.message_id,
                        chat_id=plan.chat_id,
                        role=MessageRole.ASSISTANT,
                        content=content,
                        token_count=token_count,
                        token_count_tokenizer=plan.tokenizer.name,
                        token_count_hash=narrative_digest(content),
                        reasoning_content=reasoning,
                    )
                )

            await self.claim_repo.delete(claim)
            await self.uow.commit()
            return stored
        except Exception:
            await self.uow.rollback()
            raise

    async def release_claim(self, chat_id: str, claim_id: str) -> None:
        """Best-effort, cancellation-safe release of an owned claim in a fresh session."""
        with anyio.CancelScope(shield=True):
            factory = self._build_session_factory()
            if factory is not None:
                try:
                    async with factory() as session:
                        repo = AsyncGenerationClaimRepository(session)
                        await repo.delete_by_chat_id_and_claim_id(chat_id, claim_id)
                        await session.commit()
                except Exception:
                    pass
                return
            try:
                await self.claim_repo.delete_by_chat_id_and_claim_id(chat_id, claim_id)
                await self.uow.commit()
            except Exception:
                await self.uow.rollback()
