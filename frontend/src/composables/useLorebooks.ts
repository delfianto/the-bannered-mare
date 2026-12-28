import { ref } from "vue";
import type { components } from "@/api/schema";
import { client, extractApiError } from "@/api/client";

export type LorebookResponse = components["schemas"]["LorebookResponse"];
export type LorebookDetail = components["schemas"]["LorebookDetailResponse"];
export type LorebookCreate = components["schemas"]["LorebookCreate"];
export type LorebookUpdate = components["schemas"]["LorebookUpdate"];
export type LoreEntryResponse = components["schemas"]["LoreEntryResponse"];
export type LoreEntryCreate = components["schemas"]["LoreEntryCreate"];
export type LoreEntryUpdate = components["schemas"]["LoreEntryUpdate"];

export function useLorebooks() {
  const lorebooks = ref<LorebookResponse[]>([]);
  const currentLorebook = ref<LorebookDetail | null>(null);
  const loading = ref(false);
  const error = ref<Error | null>(null);

  const fetchLorebooks = async (characterId?: string) => {
    loading.value = true;
    error.value = null;

    try {
      const { data, error: apiError } = await client.GET("/api/lorebooks", {
        params: {
          query: characterId ? { character_id: characterId } : {},
        },
      });

      if (apiError) {
        throw extractApiError(apiError, "Failed to load lorebooks");
      }

      if (data) {
        lorebooks.value = data.items;
      }
    } catch (err) {
      error.value = err instanceof Error ? err : new Error("Unknown error");
      console.error("Error loading lorebooks:", err);
    } finally {
      loading.value = false;
    }
  };

  // Lorebooks applicable to a chat = the character's own + all global ones. The
  // backend has no single endpoint for this, so fetch both filters in parallel
  // and merge (a character-linked book that's also global would otherwise appear
  // twice), deduping by id.
  const fetchForChat = async (characterId?: string) => {
    loading.value = true;
    error.value = null;

    try {
      const requests = [client.GET("/api/lorebooks", { params: { query: { is_global: true } } })];
      if (characterId) {
        requests.push(
          client.GET("/api/lorebooks", { params: { query: { character_id: characterId } } }),
        );
      }

      const results = await Promise.all(requests);
      const merged = new Map<string, LorebookResponse>();
      for (const { data, error: apiError } of results) {
        if (apiError) {
          throw extractApiError(apiError, "Failed to load lorebooks");
        }
        for (const book of data?.items ?? []) merged.set(book.id, book);
      }
      lorebooks.value = [...merged.values()];
    } catch (err) {
      error.value = err instanceof Error ? err : new Error("Unknown error");
      console.error("Error loading lorebooks for chat:", err);
    } finally {
      loading.value = false;
    }
  };

  let detailRevision = 0;

  const fetchLorebook = async (id: string) => {
    const revision = ++detailRevision;
    loading.value = true;
    error.value = null;

    try {
      const { data, error: apiError } = await client.GET("/api/lorebooks/{lorebook_id}", {
        params: { path: { lorebook_id: id } },
      });

      if (revision !== detailRevision) return null;
      if (apiError) {
        throw extractApiError(apiError, "Failed to load lorebook");
      }

      if (data) {
        currentLorebook.value = data;
        return data;
      }
    } catch (err) {
      if (revision !== detailRevision) return null;
      error.value = err instanceof Error ? err : new Error("Unknown error");
      console.error("Error loading lorebook:", err);
    } finally {
      if (revision === detailRevision) loading.value = false;
    }
    return null;
  };

  const createLorebook = async (payload: LorebookCreate): Promise<LorebookResponse | null> => {
    error.value = null;
    try {
      const { data, error: apiError } = await client.POST("/api/lorebooks", {
        body: payload,
      });

      if (apiError) {
        throw extractApiError(apiError, "Failed to create lorebook");
      }

      if (data) {
        lorebooks.value.unshift(data);
        return data;
      }
      return null;
    } catch (err) {
      error.value = err instanceof Error ? err : new Error("Unknown error");
      console.error("Error creating lorebook:", err);
      return null;
    }
  };

  const updateLorebook = async (
    id: string,
    payload: LorebookUpdate,
  ): Promise<LorebookResponse | null> => {
    error.value = null;
    try {
      const { data, error: apiError } = await client.PUT("/api/lorebooks/{lorebook_id}", {
        params: { path: { lorebook_id: id } },
        body: payload,
      });

      if (apiError) {
        throw extractApiError(apiError, "Failed to update lorebook");
      }

      if (data) {
        const idx = lorebooks.value.findIndex((l) => l.id === id);
        if (idx !== -1) lorebooks.value[idx] = data;
        return data;
      }
      return null;
    } catch (err) {
      error.value = err instanceof Error ? err : new Error("Unknown error");
      console.error("Error updating lorebook:", err);
      return null;
    }
  };

  const deleteLorebook = async (id: string): Promise<boolean> => {
    error.value = null;
    try {
      const { error: apiError } = await client.DELETE("/api/lorebooks/{lorebook_id}", {
        params: { path: { lorebook_id: id } },
      });

      if (apiError) {
        throw extractApiError(apiError, "Failed to delete lorebook");
      }

      lorebooks.value = lorebooks.value.filter((l) => l.id !== id);
      return true;
    } catch (err) {
      error.value = err instanceof Error ? err : new Error("Unknown error");
      console.error("Error deleting lorebook:", err);
      return false;
    }
  };

  const createEntry = async (
    lorebookId: string,
    payload: LoreEntryCreate,
  ): Promise<LoreEntryResponse | null> => {
    error.value = null;
    try {
      const { data, error: apiError } = await client.POST("/api/lorebooks/{lorebook_id}/entries", {
        params: { path: { lorebook_id: lorebookId } },
        body: payload,
      });

      if (apiError) {
        throw extractApiError(apiError, "Failed to create entry");
      }

      if (data && currentLorebook.value?.id === lorebookId) {
        currentLorebook.value.entries.push(data);
      }
      return data ?? null;
    } catch (err) {
      error.value = err instanceof Error ? err : new Error("Unknown error");
      console.error("Error creating lore entry:", err);
      return null;
    }
  };

  const updateEntry = async (
    lorebookId: string,
    entryId: string,
    payload: LoreEntryUpdate,
  ): Promise<LoreEntryResponse | null> => {
    error.value = null;
    try {
      const { data, error: apiError } = await client.PUT(
        "/api/lorebooks/{lorebook_id}/entries/{entry_id}",
        {
          params: { path: { lorebook_id: lorebookId, entry_id: entryId } },
          body: payload,
        },
      );

      if (apiError) {
        throw extractApiError(apiError, "Failed to update entry");
      }

      if (data && currentLorebook.value?.id === lorebookId) {
        const idx = currentLorebook.value.entries.findIndex((e) => e.id === entryId);
        if (idx !== -1) currentLorebook.value.entries[idx] = data;
      }
      return data ?? null;
    } catch (err) {
      error.value = err instanceof Error ? err : new Error("Unknown error");
      console.error("Error updating lore entry:", err);
      return null;
    }
  };

  const deleteEntry = async (lorebookId: string, entryId: string): Promise<boolean> => {
    error.value = null;
    try {
      const { error: apiError } = await client.DELETE(
        "/api/lorebooks/{lorebook_id}/entries/{entry_id}",
        {
          params: { path: { lorebook_id: lorebookId, entry_id: entryId } },
        },
      );

      if (apiError) {
        throw extractApiError(apiError, "Failed to delete entry");
      }

      if (currentLorebook.value?.id === lorebookId) {
        currentLorebook.value.entries = currentLorebook.value.entries.filter(
          (e) => e.id !== entryId,
        );
      }
      return true;
    } catch (err) {
      error.value = err instanceof Error ? err : new Error("Unknown error");
      console.error("Error deleting lore entry:", err);
      return false;
    }
  };

  return {
    lorebooks,
    currentLorebook,
    loading,
    error,
    fetchLorebooks,
    fetchForChat,
    fetchLorebook,
    createLorebook,
    updateLorebook,
    deleteLorebook,
    createEntry,
    updateEntry,
    deleteEntry,
  };
}
