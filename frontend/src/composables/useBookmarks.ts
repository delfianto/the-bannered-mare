import { ref, onMounted, computed } from "vue";
import type { components } from "@/api/schema";
import { client, extractApiError } from "@/api/client";

type CharacterResponse = components["schemas"]["CharacterResponse"];
type ChatResponse = components["schemas"]["ChatResponse"];
type MessageResponse = components["schemas"]["MessageResponse"];

export async function listSavedPassages(chatId?: string) {
  const { data, error } = await client.GET("/api/bookmarks/messages", {
    params: { query: { chat_id: chatId } },
  });
  if (error) throw extractApiError(error, "Failed to load saved passages");
  return data?.items ?? [];
}

export function useBookmarks() {
  const characters = ref<CharacterResponse[]>([]);
  const sessions = ref<ChatResponse[]>([]);
  const messages = ref<MessageResponse[]>([]);
  const loading = ref(true);
  const error = ref<Error | null>(null);

  const totalCount = computed(
    () => characters.value.length + sessions.value.length + messages.value.length,
  );

  async function load() {
    loading.value = true;
    error.value = null;

    try {
      const [charRes, sessRes, msgRes] = await Promise.all([
        client.GET("/api/bookmarks/characters"),
        client.GET("/api/bookmarks/sessions"),
        listSavedPassages(),
      ]);

      const firstError = charRes.error || sessRes.error;
      if (firstError) throw extractApiError(firstError, "Failed to load bookmarks");

      characters.value = charRes.data?.items ?? [];
      sessions.value = sessRes.data?.items ?? [];
      messages.value = msgRes;
    } catch (err) {
      error.value = err instanceof Error ? err : new Error("Failed to load bookmarks");
    } finally {
      loading.value = false;
    }
  }

  onMounted(load);

  return { characters, sessions, messages, loading, error, totalCount, refresh: load };
}
