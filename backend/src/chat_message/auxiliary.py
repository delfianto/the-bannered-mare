"""Task-model auxiliary text generation for a chat.

Reply suggestions, tone chips, impersonation drafts, and titles — cheap,
disposable outputs kept off the main send/regenerate path. All flows read into
a detached snapshot and end their database transaction before waiting on the
provider; titles persist in a fresh short transaction afterward.
"""

import time
from typing import Any

from anyio import to_thread

from src.chat_message import gateway_factory, llm_audit, transcripts
from src.chat_message.context import MessageContextBuilder
from src.chat_message.helpers import get_chat_or_404
from src.chat_message.normalize import parse_structured_list
from src.chat_message.repository_async import AsyncMessageRepository
from src.chat_message.schemas import SuggestionMode
from src.chat_message.snapshot import (
    ChatSnapshot,
    MessageSnapshot,
    snapshot_chat,
    snapshot_messages,
    snapshot_template,
)
from src.chat_session.repository_async import AsyncChatRepository
from src.core.exceptions import ProviderException
from src.core.persistence import AsyncUnitOfWork
from src.core.tokenization import get_tokenizer
from src.prompt_template.budgeting import enforce_context_limit, resolve_reserved_output

# Appended to the cheap suggestion/tone prompts so thinking-capable task models
# emit a bare JSON array instead of reasoning tokens or markdown fences.
_JSON_ARRAY_ONLY = (
    "Do not think out loud, explain, or add any preamble. Reply with ONLY a compact "
    "JSON array of strings and nothing else — no reasoning, no markdown, no code "
    'fences. Begin the reply with "[" and end it with "]".'
)


