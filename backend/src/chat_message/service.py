"""Message business logic service (orchestration over focused sub-modules)."""

from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from functools import partial
from typing import Any

from anyio import to_thread
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.chat_message import completion_runner, gateway_factory
from src.chat_message.alternatives import AlternativesService
from src.chat_message.auxiliary import AuxiliaryGenerationService
from src.chat_message.context import MessageContextBuilder
from src.chat_message.generation import GenerationCoordinator
from src.chat_message.helpers import get_chat_or_404
from src.chat_message.models import Message
from src.chat_message.repository_async import (
    AsyncGenerationClaimRepository,
    AsyncMessageAlternativeRepository,
    AsyncMessageRepository,
)
from src.chat_message.schemas import ChapterUpdate, MessageResponse, StreamEvent, SuggestionMode
from src.chat_message.snapshot import snapshot_chat, snapshot_template
from src.chat_session.models import Chat
from src.chat_session.repository_async import AsyncChatRepository
from src.chat_session.schemas import ChatBranchCreate
from src.core.config import settings
from src.core.exceptions import ConflictError, NotFoundError
from src.core.logging.logger_config import get_logger
from src.core.pagination import DEFAULT_PAGE_SIZE
from src.core.persistence import AsyncUnitOfWork
from src.core.persistence.models import MessageAlternative
from src.core.schemas import PaginatedResponse, PaginationMeta
from src.core.tokenization import Tokenizer, get_tokenizer, narrative_digest
from src.lore.service import LoreService
from src.prompt_template.prompt_builder import PromptBuilder
from src.rag.indexing import active_embedding_config, schedule_index_task
from src.rag.retrieval_service import RetrievalService

logger = get_logger(__name__)

_CURSOR_SEP = "|"


def _encode_message_cursor(created_at: datetime, message_id: str) -> str:
    """Composite pagination cursor ``"<iso8601>|<id>"`` (stable tie-breaker)."""
    return f"{created_at.isoformat()}{_CURSOR_SEP}{message_id}"


def _parse_message_cursor(cursor: str) -> tuple[datetime | None, str | None]:
    """Parse a cursor into ``(created_at, id)``."""
    ts_part, _, id_part = cursor.partition(_CURSOR_SEP)
    try:
        before_time = datetime.fromisoformat(ts_part.replace("Z", "+00:00"))
    except ValueError:
        logger.warning(f"Invalid cursor format: {cursor}")
        return None, None
    return before_time, (id_part or None)


def _copy_branch_messages(
    chat_id: str,
    history: list[Message],
    anchor: Message,
    alternative: MessageAlternative | None,
) -> list[Message]:
    """Clone history through ``anchor`` while preserving strict timestamp order."""
    copies: list[Message] = []
    for passage in history:
        selected = alternative if passage.id == anchor.id else None
        timestamp = passage.created_at
        # Source IDs break timestamp ties. New IDs would scramble those ties.
        if copies and timestamp <= copies[-1].created_at:
            timestamp = copies[-1].created_at + timedelta(microseconds=1)
        copies.append(
            Message(
                chat_id=chat_id,
                role=passage.role,
                content=selected.content if selected else passage.content,
                token_count=selected.token_count if selected else passage.token_count,
                token_count_tokenizer=None if selected else passage.token_count_tokenizer,
                token_count_hash=None if selected else passage.token_count_hash,
                reasoning_content=(
                    selected.reasoning_content if selected else passage.reasoning_content
                ),
                chapter_title=passage.chapter_title,
                chapter_location=passage.chapter_location,
                chapter_time=passage.chapter_time,
                created_at=timestamp,
            )
        )
    return copies


