import { computed, nextTick, ref, useTemplateRef, watch, type Ref } from "vue";
import type { ChatPresentation } from "@/composables/useChatPresentation";
import type { ChatWidth } from "@/composables/useChatWidth";
import type { Message } from "@/types/chat";

interface ReadingViewportOptions {
  activeSessionId: Readonly<Ref<string>>;
  messages: Readonly<Ref<Message[]>>;
  focusLatest: Ref<boolean>;
  hasMore: Readonly<Ref<boolean>>;
  loadMore: () => Promise<void>;
  presentation: Readonly<Ref<ChatPresentation>>;
  illustrated: Readonly<Ref<boolean>>;
  chatWidth: Readonly<Ref<ChatWidth>>;
  sceneSrc: Readonly<Ref<string | undefined>>;
  zen: Readonly<Ref<boolean>>;
  showPinnedTales: Readonly<Ref<boolean>>;
}

export function useReadingViewport({
  activeSessionId,
  messages,
  focusLatest,
  hasMore,
  loadMore,
  presentation,
  illustrated,
  chatWidth,
  sceneSrc,
  zen,
  showPinnedTales,
}: ReadingViewportOptions) {
  const messageListRef = useTemplateRef<HTMLElement>("messageList");

  const historyOverride = ref(false);
  const recentExchange = computed(() => messages.value.slice(-2));
  const focusExchange = computed(() => focusLatest.value && !historyOverride.value);
  const visibleMessages = computed(() =>
    focusExchange.value ? recentExchange.value : messages.value,
  );
  const openingReplyId = computed(() =>
    hasMore.value ? undefined : messages.value.find((message) => message.role === "assistant")?.id,
  );

  function toggleHistory() {
    focusLatest.value = !focusExchange.value;
    historyOverride.value = false;
    if (focusLatest.value) scrollToBottom();
  }

  watch(activeSessionId, () => (historyOverride.value = false));
  const nearLatest = ref(true);

  function updateScrollState() {
    const list = messageListRef.value;
    if (list) nearLatest.value = list.scrollHeight - list.scrollTop - list.clientHeight < 96;
  }

  function visiblePassage(list: HTMLElement) {
    const top = list.getBoundingClientRect().top;
    return Array.from(list.querySelectorAll<HTMLElement>("[data-message-id]")).find(
      (passage) => passage.getBoundingClientRect().bottom > top,
    );
  }

  function preserveReadingPosition(list: HTMLElement) {
    const passage = visiblePassage(list);
    const top = passage?.getBoundingClientRect().top ?? 0;
    void nextTick(() => {
      if (passage?.isConnected && list === messageListRef.value) {
        list.scrollTop += passage.getBoundingClientRect().top - top;
      }
      updateScrollState();
    });
  }

  function scrollToBottom() {
    nextTick(() => {
      if (messageListRef.value) {
        messageListRef.value.scrollTop = messageListRef.value.scrollHeight;
        nearLatest.value = true;
      }
    });
  }

  watch(activeSessionId, () => (nearLatest.value = true));

  watch(
    [
      () => messages.value[0]?.id,
      () => messages.value.at(-1)?.id,
      () => messages.value.at(-1)?.content,
      presentation,
      illustrated,
      chatWidth,
      sceneSrc,
      zen,
      showPinnedTales,
    ],
    (
      [first, last, , mode, artworkOn, measure, art, focused, left],
      [
        previousFirst,
        previousLast,
        ,
        previousMode,
        previousArtworkOn,
        previousMeasure,
        previousArt,
        previousZen,
        previousLeft,
      ],
    ) => {
      const list = messageListRef.value;
      const layoutChanged =
        focused !== previousZen ||
        left !== previousLeft ||
        measure !== previousMeasure ||
        artworkOn !== previousArtworkOn;
      if (layoutChanged && nearLatest.value) scrollToBottom();
      else if (
        list &&
        (layoutChanged ||
          (first !== previousFirst && last === previousLast) ||
          mode !== previousMode ||
          art !== previousArt)
      ) {
        preserveReadingPosition(list);
      } else if (nearLatest.value) scrollToBottom();
    },
  );

  let jumpRevision = 0;
  async function jumpToPassage(id: string) {
    if (focusExchange.value) historyOverride.value = true;
    const revision = ++jumpRevision;
    nearLatest.value = false;
    while (
      revision === jumpRevision &&
      hasMore.value &&
      !messages.value.some((message) => message.id === id)
    ) {
      const first = messages.value[0]?.id;
      await loadMore();
      if (first === messages.value[0]?.id) break;
    }
    await nextTick();
    if (revision !== jumpRevision) return;
    const passage = Array.from(
      messageListRef.value?.querySelectorAll<HTMLElement>("[data-message-id]") ?? [],
    ).find((element) => element.dataset.messageId === id);
    if (!passage) return false;
    passage.scrollIntoView({ block: "start" });
    passage.tabIndex = -1;
    passage.focus({ preventScroll: true });
    updateScrollState();
    return true;
  }

  watch(activeSessionId, () => jumpRevision++);

  return {
    recentExchange,
    focusExchange,
    visibleMessages,
    openingReplyId,
    nearLatest,
    toggleHistory,
    updateScrollState,
    scrollToBottom,
    jumpToPassage,
  };
}
