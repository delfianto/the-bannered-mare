import { afterEach, beforeEach, describe, expect, it, vi } from "vite-plus/test";
import { nextTick, ref } from "vue";
import { flushPromises } from "@vue/test-utils";
import { useChatComposer } from "@/composables/useChatComposer";
import { useSuggestionSettings } from "@/composables/useSuggestionSettings";
import { useToastState } from "@/composables/useToast";
import { deferred, mountComposable } from "@/test/helpers";
import i18n from "@/i18n";
import type { Message } from "@/types/chat";

const t = (key: string) => i18n.global.t(key);

const assistantMsg = (id = "a1", content = "Welcome."): Message => ({
  id,
  chat_id: "c1",
  role: "assistant",
  content,
  active_index: 0,
  is_bookmarked: false,
  created_at: "2026-10-23T00:00:00Z",
});

const userMsg = (id = "u1", content = "Hello."): Message => ({
  id,
  chat_id: "c1",
  role: "user",
  content,
  active_index: 0,
  is_bookmarked: false,
  created_at: "2026-10-23T00:00:01Z",
});

function setup(
  fetchSuggestions = vi.fn<(...args: unknown[]) => Promise<string[]>>().mockResolvedValue([]),
) {
  const activeSessionId = ref("c1");
  const messages = ref<Message[]>([assistantMsg()]);
  const isGenerating = ref(false);
  const suggesting = ref(false);
  const host = mountComposable(() =>
    useChatComposer({
      activeSessionId,
      messages,
      isGenerating,
      suggesting,
      fetchSuggestions,
    }),
  );
  return { ...host, activeSessionId, messages, isGenerating, suggesting, fetchSuggestions };
}

beforeEach(() => {
  const settings = useSuggestionSettings();
  settings.replySuggestionsEnabled.value = true;
  settings.autoGenerateTones.value = false;
  useToastState().value = [];
});

afterEach(() => {
  useToastState().value = [];
});

