import { ref } from "vue";
import { client, extractApiError } from "@/api/client";
import type { Message } from "@/types/chat";

export function usePassageBookmarks() {
  const pending = ref(new Set<string>());

  async function setSaved(messageId: string, saved: boolean): Promise<Message | undefined> {
    if (pending.value.has(messageId)) return;
    pending.value.add(messageId);
    try {
      const { data, error } = await client.PUT("/api/bookmarks/messages/{message_id}", {
        params: { path: { message_id: messageId } },
        body: { is_bookmarked: saved },
      });
      if (error) throw extractApiError(error, "Unable to save passage");
      return data;
    } finally {
      pending.value.delete(messageId);
    }
  }

  return { pending, setSaved };
}