class ChatMessageService:
    """Service for message-related business logic (FULLY ASYNC)."""

    def __init__(
        self,
        message_repo: AsyncMessageRepository,
        chat_repo: AsyncChatRepository,
        prompt_builder: PromptBuilder,
        lore_service: LoreService | None = None,
        alt_repo: AsyncMessageAlternativeRepository | None = None,
        retrieval_service: RetrievalService | None = None,
        uow: AsyncUnitOfWork | None = None,
        claim_repo: AsyncGenerationClaimRepository | None = None,
        async_session_factory: async_sessionmaker[AsyncSession] | None = None,
    ):
        self.message_repo = message_repo
        self.chat_repo = chat_repo
        self.prompt_builder = prompt_builder
        self.alt_repo = alt_repo
        self.retrieval_service = retrieval_service
        self.uow = uow or AsyncUnitOfWork(message_repo.db)
        self.claim_repo = claim_repo or AsyncGenerationClaimRepository(message_repo.db)
        self.context = MessageContextBuilder(prompt_builder, lore_service, retrieval_service)
        self.alternatives = AlternativesService(message_repo, alt_repo, self.uow, chat_repo)
        self.aux = AuxiliaryGenerationService(message_repo, chat_repo, self.context, self.uow)
        self.coordinator = GenerationCoordinator(
            message_repo=message_repo,
            chat_repo=chat_repo,
            claim_repo=self.claim_repo,
            prompt_builder=prompt_builder,
            alternatives=self.alternatives,
            uow=self.uow,
            async_session_factory=async_session_factory,
        )

    def _build_index_session_factory(self) -> async_sessionmaker[AsyncSession] | None:
        return self.coordinator._build_session_factory()  # pyright: ignore[reportPrivateUsage]

    def _schedule_vectorize(
        self, message_id: str, chat_id: str, content: str, content_revision: int
    ) -> None:
        """Schedule message embedding off the foreground completion/SSE path."""
        retrieval = self.retrieval_service
        if retrieval is None or not settings.rag.vectorize_messages:
            return
        config_key, model_name, dimensions = active_embedding_config()
        session_factory = self._build_index_session_factory()

        async def _run() -> None:
            try:
                if session_factory is not None and isinstance(retrieval, RetrievalService):
                    async with session_factory() as bg_session:
                        bg_service = retrieval.with_async_session(bg_session)
                        await bg_service.vectorize_message(
                            message_id=message_id,
                            chat_id=chat_id,
                            content=content,
                            model_name=model_name,
                            dimensions=dimensions,
                            source_revision=content_revision,
                            config_key=config_key,
                        )
                else:
                    await retrieval.vectorize_message(
                        message_id=message_id,
                        chat_id=chat_id,
                        content=content,
                        model_name=model_name,
                        dimensions=dimensions,
                        source_revision=content_revision,
                        config_key=config_key,
                    )
            except Exception:
                logger.warning("message_vectorize_failed", message_id=message_id, exc_info=True)

        schedule_index_task(_run())

    async def _vectorize(self, message: Message) -> None:
        """Schedule indexing for a message without delaying foreground completion."""
        self._schedule_vectorize(
            message.id, message.chat_id, message.content, message.content_revision
        )

    async def _vectorize_snapshot(
        self, message_id: str, chat_id: str, content: str, content_revision: int = 1
    ) -> None:
        """Schedule indexing for a user turn from its detached snapshot."""
        self._schedule_vectorize(message_id, chat_id, content, content_revision)

    async def _get_chat_by_id(self, chat_id: str) -> Chat:
        """Get a chat with all relations or raise 404."""
        return await get_chat_or_404(self.chat_repo, chat_id)

    @staticmethod
    def _tokenizer(chat: Chat) -> Tokenizer:
        return get_tokenizer(chat.model.resolved_capabilities if chat.model else None)

    async def get_messages(
        self, chat_id: str, limit: int = DEFAULT_PAGE_SIZE, cursor: str | None = None
    ) -> PaginatedResponse[MessageResponse]:
        """Get messages with cursor-based pagination."""
        await self._get_chat_by_id(chat_id)

        before_time, before_id = _parse_message_cursor(cursor) if cursor else (None, None)
        raw_messages = await self.message_repo.find_latest_by_chat_id(
            chat_id=chat_id, limit=limit + 1, before=before_time, before_id=before_id
        )

        has_more = len(raw_messages) > limit
        if has_more:
            raw_messages = raw_messages[:limit]

        next_cursor = None
        if raw_messages:
            last = raw_messages[-1]
            next_cursor = _encode_message_cursor(last.created_at, last.id)

        return PaginatedResponse(
            items=[MessageResponse.model_validate(msg) for msg in raw_messages],
            meta=PaginationMeta(
                limit=limit, has_more=has_more, cursor=next_cursor, total=None, page=None
            ),
        )

    async def generate_suggestions(
        self,
        chat_id: str,
        mode: SuggestionMode = SuggestionMode.REPLY,
        tone: str | None = None,
        count: int = 3,
    ) -> list[str]:
        """Generate next-turn suggestions (reply cards / impersonation / tone chips)."""
        return await self.aux.generate_suggestions(chat_id, mode=mode, tone=tone, count=count)

    async def generate_title(self, chat_id: str) -> str:
        """Generate and persist a concise chat title via the task model."""
        return await self.aux.generate_title(chat_id)

    async def preview_prompt(self, chat_id: str) -> dict[str, Any]:
        """Resolved prompt scaffolding + effective sampler params for a chat."""
        try:
            chat = await self._get_chat_by_id(chat_id)
            fallback = None
            if chat.template is None and (chat.model is None or chat.model.template is None):
                raw = await to_thread.run_sync(
                    self.prompt_builder.load_default_template_and_release
                )
                fallback = snapshot_template(raw)
            snap = snapshot_chat(chat, fallback_template=fallback)
        finally:
            await self.uow.release_read()

        api_messages = await to_thread.run_sync(
            partial(
                self.prompt_builder.build_api_messages,
                snap,
                messages=[],
                activated_lore=None,
                rag_results=None,
                enforce_limit=False,
            )
        )
        gateway = gateway_factory.build_gateway(snap, check_eligibility=False)
        route = gateway_factory.resolve_active_route(snap.model) if snap.model else None
        return {
            "model_display_name": snap.model.display_name if snap.model else None,
            "provider_name": route.provider.name if route else None,
            "model_identifier": route.model_identifier if route else None,
            "parameters": gateway.effective_parameters(),
            "messages": [
                {"role": m.get("role", ""), "content": m.get("content", "")} for m in api_messages
            ],
        }

    async def _resolve_branch_target(
        self, chat_id: str, branch: ChatBranchCreate
    ) -> tuple[Chat, Message, MessageAlternative | None]:
        """Load source chat, anchor passage, and optional alternative for branching."""
        source = await self._get_chat_by_id(chat_id)
        anchor = await self.message_repo.find_by_id_in_chat(branch.message_id, chat_id)
        if anchor is None:
            raise NotFoundError("Branch point not found in this tale")

        alternative = None
        if branch.alternative_id:
            alternative = (
                await self.alt_repo.find_by_id(branch.alternative_id) if self.alt_repo else None
            )
            if alternative is None or alternative.message_id != anchor.id:
                raise NotFoundError("Alternative not found for this passage")
        return source, anchor, alternative

    async def branch_chat(self, chat_id: str, branch: ChatBranchCreate) -> Chat:
        """Copy a transcript prefix without changing the source or its active alternative."""
        source, anchor, alternative = await self._resolve_branch_target(chat_id, branch)
        history = await self.message_repo.find_through(anchor)
        chat = await self.chat_repo.create(
            Chat(
                title=branch.title,
                parent_chat_id=source.id,
                branch_from_message_id=anchor.id,
                character_id=source.character_id,
                model_id=source.model_id,
                model_name=source.model_name,
                task_model_id=source.task_model_id,
                persona_id=source.persona_id,
                template_id=source.template_id,
                preset_id=source.preset_id,
                initial_profile_name=source.initial_profile_name,
                last_profile_name=source.last_profile_name,
                preview=(alternative.content if alternative else anchor.content)[:50],
            )
        )
        copies = _copy_branch_messages(chat.id, history, anchor, alternative)
        await self.message_repo.create_batch(copies)
        await self.uow.commit()
        return await self._get_chat_by_id(chat.id)

    async def list_chapters(self, chat_id: str) -> list[Message]:
        """List chapter anchors for an existing tale."""
        await self._get_chat_by_id(chat_id)
        return await self.message_repo.find_chapter_anchors(chat_id)

    async def update_chapter(
        self, chat_id: str, message_id: str, chapter: ChapterUpdate
    ) -> Message:
        """Write a chapter label without changing the anchored passage."""
        message = await self.message_repo.find_by_id_in_chat(message_id, chat_id)
        if message is None:
            raise NotFoundError(f"Message '{message_id}' not found in chat '{chat_id}'")
        message.chapter_title = chapter.chapter_title
        message.chapter_location = (
            (chapter.chapter_location or None) if chapter.chapter_title else None
        )
        message.chapter_time = (chapter.chapter_time or None) if chapter.chapter_title else None
        await self.message_repo.update(message)
        await self.uow.commit()
        return message

    async def edit_message(self, chat_id: str, message_id: str, content: str) -> Message:
        """Edit a message's content, recount tokens, and advance transcript_revision."""
        locked_chat = await self.chat_repo.lock_by_id(chat_id)
        if locked_chat is None:
            raise NotFoundError(f"Chat with ID '{chat_id}' not found")
        chat = await self._get_chat_by_id(chat_id)

        message = await self.message_repo.lock_by_id_in_chat(message_id, chat_id)
        if not message:
            raise NotFoundError(f"Message '{message_id}' not found in chat '{chat_id}'")

        tokenizer = await to_thread.run_sync(self._tokenizer, chat)
        if message.content != content:
            message.content_revision += 1
            message.embedding_status = "pending"
            message.embedding_error = None
        message.content = content
        message.token_count = tokenizer.count(content)
        message.token_count_tokenizer = tokenizer.name
        message.token_count_hash = narrative_digest(content)
        locked_chat.transcript_revision += 1

        latest = await self.message_repo.find_latest_by_chat_id(chat_id, limit=1)
        if latest and latest[0].id == message.id:
            locked_chat.preview = content[:50]

        updated = await self.message_repo.update(message)
        await self.uow.commit()
        await self._vectorize(updated)
        return updated

    async def send_message(self, chat_id: str, content: str) -> Message:
        """Send a message and get an AI response (non-streaming)."""
        plan = await self.coordinator.claim_send(chat_id, content)
        try:
            api_messages = await self.context.assemble(plan.chat, plan.prompt_messages)
            estimated_tokens = completion_runner.log_token_budget(api_messages, plan.tokenizer)
            created = await completion_runner.run_blocking_completion(
                coordinator=self.coordinator,
                plan=plan,
                api_messages=api_messages,
                vectorize=self._vectorize,
                estimated_tokens=estimated_tokens,
            )
        finally:
            await self.coordinator.release_claim(plan.chat_id, plan.claim_id)

        if plan.user_message_snapshot is not None:
            await self._vectorize_snapshot(
                plan.user_message_snapshot.id,
                plan.chat_id,
                plan.user_message_snapshot.content,
                plan.user_message_snapshot.content_revision,
            )
        return created

    async def send_message_stream(self, chat_id: str, content: str) -> AsyncIterator[StreamEvent]:
        """Send a message and get a streaming AI response."""
        try:
            plan = await self.coordinator.claim_send(chat_id, content)
        except ConflictError as exc:
            yield StreamEvent(
                type="error",
                message=str(exc),
                code=completion_runner.conflict_error_code(exc),
            )
            return

        try:
            api_messages = await self.context.assemble(plan.chat, plan.prompt_messages)
            stream_iter = completion_runner.stream_completion(
                coordinator=self.coordinator,
                plan=plan,
                api_messages=api_messages,
                vectorize=self._vectorize,
            )
            try:
                async for event in stream_iter:
                    yield event
            finally:
                await completion_runner.close_async_iter(stream_iter)
        finally:
            await self.coordinator.release_claim(plan.chat_id, plan.claim_id)

        if plan.user_message_snapshot is not None:
            await self._vectorize_snapshot(
                plan.user_message_snapshot.id,
                plan.chat_id,
                plan.user_message_snapshot.content,
                plan.user_message_snapshot.content_revision,
            )

    async def regenerate(self, chat_id: str) -> Message:
        """Regenerate the tail assistant reply or retry an unanswered user turn (JSON)."""
        plan = await self.coordinator.claim_regenerate(chat_id)
        try:
            api_messages = await self.context.assemble(plan.chat, plan.prompt_messages)
            return await completion_runner.run_blocking_completion(
                coordinator=self.coordinator,
                plan=plan,
                api_messages=api_messages,
                vectorize=self._vectorize,
            )
        finally:
            await self.coordinator.release_claim(plan.chat_id, plan.claim_id)

    async def regenerate_stream(self, chat_id: str) -> AsyncIterator[StreamEvent]:
        """Regenerate the tail assistant reply or retry an unanswered user turn (SSE)."""
        try:
            plan = await self.coordinator.claim_regenerate(chat_id)
        except ConflictError as exc:
            yield StreamEvent(
                type="error",
                message=str(exc),
                code=completion_runner.conflict_error_code(exc),
            )
            return

        try:
            api_messages = await self.context.assemble(plan.chat, plan.prompt_messages)
            stream_iter = completion_runner.stream_completion(
                coordinator=self.coordinator,
                plan=plan,
                api_messages=api_messages,
                vectorize=self._vectorize,
            )
            try:
                async for event in stream_iter:
                    yield event
            finally:
                await completion_runner.close_async_iter(stream_iter)
        finally:
            await self.coordinator.release_claim(plan.chat_id, plan.claim_id)

    async def list_alternatives(self, chat_id: str, message_id: str) -> list[MessageAlternative]:
        """List all alternatives for a message."""
        return await self.alternatives.list(chat_id, message_id)

    async def activate_alternative(
        self, chat_id: str, message_id: str, alternative_id: str
    ) -> Message:
        """Switch the active alternative on a message."""
        message = await self.alternatives.activate(chat_id, message_id, alternative_id)
        await self._vectorize(message)
        return message
