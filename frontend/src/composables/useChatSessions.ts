import { watch } from "vue";
import type { components } from "@/api/schema";
import { client, extractApiError } from "@/api/client";
import { useCursorList } from "@/composables/useCursorList";

type Chat = components["schemas"]["ChatResponse"];
type ChatUpdate = components["schemas"]["ChatUpdate"];

interface UseChatSessionsOptions {
  pageSize?: number;
  characterId?: () => string;
}

export function useChatSessions(options: UseChatSessionsOptions = {}) {
  const { pageSize = 20, characterId } = options;

  // Chats page newest-first and append each older batch at the end.
  const {
    items: chatSessions,
    loading,
    hasMore,
    error,
    load: loadSessions,
    loadMore,
    reset,
  } = useCursorList<Chat>({
    pageSize,
    hasMoreInitial: true,
    autoLoad: !characterId,
    errorContext: "Failed to load chats",
    fetchPage: (cursor, limit) =>
      client.GET("/api/chats", {
        params: { query: { limit, cursor: cursor || undefined, character_id: characterId?.() } },
      }),
    merge: (existing, batch, isInitial) => {
      if (isInitial) return batch;
      const knownIds = new Set(existing.map((chat) => chat.id));
      return [...existing, ...batch.filter((chat) => !knownIds.has(chat.id))];
    },
  });

  const refresh = () => {
    reset();
    loadSessions();
  };

  if (characterId) watch(characterId, refresh, { immediate: true });

  async function getChat(chatId: string) {
    const { data, error: apiError } = await client.GET("/api/chats/{chat_id}", {
      params: { path: { chat_id: chatId } },
    });
    if (apiError) return null;
    return data ?? null;
  }

  const updateChat = async (chatId: string, updates: ChatUpdate) => {
    try {
      const { data, error: apiError } = await client.PUT("/api/chats/{chat_id}", {
        params: { path: { chat_id: chatId } },
        body: updates,
      });
      if (apiError) {
        throw extractApiError(apiError, "Failed to update chat");
      }
      if (data) {
        // Merge the fresh response back so consumers (e.g. the header's model
        // label) reflect the update.
        const idx = chatSessions.value.findIndex((c) => c.id === chatId);
        if (idx !== -1) chatSessions.value[idx] = data;
        return data;
      }
      return null;
    } catch (err) {
      console.error("Error updating chat:", err);
      throw err;
    }
  };

  const deleteChat = async (chatId: string) => {
    try {
      const { error: apiError } = await client.DELETE("/api/chats/{chat_id}", {
        params: { path: { chat_id: chatId } },
      });
      if (apiError) throw extractApiError(apiError, "Failed to delete chat");
      chatSessions.value = chatSessions.value.filter((c) => c.id !== chatId);
    } catch (err) {
      console.error("Error deleting chat:", err);
      throw err;
    }
  };

  const applyProfile = async (chatId: string, profileId: string) => {
    try {
      const { data, error: apiError } = await client.POST("/api/chats/{chat_id}/profile", {
        params: { path: { chat_id: chatId } },
        body: { profile_id: profileId },
      });
      if (apiError) {
        throw extractApiError(apiError, "Failed to apply profile");
      }
      if (data) {
        const idx = chatSessions.value.findIndex((c) => c.id === chatId);
        if (idx !== -1) chatSessions.value[idx] = data;
        return data;
      }
      return null;
    } catch (err) {
      console.error("Error applying profile:", err);
      return null;
    }
  };

  // Auto-generate a concise title (via the chat's task model) and patch it into
  // the local session list. Best-effort — a failure just leaves the title unset.
  const generateTitle = async (chatId: string): Promise<string | null> => {
    try {
      const { data, error: apiError } = await client.POST("/api/chats/{chat_id}/messages/title", {
        params: { path: { chat_id: chatId } },
      });
      if (apiError || !data?.title) return null;
      const idx = chatSessions.value.findIndex((c) => c.id === chatId);
      if (idx !== -1) chatSessions.value[idx] = { ...chatSessions.value[idx], title: data.title };
      return data.title;
    } catch (err) {
      console.error("Error generating title:", err);
      return null;
    }
  };

  return {
    chatSessions,
    loading,
    hasMore,
    error,
    loadMore,
    refresh,
    getChat,
    updateChat,
    deleteChat,
    applyProfile,
    generateTitle,
  };
}
