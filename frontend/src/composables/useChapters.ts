import { ref, watch } from "vue";
import { client, extractApiError } from "@/api/client";
import type { components } from "@/api/schema";

export type Chapter = components["schemas"]["ChapterResponse"];
export type ChapterUpdate = components["schemas"]["ChapterUpdate"];

export function useChapters(getChatId: () => string) {
  const chapters = ref<Chapter[]>([]);
  const error = ref(false);
  const saving = ref(false);
  let revision = 0;

  watch(
    getChatId,
    async (id) => {
      const request = ++revision;
      chapters.value = [];
      error.value = false;
      if (!id) return;
      try {
        const { data, error: apiError } = await client.GET("/api/chats/{chat_id}/chapters", {
          params: { path: { chat_id: id } },
        });
        if (request === revision) {
          if (apiError) error.value = true;
          else chapters.value = data ?? [];
        }
      } catch {
        if (request === revision) error.value = true;
      }
    },
    { immediate: true },
  );

  async function save(messageId: string, update: ChapterUpdate) {
    const request = revision;
    saving.value = true;
    try {
      const { data, error: apiError } = await client.PUT(
        "/api/chats/{chat_id}/messages/{message_id}/chapter",
        {
          params: { path: { chat_id: getChatId(), message_id: messageId } },
          body: update,
        },
      );
      if (apiError || !data) throw extractApiError(apiError, "Could not update chapter");
      if (request !== revision) return false;
      const updated = chapters.value.filter((item) => item.id !== data.id);
      if (data.chapter_title) updated.push(data);
      chapters.value = updated.sort(
        (a, b) => a.created_at.localeCompare(b.created_at) || a.id.localeCompare(b.id),
      );
      return true;
    } finally {
      saving.value = false;
    }
  }

  return { chapters, error, saving, save };
}
