import { useLocalStorage } from "@vueuse/core";

export const CHAT_PRESENTATIONS = ["chronicle", "dialogue", "cinematic"] as const;
export type ChatPresentation = (typeof CHAT_PRESENTATIONS)[number];

export function useChatPresentation() {
  return useLocalStorage<ChatPresentation>("chat-presentation", "chronicle", {
    serializer: {
      read: (stored) => CHAT_PRESENTATIONS.find((style) => style === stored) ?? "chronicle",
      write: (style) => style,
    },
  });
}
