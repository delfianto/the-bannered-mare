import { ref, watch } from "vue";

// Cozy and Wide scale with text size. Full fills the available conversation pane.
export type ChatWidth = "cozy" | "wide" | "full";

export const CHAT_WIDTHS: Record<ChatWidth, string> = {
  cozy: "32rem",
  wide: "40rem",
  full: "100%",
};

export const CHAT_WIDTH_ORDER: ChatWidth[] = ["cozy", "wide", "full"];
const DEFAULT_CHAT_WIDTH: ChatWidth = "cozy";
const STORAGE_KEY = "chat-width";

const chatWidth = ref<ChatWidth>(DEFAULT_CHAT_WIDTH);
let initialized = false;

function init() {
  if (initialized) return;
  initialized = true;

  const stored = localStorage.getItem(STORAGE_KEY);
  if (stored === "narrow") {
    localStorage.setItem(STORAGE_KEY, DEFAULT_CHAT_WIDTH);
  } else if (stored && Object.hasOwn(CHAT_WIDTHS, stored)) {
    chatWidth.value = stored as ChatWidth;
  }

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
