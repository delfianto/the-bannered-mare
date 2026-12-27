import { computed, type MaybeRefOrGetter, toValue } from "vue";
import { useLocalStorage } from "@vueuse/core";
import archive from "@/assets/scene-archive.webp";

type Scene = "none" | "archive";
const artwork = { archive };

export function useSceneArtwork(chatId: MaybeRefOrGetter<string | undefined>) {
  const preferences = useLocalStorage<Record<string, Scene>>("scene-artwork", {});
  const choice = computed<Scene>({
    get() {
      const id = toValue(chatId);
      if (!id) return "none";
      const saved = Object.hasOwn(preferences.value, id) ? preferences.value[id] : undefined;
      if (saved === "none" || saved === "archive") return saved;
      return import.meta.env.VITE_USE_MOCKS === "true" && id === "chat-nerys-01"
        ? "archive"
        : "none";
    },
    set(value) {
      const id = toValue(chatId);
      if (id) preferences.value = { ...preferences.value, [id]: value };
    },
  });
  const sceneSrc = computed(() => (choice.value === "none" ? undefined : artwork[choice.value]));
  return { choice, sceneSrc };
}
