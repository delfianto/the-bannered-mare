import { computed, ref, watch, type Ref } from "vue";
import { useI18n } from "vue-i18n";
import { useAppToast } from "@/composables/useToast";
import { useSuggestionSettings } from "@/composables/useSuggestionSettings";
import type { Message, MoodChip } from "@/types/chat";
import type { useChatMessages } from "@/composables/useChatMessages";

export function useChatComposer({
  activeSessionId,
  messages,
  isGenerating,
  suggesting,
  fetchSuggestions,
}: {
  activeSessionId: Readonly<Ref<string>>;
  messages: Readonly<Ref<Message[]>>;
  isGenerating: Readonly<Ref<boolean>>;
  suggesting: Readonly<Ref<boolean>>;
  fetchSuggestions: ReturnType<typeof useChatMessages>["fetchSuggestions"];
}) {
  const { t } = useI18n();
  const toast = useAppToast();

  const { replySuggestionsEnabled, autoGenerateTones } = useSuggestionSettings();

  const showMoodChips = computed(() => {
    if (!replySuggestionsEnabled.value) return false;
    const last = messages.value[messages.value.length - 1];
    return last?.role === "assistant" && !isGenerating.value;
  });

  // Tone options for #2 (impersonation): clicking drafts the user's next line in
  // their voice, steered by this tone, into the composer for editing.
  const MOOD_CHIPS: MoodChip[] = [
    { id: "mood-1", label: t("chat.moods.boldly") },
    { id: "mood-2", label: t("chat.moods.caution") },
    { id: "mood-3", label: t("chat.moods.whisper") },
    { id: "mood-4", label: t("chat.moods.defiantly") },
    { id: "mood-5", label: t("chat.moods.tenderly") },
  ];

  const inputRef = ref<{ focus: () => void } | null>(null);
  const drafts = new Map<string, string>();
  const draftText = ref("");
  const suggestionsOpen = ref(false);
  const pendingSuggestion = ref("");
  let suggestionRevision = 0;

  // Keep suggestions local to the current exchange.
  const replySuggestions = ref<string[]>([]);

  // Tone chips: evergreen defaults by default, replaced by scene-specific tones
  // when the user asks for them (kept empty until then to stay instant + free).
  const sceneTones = ref<string[]>([]);
  const toneChips = computed<MoodChip[]>(() =>
    sceneTones.value.length
      ? sceneTones.value.map((tone, i) => ({ id: `tone-${i}`, label: tone }))
      : MOOD_CHIPS,
  );

  function clearSuggestions() {
    suggestionRevision++;
    suggestionsOpen.value = false;
    pendingSuggestion.value = "";
    replySuggestions.value = [];
    sceneTones.value = [];
  }

  watch(
    activeSessionId,
    (id, previous) => {
      if (draftText.value) drafts.set(previous, draftText.value);
      else drafts.delete(previous);
      draftText.value = drafts.get(id) ?? "";
      clearSuggestions();
    },
    { flush: "sync" },
  );

  watch(isGenerating, (generating) => {
    if (generating) clearSuggestions();
  });

  watch(replySuggestionsEnabled, (enabled) => {
    if (!enabled) clearSuggestions();
  });

  // #1 — fetch reply candidates (drafted on the main model for quality) as cards.
  async function loadSuggestions() {
    const revision = suggestionRevision;
    const items = await fetchSuggestions({ mode: "reply", count: 3 });
    if (revision !== suggestionRevision || isGenerating.value) return;
    if (items.length) replySuggestions.value = items;
    else toast.error(t("chat.suggest.error"));
  }

  // Scene-aware tone labels (cheap task model) — replaces the default chips.
  async function loadTones() {
    const revision = suggestionRevision;
    const items = await fetchSuggestions({ mode: "tones", count: 5 });
    if (revision !== suggestionRevision || isGenerating.value) return;
    if (items.length) sceneTones.value = items;
    else toast.error(t("chat.suggest.error"));
  }

  // Auto-generate scene tones (when enabled) as each assistant reply settles, so
  // the chips reflect the moment instead of showing static defaults until clicked.
  watch(showMoodChips, (show) => {
    if (
      show &&
      replySuggestionsEnabled.value &&
      autoGenerateTones.value &&
      !sceneTones.value.length &&
      !suggesting.value
    ) {
      void loadTones();
    }
  });

  // #2 — draft the user's next line in the chosen tone into the composer.
  async function handleToneSelect(chip: MoodChip) {
    const revision = suggestionRevision;
    const [draft] = await fetchSuggestions({ mode: "impersonate", tone: chip.label });
    if (revision !== suggestionRevision || isGenerating.value) return;
    if (draft) offerSuggestion(draft);
    else toast.error(t("chat.suggest.error"));
  }

  function acceptSuggestion(text: string) {
    draftText.value = text;
    pendingSuggestion.value = "";
    suggestionsOpen.value = false;
    inputRef.value?.focus();
  }

  function offerSuggestion(text: string) {
    if (draftText.value.trim()) pendingSuggestion.value = text;
    else acceptSuggestion(text);
  }

  function toggleSuggestions() {
    suggestionsOpen.value = !suggestionsOpen.value;
    if (!suggestionsOpen.value) pendingSuggestion.value = "";
  }

  return {
    inputRef,
    draftText,
    showMoodChips,
    suggestionsOpen,
    pendingSuggestion,
    replySuggestions,
    toneChips,
    sceneTones,
    autoGenerateTones,
    toggleSuggestions,
    loadSuggestions,
    loadTones,
    handleToneSelect,
    acceptSuggestion,
    offerSuggestion,
    clearSuggestions,
  };
}
