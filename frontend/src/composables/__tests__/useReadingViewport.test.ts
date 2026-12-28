import { describe, expect, it, vi } from "vite-plus/test";
import { defineComponent, h, nextTick, ref } from "vue";
import { flushPromises, mount } from "@vue/test-utils";
import { useReadingViewport } from "@/composables/useReadingViewport";
import { deferred } from "@/test/helpers";
import type { ChatWidth } from "@/composables/useChatWidth";
import type { Message } from "@/types/chat";

const msg = (id: string, role: "user" | "assistant" = "assistant"): Message => ({
  id,
  chat_id: "c1",
  role,
  content: `Passage ${id}`,
  active_index: 0,
  is_bookmarked: false,
  created_at: "2026-01-01T00:00:00Z",
});

function setup(options: { hasMore?: boolean; loadMore?: () => Promise<void> } = {}) {
  const activeSessionId = ref("c1");
  const messages = ref<Message[]>([msg("m1", "user"), msg("m2", "assistant")]);
  const focusLatest = ref(false);
  const hasMore = ref(options.hasMore ?? false);
  const presentation = ref<"chronicle" | "dialogue">("chronicle");
  const illustrated = ref(false);
  const chatWidth = ref<ChatWidth>("cozy");
  const sceneSrc = ref<string | undefined>(undefined);
  const zen = ref(false);
  const showPinnedTales = ref(false);
  const loadMore = options.loadMore ?? vi.fn(async () => {});

  let api!: ReturnType<typeof useReadingViewport>;
  const wrapper = mount(
    defineComponent({
      setup() {
        api = useReadingViewport({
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
        });
        return () =>
          h(
            "div",
            { ref: "messageList", "data-passage-list": "" },
            api.visibleMessages.value.map((m) =>
              h("article", { key: m.id, "data-message-id": m.id }, m.content),
            ),
          );
      },
    }),
    { attachTo: document.body },
  );
  return {
    api,
    wrapper,
    activeSessionId,
    messages,
    focusLatest,
    hasMore,
    presentation,
    illustrated,
    chatWidth,
    zen,
    loadMore,
  };
}

describe("useReadingViewport", () => {
  it("stops paging when loadMore returns no earlier passages and cancels stale jumps", async () => {
    const loadMore = vi.fn(async () => {});
    const { api } = setup({ hasMore: true, loadMore });
    expect(await api.jumpToPassage("missing")).toBe(false);
    expect(loadMore).toHaveBeenCalledTimes(1);

    const gate = deferred<void>();
    const slowLoad = vi.fn(() => gate.promise);
    const second = setup({ hasMore: true, loadMore: slowLoad });
    const firstJump = second.api.jumpToPassage("old");
    const nextJump = second.api.jumpToPassage("m2");
    await nextTick();
    second.messages.value = [msg("old"), ...second.messages.value];
    gate.resolve();
    expect(await firstJump).toBeUndefined();
    expect(await nextJump).toBe(true);
  });

  it("preserves scroll position when prepending older passages while scrolled away", async () => {
    const { api, wrapper, messages, presentation } = setup();
    const list = wrapper.element as HTMLElement;
    Object.defineProperties(list, {
      scrollHeight: { value: 1000, configurable: true },
      clientHeight: { value: 400, configurable: true },
      scrollTop: { value: 100, writable: true, configurable: true },
    });
    api.updateScrollState();
    expect(api.nearLatest.value).toBe(false);

    const passageEl = wrapper.get('[data-message-id="m1"]').element as HTMLElement;
    vi.spyOn(list, "getBoundingClientRect").mockReturnValue({ top: 0, bottom: 400 } as DOMRect);
    vi.spyOn(passageEl, "getBoundingClientRect")
      .mockReturnValueOnce({ top: 20, bottom: 140 } as DOMRect)
      .mockReturnValueOnce({ top: 20, bottom: 140 } as DOMRect)
      .mockReturnValue({ top: 150, bottom: 270 } as DOMRect);

    messages.value = [msg("m0"), ...messages.value];
    await flushPromises();
    expect(list.scrollTop).toBe(230);

    presentation.value = "dialogue";
    await flushPromises();
    expect(api.openingReplyId.value).toBe("m0");
  });

  it("handles toggling focus history and resetting nearLatest on session switch", async () => {
    const { api, activeSessionId, focusLatest, messages, zen } = setup();
    messages.value = [msg("m1", "user"), msg("m2", "assistant"), msg("m3", "user")];
    api.toggleHistory();
    expect(focusLatest.value).toBe(true);
    expect(api.visibleMessages.value.map((m) => m.id)).toEqual(["m2", "m3"]);

    api.nearLatest.value = false;
    activeSessionId.value = "c2";
    await nextTick();
    expect(api.nearLatest.value).toBe(true);

    zen.value = true;
    await nextTick();
    expect(api.focusExchange.value).toBe(true);
  });
});
