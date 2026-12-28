import { computed } from "vue";
import { useLocalStorage } from "@vueuse/core";

export const CHAT_PRESENTATIONS = ["chronicle", "dialogue"] as const;
export type ChatPresentation = (typeof CHAT_PRESENTATIONS)[number];

export function useChatPresentation() {
  const storedStyle = useLocalStorage<string>("chat-presentation", "chronicle");
  const illustrated = useLocalStorage("chat-scene-art", false);
  const focusLatest = useLocalStorage("chat-focus-exchange", false);

  if (storedStyle.value === "cinematic") {
    illustrated.value = true;
    focusLatest.value = true;
    storedStyle.value = "chronicle";
  }

  const presentation = computed<ChatPresentation>({
    get: () => (storedStyle.value === "dialogue" ? "dialogue" : "chronicle"),
    set: (style) => (storedStyle.value = style),
  });

  return { presentation, illustrated, focusLatest };
}
