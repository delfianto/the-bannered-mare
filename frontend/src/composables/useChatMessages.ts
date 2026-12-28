import { onScopeDispose, ref, watch } from "vue";
import type { components } from "@/api/schema";
import { client, extractApiError, streamFetch } from "@/api/client";
import { useCompletionSignal } from "@/composables/useCompletionSignal";
import { useCursorList } from "@/composables/useCursorList";
import type { StreamEvent } from "@/types/chat";

type Message = components["schemas"]["MessageResponse"];

interface UseChatMessagesOptions {
  pageSize?: number;
  autoLoad?: boolean;
}

export function useChatMessages(
  getChatId: () => string | null,
  options: UseChatMessagesOptions = {},
) {
  const { pageSize = 20, autoLoad = true } = options;

  // The API returns messages Newest -> Oldest; we display Oldest -> Newest, so
  // each batch is reversed and older pages are prepended on top. `items` is
  // returned as-is (aliased to `messages`) so the streaming path below can keep
  // mutating it directly. The chat-switch watch drives the initial load, so the
  // factory doesn't autoLoad.
  const {
    items: messages,
    loading,
    hasMore,
    error,
    load: loadMessages,
    loadMore,
    reset,
  } = useCursorList<Message>({
    pageSize,
    hasMoreInitial: false,
    autoLoad: false,
    errorContext: "Failed to load messages",
    fetchPage: (cursor, limit) => {
      const chatId = getChatId();
      if (!chatId) return null;
      return client.GET("/api/chats/{chat_id}/messages", {
        params: { path: { chat_id: chatId }, query: { limit, cursor: cursor || undefined } },
      });
    },
    merge: (existing, batch, isInitial) => {
      const sortedBatch = [...batch].reverse();
      return isInitial ? sortedBatch : [...sortedBatch, ...existing];
    },
  });

  const refresh = () => {
    reset();
    loadMessages();
  };

  // Track if we are currently generating (prevents double clicks and triggers scroll)
  const isGenerating = ref(false);

  // Aborts the in-flight SSE generation (chat switch or an explicit stop), so we
  // don't keep reading tokens for a chat the user already left.
  let abortController: AbortController | null = null;

  const stop = () => abortController?.abort();

  const cancelGeneration = () => {
    stop();
    abortController = null;
    isGenerating.value = false;
  };

  let disposed = false;
  onScopeDispose(() => {
    disposed = true;
    cancelGeneration();
  });

  // Announce every settled LLM call (success or error — both write audit rows)
  // so listeners like the drawer's Logs tab can refresh without a page reload.
  const { notify: notifyCompletion } = useCompletionSignal();

  // Next-turn suggestions (reply candidates / tone-steered impersonation)
  const suggesting = ref(false);

  const fetchSuggestions = async (opts: {
    mode: "reply" | "impersonate" | "tones";
    tone?: string | null;
    count?: number;
  }): Promise<string[]> => {
    const chatId = getChatId();
    if (!chatId) return [];
    suggesting.value = true;
    try {
      const { data, error: apiError } = await client.POST(
        "/api/chats/{chat_id}/messages/suggestions",
        {
          params: { path: { chat_id: chatId } },
          body: { mode: opts.mode, tone: opts.tone ?? null, count: opts.count ?? 3 },
        },
      );
      if (apiError) throw extractApiError(apiError, "Failed to get suggestions");
      return data?.suggestions ?? [];
    } catch (err) {
      error.value = err instanceof Error ? err : new Error("Failed to get suggestions");
      return [];
    } finally {
      suggesting.value = false;
      notifyCompletion(chatId);
    }
  };

  // Append an empty assistant bubble up front so the UI can show the "pending"
  // (quill) state inside it while we wait for the first token. readStream then
  // fills this same message as events arrive.
  const addAssistantPlaceholder = (): string => {
    const placeholder: Message = {
      id: crypto.randomUUID(),
      role: "assistant",
      content: "",
      active_index: 0,
      is_bookmarked: false,
      created_at: new Date().toISOString(),
      chat_id: getChatId()!,
    };
    messages.value = [...messages.value, placeholder];
    return placeholder.id;
  };

  // Helper to process the SSE stream (Shared logic). The empty assistant
  // placeholder is created by the caller so the bubble shows immediately.
  const readStream = async (
    response: Response,
    placeholderId: string,
    onStart?: (id: string) => void,
  ) => {
    if (!response.body) return;
    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    let buffer = "";
    let streamError: string | null = null;
    // The backend's `start` event carries the persisted message id; adopt it so
    // post-stream edits/alternatives target the real row, not the client uuid.
    let currentId = placeholderId;

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split("\n\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const dataStr = line.slice(6);
          if (dataStr === "[DONE]") continue;

          // Discriminated StreamEvent (mirrors the backend); JSON.parse is
          // untyped, so assert to the union and narrow on `type` below.
          let event: StreamEvent | null = null;
          try {
            event = JSON.parse(dataStr) as StreamEvent;
          } catch (e) {
            console.warn("Stream parse error", e);
          }
          if (!event) continue;

          if (event.type === "start") {
            // Swap the placeholder's client uuid for the backend id up front so
            // the freshly-streamed reply can be edited/re-rolled without a reload.
            if (event.message_id) {
              const startIdx = messages.value.findIndex((m) => m.id === currentId);
              if (startIdx === -1) return;
              messages.value[startIdx] = { ...messages.value[startIdx], id: event.message_id };
              currentId = event.message_id;
              onStart?.(currentId);
            }
            continue;
          }

          // Re-find by id every write: a chat switch resets `messages`, so a
          // cached index would write tokens into the wrong (or gone) message.
          const idx = messages.value.findIndex((m) => m.id === currentId);
          if (idx === -1) return;
          const currentMsg = messages.value[idx];

          if (event.type === "text" && event.content) {
            // New object reference so standard watchers trigger.
            messages.value[idx] = {
              ...currentMsg,
              content: currentMsg.content + event.content,
            };
          } else if (event.type === "reasoning" && event.content) {
            messages.value[idx] = {
              ...currentMsg,
              reasoning_content: (currentMsg.reasoning_content ?? "") + event.content,
            };
          } else if (event.type === "error") {
            streamError = event.message ?? "Generation failed";
            break;
          }
        }

        if (streamError) break;
      }
    } catch (err) {
      // Drop the placeholder if nothing streamed yet (kept once it accumulated
      // content) so an early stop or mid-stream failure never leaves a blank
      // assistant bubble. The id may already be the backend id (start event).
      messages.value = messages.value.filter((m) => m.id !== currentId || m.content);
      // Re-throw everything, incl. AbortError, so the caller can react: sendMessage
      // returns quietly, regenerate restores the reply it optimistically removed.
      throw err;
    } finally {
      await reader.cancel().catch(() => {});
      reader.releaseLock();
    }

    if (streamError) {
      // Drop the empty placeholder so an error never lingers as a blank reply.
      messages.value = messages.value.filter((m) => m.id !== currentId || m.content);
      throw new Error(streamError);
    }
  };

  const regenerate = async () => {
    const chatId = getChatId();
    if (!chatId || isGenerating.value) return;

    const tail = messages.value.at(-1);
    const previousReply = tail?.role === "assistant" ? tail : undefined;
    if (previousReply) messages.value.pop();

    const placeholderId = addAssistantPlaceholder();
    let generatedId = placeholderId;
    isGenerating.value = true;
    error.value = null;
    const controller = new AbortController();
    abortController = controller;

    try {
      const response = await streamFetch(
        `/api/chats/${chatId}/messages?stream=true&regenerate=true`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(null),
          signal: controller.signal,
        },
      );

      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.detail || "Regeneration failed");
      }

      await readStream(response, placeholderId, (id) => (generatedId = id));
    } catch (err) {
      if (disposed || abortController !== controller || getChatId() !== chatId) return;
      // Only roll back the speculative reply. The history cursor still points
      // to the oldest loaded page, even if more pages arrived during the stream.
      messages.value = messages.value.filter((message) => message.id !== generatedId);
      if (previousReply) messages.value.push(previousReply);
      try {
        const { data } = await client.GET("/api/chats/{chat_id}/messages", {
          params: { path: { chat_id: chatId }, query: { limit: 2 } },
        });
        if (disposed || abortController !== controller || getChatId() !== chatId) return;
        const saved = data?.items.find(
          (message) => message.id === (previousReply?.id ?? generatedId),
        );
        if (saved) {
          if (previousReply) messages.value[messages.value.length - 1] = saved;
          else messages.value.push(saved);
        }
      } catch {
        // The previous reply is already restored locally.
      }
      if (abortController === controller && (err as Error)?.name !== "AbortError") {
        error.value = err instanceof Error ? err : new Error("Regeneration failed");
      }
    } finally {
      if (abortController === controller) {
        abortController = null;
        isGenerating.value = false;
      }
      notifyCompletion(chatId);
    }
  };

  const unconfirmedPassages = ref(new Set<string>());

  // A user turn can be committed before the reply fails or is cancelled.
  // Only adopt a new server row, so repeating an earlier line can't target it.
  async function reconcileSentUserMessage(temp: Message, knownIds: Set<string>) {
    try {
      const { data } = await client.GET("/api/chats/{chat_id}/messages", {
        params: { path: { chat_id: temp.chat_id }, query: { limit: 2 } },
      });
      if (disposed || getChatId() !== temp.chat_id) return;
      const serverUser = data?.items.find((m) => m.role === "user");
      if (!serverUser || knownIds.has(serverUser.id) || serverUser.content !== temp.content) return;
      const idx = messages.value.findIndex((m) => m.id === temp.id);
      if (idx !== -1) messages.value[idx] = serverUser;
      unconfirmedPassages.value.delete(temp.id);
    } catch {
      // Keep the local copy readable while its server ID is unknown.
    }
  }

  const sendMessage = async (content: string) => {
    const chatId = getChatId();
    if (!chatId || isGenerating.value) return;

    // Optimistic Update (User Message)
    const tempUserMsg: Message = {
      id: crypto.randomUUID(),
      role: "user",
      content: content,
      active_index: 0,
      is_bookmarked: false,
      created_at: new Date().toISOString(),
      chat_id: chatId,
    };
    const knownIds = new Set(messages.value.map((message) => message.id));
    unconfirmedPassages.value.add(tempUserMsg.id);
    messages.value = [...messages.value, tempUserMsg];

    const placeholderId = addAssistantPlaceholder();
    isGenerating.value = true;
    error.value = null;
    const controller = new AbortController();
    abortController = controller;

    try {
      const response = await streamFetch(`/api/chats/${chatId}/messages?stream=true`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content }),
        signal: controller.signal,
      });

      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.detail || "Failed to send message");
      }

      await readStream(response, placeholderId);
    } catch (err) {
      // Also covers cancellation before response headers (readStream never ran).
      messages.value = messages.value.filter((m) => m.id !== placeholderId || m.content);
      if ((err as Error)?.name === "AbortError" || abortController !== controller) return;
      error.value = err instanceof Error ? err : new Error("Failed to send message");
    } finally {
      if (!disposed && abortController === controller && getChatId() === chatId) {
        await reconcileSentUserMessage(tempUserMsg, knownIds);
      }
      if (abortController === controller) {
        abortController = null;
        isGenerating.value = false;
      }
      notifyCompletion(chatId);
    }
  };

  const editMessage = async (messageId: string, newContent: string) => {
    const chatId = getChatId();
    if (!chatId) return;
    try {
      const { error: apiError } = await client.PUT("/api/chats/{chat_id}/messages/{message_id}", {
        params: { path: { chat_id: chatId, message_id: messageId } },
        body: { content: newContent },
      });
      if (apiError) throw extractApiError(apiError, "Failed to edit message");
      // Optimistic update
      const idx = messages.value.findIndex((m) => m.id === messageId);
      if (idx !== -1) {
        messages.value[idx] = { ...messages.value[idx], content: newContent };
      }
    } catch (err) {
      console.error("Error editing message:", err);
      throw err;
    }
  };

  const fetchAlternatives = async (messageId: string) => {
    const chatId = getChatId();
    if (!chatId) return [];
    const { data, error: apiError } = await client.GET(
      "/api/chats/{chat_id}/messages/{message_id}/alternatives",
      { params: { path: { chat_id: chatId, message_id: messageId } } },
    );
    if (apiError || !data) return [];
    return data;
  };

  const activateAlternative = async (messageId: string, alternativeId: string) => {
    const chatId = getChatId();
    if (!chatId) return;
    try {
      const { data, error: apiError } = await client.PUT(
        "/api/chats/{chat_id}/messages/{message_id}/alternatives/{alternative_id}/activate",
        {
          params: {
            path: { chat_id: chatId, message_id: messageId, alternative_id: alternativeId },
          },
        },
      );
      if (apiError || !data) throw extractApiError(apiError, "Failed to activate alternative");
      // Update message content locally
      const idx = messages.value.findIndex((m) => m.id === messageId);
      if (idx !== -1) {
        messages.value[idx] = {
          ...messages.value[idx],
          content: data.content,
          active_index: data.active_index,
        };
      }
    } catch (err) {
      console.error("Error activating alternative:", err);
    }
  };

  // Swipe between an assistant message's alternatives — lazy-loads + caches the
  // list, then activates the neighbour. Moved out of ChatView; operates
  // purely on `messages` + fetchAlternatives/activateAlternative above.
  type Alternative = Awaited<ReturnType<typeof fetchAlternatives>>[number];
  const alternativesCache = ref(new Map<string, Alternative[]>());

  function getAlternativeCount(messageId: string): number | undefined {
    const alts = alternativesCache.value.get(messageId);
    return alts ? alts.length : undefined;
  }

  async function loadAlternatives(messageId: string) {
    const cached = alternativesCache.value.get(messageId);
    if (cached) return cached;
    const chatId = getChatId();
    const items = await fetchAlternatives(messageId);
    if (chatId !== getChatId() || !messages.value.some((message) => message.id === messageId))
      return [];
    if (items.length) alternativesCache.value.set(messageId, items);
    return items;
  }

  async function handleSwipe(messageId: string, direction: "left" | "right") {
    const alts = await loadAlternatives(messageId);
    if (alts.length === 0) return;

    const msg = messages.value.find((m) => m.id === messageId);
    if (!msg) return;

    const currentIdx = msg.active_index ?? 0;
    let newIdx: number;

    if (direction === "left") {
      newIdx = currentIdx > 0 ? currentIdx - 1 : alts.length - 1;
    } else {
      newIdx = currentIdx < alts.length - 1 ? currentIdx + 1 : 0;
    }

    if (newIdx !== currentIdx && alts[newIdx]) {
      await activateAlternative(messageId, alts[newIdx].id);
    }
  }

  watch(
    () => getChatId(),
    (newChatId) => {
      // Cancel any in-flight generation for the chat we're leaving before we
      // reset messages, so its reader can't write into the new chat's array.
      cancelGeneration();
      unconfirmedPassages.value.clear();
      if (autoLoad && newChatId) {
        reset();
        loadMessages();
      } else if (!newChatId) {
        reset();
      }
    },
    { immediate: true },
  );

  return {
    messages,
    loading,
    hasMore,
    error,
    isGenerating,
    stop,
    suggesting,
    fetchSuggestions,
    regenerate,
    loadMore,
    refresh,
    sendMessage,
    unconfirmedPassages,
    editMessage,
    fetchAlternatives,
    activateAlternative,
    getAlternativeCount,
    handleSwipe,
    loadAlternatives,
  };
}
