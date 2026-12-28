import { ref, watch } from "vue";

// Prose widths in rem keep the reading measure proportional to the text size.
export type ChatWidth = "narrow" | "cozy" | "wide" | "full";

export const CHAT_WIDTHS: Record<ChatWidth, string> = {
  narrow: "29rem",
  cozy: "32rem",
  wide: "36rem",
  full: "42rem",
};

export const CHAT_WIDTH_ORDER: ChatWidth[] = ["narrow", "cozy", "wide", "full"];
const DEFAULT_CHAT_WIDTH: ChatWidth = "cozy";
const STORAGE_KEY = "chat-width";

const chatWidth = ref<ChatWidth>(DEFAULT_CHAT_WIDTH);
let initialized = false;

function init() {
  if (initialized) return;
  initialized = true;

  const stored = localStorage.getItem(STORAGE_KEY);
  if (stored && Object.hasOwn(CHAT_WIDTHS, stored)) chatWidth.value = stored as ChatWidth;

  watch(chatWidth, () => {
    localStorage.setItem(STORAGE_KEY, chatWidth.value);
  });
}

export function useChatWidth() {
  init();

  function setChatWidth(w: ChatWidth) {
    chatWidth.value = w;
  }

  return { chatWidth, setChatWidth };
}
