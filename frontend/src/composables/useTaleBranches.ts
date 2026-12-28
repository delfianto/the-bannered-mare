import { ref } from "vue";
import { client, extractApiError } from "@/api/client";
import type { components } from "@/api/schema";

type BranchRequest = components["schemas"]["ChatBranchCreate"];

export function useTaleBranches() {
  const creating = ref(false);

  async function createBranch(chatId: string, body: BranchRequest) {
    if (creating.value) return;
    creating.value = true;
    try {
      const { data, error } = await client.POST("/api/chats/{chat_id}/branches", {
        params: { path: { chat_id: chatId } },
        body,
      });
      if (error || !data) throw extractApiError(error, "Unable to create branch");
      return data;
    } finally {
      creating.value = false;
    }
  }
  return { creating, createBranch };
}
