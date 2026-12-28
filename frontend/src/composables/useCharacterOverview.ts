import { ref, watch } from "vue";
import { client } from "@/api/client";
import type { Character } from "@/types/discover";
import { useChatSessions } from "./useChatSessions";

export function useCharacterOverview(getId: () => string) {
  const character = ref<Character>();
  const loading = ref(true);
  const failed = ref(false);
  const tales = useChatSessions({ pageSize: 8, characterId: getId });

  watch(
    getId,
    async (id, _, onCleanup) => {
      let cancelled = false;
      onCleanup(() => (cancelled = true));
      character.value = undefined;
      loading.value = true;
      failed.value = false;
      try {
        const { data, error, response } = await client.GET("/api/characters/{character_id}", {
          params: { path: { character_id: id } },
        });
        if (!cancelled) {
          if (error) failed.value = response.status !== 404;
          else character.value = data;
        }
      } catch {
        if (!cancelled) failed.value = true;
      } finally {
        if (!cancelled) loading.value = false;
      }
    },
    { immediate: true },
  );

  return { character, loading, failed, tales };
}