describe("useChatComposer", () => {
  it("preserves non-empty drafts per session and forgets cleared ones", async () => {
    const { api, activeSessionId } = setup();
    api.draftText.value = "Draft for tale one";
    api.suggestionsOpen.value = true;
    api.pendingSuggestion.value = "Pending";
    api.replySuggestions.value = ["Option A"];
    api.sceneTones.value = ["Calm"];

    activeSessionId.value = "c2";
    await nextTick();
    expect(api.draftText.value).toBe("");
    expect(api.suggestionsOpen.value).toBe(false);
    expect(api.pendingSuggestion.value).toBe("");
    expect(api.replySuggestions.value).toEqual([]);
    expect(api.sceneTones.value).toEqual([]);

    api.draftText.value = "Draft for tale two";
    activeSessionId.value = "c1";
    await nextTick();
    expect(api.draftText.value).toBe("Draft for tale one");

    api.draftText.value = "";
    activeSessionId.value = "c2";
    await nextTick();
    expect(api.draftText.value).toBe("Draft for tale two");

    activeSessionId.value = "c1";
    await nextTick();
    expect(api.draftText.value).toBe("");
  });

  it("clears suggestions when generation starts or reply suggestions are disabled", async () => {
    const { api, isGenerating } = setup();
    api.suggestionsOpen.value = true;
    api.replySuggestions.value = ["A reply"];
    api.pendingSuggestion.value = "A draft";
    api.sceneTones.value = ["Warm"];

    isGenerating.value = true;
    await nextTick();
    expect(api.showMoodChips.value).toBe(false);
    expect(api.suggestionsOpen.value).toBe(false);
    expect(api.replySuggestions.value).toEqual([]);
    expect(api.pendingSuggestion.value).toBe("");
    expect(api.sceneTones.value).toEqual([]);

    isGenerating.value = false;
    await nextTick();
    api.suggestionsOpen.value = true;
    api.replySuggestions.value = ["Another"];
    useSuggestionSettings().replySuggestionsEnabled.value = false;
    await nextTick();
    expect(api.showMoodChips.value).toBe(false);
    expect(api.suggestionsOpen.value).toBe(false);
    expect(api.replySuggestions.value).toEqual([]);
  });

  it("auto-generates scene tones once when enabled and idle after an assistant reply", async () => {
    const fetchSuggestions = vi.fn().mockResolvedValue(["Wry", "Solemn"]);
    const settings = useSuggestionSettings();
    settings.autoGenerateTones.value = true;

    const { api, messages, isGenerating, suggesting } = setup(fetchSuggestions);
    messages.value = [userMsg()];
    await nextTick();
    expect(fetchSuggestions).not.toHaveBeenCalled();

    // Settling while a suggestion call is already in flight must not double-fetch.
    suggesting.value = true;
    messages.value = [userMsg(), assistantMsg("a2")];
    await nextTick();
    expect(fetchSuggestions).not.toHaveBeenCalled();

    suggesting.value = false;
    isGenerating.value = true;
    await nextTick();
    isGenerating.value = false;
    await flushPromises();
    expect(fetchSuggestions).toHaveBeenCalledTimes(1);
    expect(fetchSuggestions).toHaveBeenCalledWith({ mode: "tones", count: 5 });
    expect(api.toneChips.value.map((chip) => chip.label)).toEqual(["Wry", "Solemn"]);

    // Subsequent message changes while sceneTones are already loaded skip refetching.
    messages.value = [userMsg("u2")];
    await nextTick();
    messages.value = [assistantMsg("a3")];
    await flushPromises();
    expect(fetchSuggestions).toHaveBeenCalledTimes(1);

    // After a new generation clears sceneTones, settling fetches fresh tones.
    isGenerating.value = true;
    await nextTick();
    isGenerating.value = false;
    await flushPromises();
    expect(fetchSuggestions).toHaveBeenCalledTimes(2);
  });

  it("ignores stale suggestions, tones, and impersonations after clearing or generating", async () => {
    const reply = deferred<string[]>();
    const tones = deferred<string[]>();
    const draft = deferred<string[]>();
    const fetchSuggestions = vi
      .fn()
      .mockReturnValueOnce(reply.promise)
      .mockReturnValueOnce(tones.promise)
      .mockReturnValueOnce(draft.promise);
    const { api, isGenerating } = setup(fetchSuggestions);

    const pReply = api.loadSuggestions();
    api.clearSuggestions();
    reply.resolve(["Late reply"]);
    await pReply;
    expect(api.replySuggestions.value).toEqual([]);
    expect(useToastState().value).toEqual([]);

    const pTones = api.loadTones();
    isGenerating.value = true;
    await nextTick();
    tones.resolve(["Late tone"]);
    await pTones;
    expect(api.sceneTones.value).toEqual([]);
    expect(useToastState().value).toEqual([]);

    isGenerating.value = false;
    await nextTick();
    const pDraft = api.handleToneSelect({ id: "t1", label: "Wry" });
    isGenerating.value = true;
    await nextTick();
    draft.resolve(["Late line"]);
    await pDraft;
    expect(api.draftText.value).toBe("");
    expect(api.pendingSuggestion.value).toBe("");
  });

  it("accepts a suggestion immediately when empty, holds it when a draft exists, and focuses input", async () => {
    const focus = vi.fn();
    const { api } = setup();
    api.inputRef.value = { focus };
    api.suggestionsOpen.value = true;

    api.offerSuggestion("First line");
    expect(api.draftText.value).toBe("First line");
    expect(api.pendingSuggestion.value).toBe("");
    expect(api.suggestionsOpen.value).toBe(false);
    expect(focus).toHaveBeenCalledTimes(1);

    api.suggestionsOpen.value = true;
    api.offerSuggestion("Second line");
    expect(api.draftText.value).toBe("First line");
    expect(api.pendingSuggestion.value).toBe("Second line");

    api.toggleSuggestions();
    expect(api.suggestionsOpen.value).toBe(false);
    expect(api.pendingSuggestion.value).toBe("");
  });

  it("toasts an error when suggestion endpoints return empty lists", async () => {
    const fetchSuggestions = vi.fn().mockResolvedValue([]);
    const { api } = setup(fetchSuggestions);

    await api.loadSuggestions();
    await api.loadTones();
    await api.handleToneSelect({ id: "mood-1", label: "Boldly" });

    expect(useToastState().value.map((toast) => toast.title)).toEqual([
      t("chat.suggest.error"),
      t("chat.suggest.error"),
      t("chat.suggest.error"),
    ]);
  });
});