class AuxiliaryGenerationService:
    """Task-model scaffolding generation (suggestions + titles)."""

    def __init__(
        self,
        message_repo: AsyncMessageRepository,
        chat_repo: AsyncChatRepository,
        context: MessageContextBuilder,
        uow: AsyncUnitOfWork | None = None,
    ):
        self.message_repo = message_repo
        self.chat_repo = chat_repo
        self.context = context
        # Commits the title write; shares the parent's UoW (same session as chat_repo).
        self.uow = uow or AsyncUnitOfWork(chat_repo.db)

    async def _load_snapshot(
        self, chat_id: str, *, include_fallback_template: bool = False
    ) -> tuple[ChatSnapshot, list[MessageSnapshot]]:
        """Read chat + messages into detached snapshots and close the read transaction."""
        try:
            chat = await get_chat_or_404(self.chat_repo, chat_id)
            messages = await self.message_repo.find_by_chat_id(chat_id)
            fallback_template = None
            if (
                include_fallback_template
                and chat.template is None
                and (chat.model is None or chat.model.template is None)
            ):
                raw = await to_thread.run_sync(
                    self.context.prompt_builder.load_default_template_and_release
                )
                fallback_template = snapshot_template(raw)
            return (
                snapshot_chat(chat, fallback_template=fallback_template),
                snapshot_messages(messages),
            )
        finally:
            await self.uow.release_read()

    async def _build_suggestion_request(
        self,
        chat: ChatSnapshot,
        messages: list[MessageSnapshot],
        *,
        mode: SuggestionMode,
        tone: str | None,
        count: int,
    ) -> tuple[list[dict[str, Any]], Any]:
        """Build prompt messages and gateway for a suggestion request (no open DB txn)."""
        user_name = chat.persona.name if chat.persona else "the user"
        char_name = chat.character.name if chat.character else "the character"

        if mode == SuggestionMode.TONES:
            transcript = transcripts.recent_transcript(chat, messages)
            instruction = (
                f"Below is the recent exchange in a roleplay between {user_name} (the human "
                f"user) and {char_name}:\n\n{transcript}\n\n"
                f"Suggest {count} short labels (1-3 words each) for distinct tones or approaches "
                f"{user_name} could take in their next message, fitting the scene and what "
                f"{char_name} just said or did. Vary the emotional direction. Style examples "
                'only (do not reuse): "Stand your ground", "De-escalate", "Flirt back".\n\n'
                + _JSON_ARRAY_ONLY
            )
            api_messages = [{"role": "user", "content": instruction}]
            self._enforce_task_budget(chat, api_messages)
            return (
                api_messages,
                gateway_factory.build_task_gateway(chat, minimize_reasoning=True),
            )

        if mode == SuggestionMode.REPLY:
            transcript = transcripts.recent_transcript(chat, messages)
            persona_hint = transcripts.persona_hint(chat)
            instruction = (
                f"This is a roleplay between {user_name} (the human user) and {char_name}."
                f"{persona_hint}\n\nRecent exchange:\n{transcript}\n\n"
                f"Suggest {count} distinct, short options for what {user_name} could say next — "
                f"written in {user_name}'s voice and grounded in what {char_name} just said or "
                "did, each a different tone or direction, one or two sentences. Do not continue "
                f"the scene as {char_name}.\n\n"
                + _JSON_ARRAY_ONLY
                + ' Example: ["...", "...", "..."].'
            )
            api_messages = [{"role": "user", "content": instruction}]
            self._enforce_task_budget(chat, api_messages)
            return (
                api_messages,
                gateway_factory.build_task_gateway(chat, minimize_reasoning=True),
            )

        # Impersonate drafts the user's actual next turn, so keep full context on main model.
        # Validate model/route/provider/key before assembling RAG/lore context.
        gateway = gateway_factory.build_gateway(chat)
        tone_clause = f" Give it a {tone} tone." if tone else ""
        instruction = (
            f"You are now writing on behalf of {user_name} (the human user), NOT "
            f"{char_name}. Compose {user_name}'s next message in the first person, in "
            f"their voice, continuing the scene naturally.{tone_clause} Output only the "
            "message text — no quotation marks, no name label, and no commentary about "
            "the task."
        )
        api_messages = await self.context.assemble(chat, messages, extra_instruction=instruction)
        return api_messages, gateway

    @staticmethod
    def _enforce_task_budget(chat: ChatSnapshot, api_messages: list[dict[str, Any]]) -> None:
        model = chat.task_model or chat.model
        capabilities = model.resolved_capabilities if model else None
        tokenizer = get_tokenizer(capabilities)
        reserved_output = resolve_reserved_output(
            chat if chat.task_model is None else _task_budget_chat(chat)
        )
        enforce_context_limit(
            api_messages,
            capabilities=capabilities,
            reserved_output=reserved_output,
            tokenizer=tokenizer,
        )

    async def _call_gateway(
        self,
        *,
        gateway: Any,
        api_messages: list[dict[str, Any]],
        chat_id: str,
        audit_success: bool,
    ) -> Any:
        start = time.perf_counter()
        try:
            response = await gateway.chat_completion(api_messages)
        except Exception as e:
            await llm_audit.audit_error(
                gateway=gateway, api_messages=api_messages, chat_id=chat_id, start=start, error=e
            )
            if isinstance(e, ProviderException):
                raise
            raise ProviderException("Error communicating with AI provider.") from e

        if audit_success:
            await llm_audit.record_llm_audit(
                gateway=gateway,
                api_messages=api_messages,
                chat_id=chat_id,
                latency_ms=(time.perf_counter() - start) * 1000,
                content=response.content,
                finish_reason=response.finish_reason,
                usage=response.usage,
            )
        return response

    async def generate_suggestions(
        self,
        chat_id: str,
        mode: SuggestionMode = SuggestionMode.REPLY,
        tone: str | None = None,
        count: int = 3,
    ) -> list[str]:
        """Generate next-turn suggestions for the chat (no DB txn held during LLM wait)."""
        chat, messages = await self._load_snapshot(
            chat_id, include_fallback_template=(mode == SuggestionMode.IMPERSONATE)
        )
        api_messages, gateway = await self._build_suggestion_request(
            chat, messages, mode=mode, tone=tone, count=count
        )
        response = await self._call_gateway(
            gateway=gateway, api_messages=api_messages, chat_id=chat_id, audit_success=True
        )
        content = (response.content or "").strip()
        if mode == SuggestionMode.IMPERSONATE:
            draft = content.strip().strip('"').strip()
            return [draft] if draft else []
        return parse_structured_list(content, count)

    async def generate_title(self, chat_id: str) -> str:
        """Generate and persist a concise chat title via the task model."""
        chat, messages = await self._load_snapshot(chat_id)
        transcript = transcripts.title_transcript(chat, messages)
        if not transcript:
            return chat.title or ""

        instruction = (
            "Generate a concise, specific title for the roleplay conversation below. "
            "3-6 words, Title Case, no quotation marks, no trailing punctuation. Reply "
            "with only the title.\n\n"
            f"{transcript}"
        )
        api_messages: list[dict[str, Any]] = [{"role": "user", "content": instruction}]
        self._enforce_task_budget(chat, api_messages)
        gateway = gateway_factory.build_task_gateway(chat, minimize_reasoning=True)
        response = await self._call_gateway(
            gateway=gateway, api_messages=api_messages, chat_id=chat_id, audit_success=False
        )

        title = transcripts.clean_title(response.content or "")
        if title:
            live_chat = await self.chat_repo.find_by_id(chat_id)
            if live_chat is not None:
                live_chat.title = title
                _ = await self.chat_repo.update(live_chat)
                await self.uow.commit()
                return live_chat.title or ""
            await self.uow.rollback()
        return chat.title or ""


def _task_budget_chat(chat: ChatSnapshot) -> ChatSnapshot:
    """View a chat snapshot with its task model in the main slot (no RP preset)."""
    from dataclasses import replace

    return replace(chat, model=chat.task_model, preset=None)
