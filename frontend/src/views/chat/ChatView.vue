<script setup lang="ts">
import { fallbackAvatarUrl } from "@/utils/avatar";
import { routeParam } from "@/utils/route";
import { ref, computed, inject, nextTick, onBeforeUnmount, watch } from "vue";
import { useElementBounding, useElementSize, useLocalStorage } from "@vueuse/core";
import { useChatPresentation } from "@/composables/useChatPresentation";
import { CHAT_WIDTHS, useChatWidth } from "@/composables/useChatWidth";
import { useSceneArtwork } from "@/composables/useSceneArtwork";
import SceneArtwork from "@/components/shared/SceneArtwork.vue";
import { useFontSize } from "@/composables/useFontSize";
import { useRouter, useRoute } from "vue-router";
import { useI18n } from "vue-i18n";
import { useChatSessions } from "@/composables/useChatSessions";
import { useChatMessages } from "@/composables/useChatMessages";
import { useAppToast } from "@/composables/useToast";
import { usePersonas } from "@/composables/usePersonas";
import { useSuggestionSettings } from "@/composables/useSuggestionSettings";
import ChatSessionList from "@/components/chat/ChatSessionList.vue";
import ChatHeader from "@/components/chat/ChatHeader.vue";
import SceneTools from "@/components/chat/SceneTools.vue";
import ChatDrawerCharacterTab from "@/components/chat/ChatDrawerCharacterTab.vue";
import { readingZenKey } from "@/composables/readingZen";
import MessageBubble from "@/components/chat/MessageBubble.vue";
import MoodChips from "@/components/chat/MoodChips.vue";
import ReplySuggestions from "@/components/chat/ReplySuggestions.vue";
import ParchmentInput from "@/components/chat/ParchmentInput.vue";
import type { MoodChip } from "@/types/chat";
import { useChapters, type ChapterUpdate } from "@/composables/useChapters";
import AmbienceControls from "@/components/chat/AmbienceControls.vue";
import { useAmbientSound } from "@/composables/useAmbientSound";
import SceneArt from "@/components/chat/SceneArt.vue";
import { useTaleBranches } from "@/composables/useTaleBranches";
import type { components } from "@/api/schema";
import BranchEditor from "@/components/chat/BranchEditor.vue";
import ChapterEditor from "@/components/chat/ChapterEditor.vue";
import SceneNotes from "@/components/chat/SceneNotes.vue";
import { listSavedPassages } from "@/composables/useBookmarks";
import { usePassageBookmarks } from "@/composables/usePassageBookmarks";
import type { Message } from "@/types/chat";
import NavigationDrawer from "@/components/shared/NavigationDrawer.vue";
import EmptyState from "@/components/shared/EmptyState.vue";

const { t } = useI18n();
const router = useRouter();
const route = useRoute();

const activeSessionId = ref(routeParam(route.params.chatId));
const {
  track: ambientTrack,
  volume: ambientVolume,
  muted: ambientMuted,
  playing: ambientPlaying,
  loading: ambientLoading,
  failed: ambientFailed,
  play: playAmbience,
  stop: stopAmbience,
} = useAmbientSound(() => activeSessionId.value);

const { choice: sceneArtwork, sceneSrc } = useSceneArtwork(activeSessionId);

// Wire to API via composables
const {
  chatSessions,
  loading: sessionsLoading,
  hasMore: hasMoreSessions,
  loadMore: loadMoreSessions,
  getChat,
  updateChat,
  deleteChat,
  applyProfile,
  generateTitle,
} = useChatSessions({ pageSize: 30 });

const zen = inject(readingZenKey, ref(false));
onBeforeUnmount(() => (zen.value = false));
const toolsOpen = ref(false);
const toolsSection = ref("story");
const header = ref<InstanceType<typeof ChatHeader> | null>(null);
const tales = ref<InstanceType<typeof NavigationDrawer> | null>(null);
const taleSearch = ref("");
const chaptersEditor = ref<InstanceType<typeof NavigationDrawer> | null>(null);
const chapterTarget = ref("");
const branchEditor = ref<InstanceType<typeof NavigationDrawer> | null>(null);
const branchAnchor = ref<Message>();
const branchAlternatives = ref<components["schemas"]["AlternativeResponse"][]>([]);
const { creating: creatingBranch, createBranch } = useTaleBranches();

const {
  chapters,
  error: chaptersError,
  saving: savingChapter,
  save: saveChapter,
} = useChapters(() => activeSessionId.value);
const chaptersById = computed(
  () => new Map(chapters.value.map((chapter) => [chapter.id, chapter])),
);
const lastRead = useLocalStorage<Record<string, number>>("tale-last-read", {});
const showRecap = ref(false);
watch(
  activeSessionId,
  (id) => {
    if (!id) return;
    const lastVisit = lastRead.value[id];
    const now = Date.now();
    showRecap.value = Number.isFinite(lastVisit) && now - lastVisit >= 86_400_000;
    lastRead.value = { ...lastRead.value, [id]: now };
  },
  { immediate: true },
);

const noteBookmarks = ref<Message[]>([]);
const { pending: bookmarkPending, setSaved } = usePassageBookmarks();
let notesRevision = 0;
const bookmarkRevision = ref(0);

const readingPane = ref<HTMLElement | null>(null);
const { width } = useElementSize(readingPane);
const { fontSize } = useFontSize();
const talesExpanded = useLocalStorage("chat-tales-expanded", true);
// Scale the rail breakpoints with the user’s text size to leave room for prose.
const canDockTales = computed(() => width.value >= 60 * fontSize.value);
const showPinnedTales = computed(
  () => !zen.value && talesExpanded.value && canDockTales.value && !!activeSession.value,
);
const readingColumn = ref<HTMLElement | null>(null);
const proseColumn = ref<HTMLElement | null>(null);
const { width: readingColumnWidth } = useElementSize(readingColumn);
const { width: proseWidth } = useElementSize(proseColumn);
const { bottom: toolsTop } = useElementBounding(() => header.value?.$el as HTMLElement | undefined);
// The 22rem overlay needs a clear gutter beside the centered prose and composer.
const toolsModeless = computed(
  () => proseWidth.value > 0 && readingColumnWidth.value - proseWidth.value >= 46 * fontSize.value,
);
const showTools = computed(() => toolsOpen.value && !zen.value);
const showCharacter = ref(false);
const showStoryTools = computed(() => showTools.value && toolsSection.value === "story");

function toggleTales() {
  if (canDockTales.value) talesExpanded.value = !talesExpanded.value;
  else tales.value?.open();
}

watch(canDockTales, (canDock) => {
  if (canDock) tales.value?.close();
});

const {
  messages,
  loading: messagesLoading,
  isGenerating,
  stop,
  suggesting,
  fetchSuggestions,
  hasMore,
  sendMessage,
  regenerate,
  error: generationError,
  loadMore,
  editMessage,
  getAlternativeCount,
  getCurrentAltIndex,
  handleSwipe,
  loadAlternatives,
} = useChatMessages(() => activeSessionId.value || null, { pageSize: 30 });

// Auto-select first session if none specified
watch(
  chatSessions,
  (sessions) => {
    if (!activeSessionId.value && sessions.length > 0) {
      activeSessionId.value = sessions[0].id;
      router.replace({ name: "chat", params: { chatId: sessions[0].id } });
    }
  },
  { immediate: true },
);

const activeSession = computed(() =>
  chatSessions.value.find((s) => s.id === activeSessionId.value),
);

watch([activeSessionId, sessionsLoading], async ([id, loading], _, onCleanup) => {
  if (!id || loading || activeSession.value) return;
  let cancelled = false;
  onCleanup(() => (cancelled = true));
  const session = await getChat(id);
  if (!cancelled && session && !activeSession.value) chatSessions.value.unshift(session);
});

const characterAvatar = computed(() => {
  const char = activeSession.value?.character;
  if (!char) return "";
  return char.avatar_thumbnail || char.avatar || fallbackAvatarUrl(char.name, 80);
});

const { replySuggestionsEnabled, autoGenerateTones } = useSuggestionSettings();

const showMoodChips = computed(() => {
  if (!replySuggestionsEnabled.value) return false;
  const last = messages.value[messages.value.length - 1];
  return last?.role === "assistant" && !isGenerating.value;
});

// A rejected/empty/filtered generation surfaces inline (with a retry) instead of
// a silent blank reply — shown only when idle and the tail is a dangling user
// turn (i.e. no reply landed).
const generationErrorMessage = computed(() => {
  if (isGenerating.value || !generationError.value) return null;
  const last = messages.value[messages.value.length - 1];
  return last?.role === "user" ? generationError.value.message : null;
});

function handleRetry() {
  regenerate();
}

function dismissGenerationError() {
  generationError.value = null;
}

const messageListRef = ref<HTMLElement | null>(null);
const { presentation, illustrated, focusLatest } = useChatPresentation();
const chronicle = computed(() => presentation.value === "chronicle");
const characterPortrait = computed(
  () =>
    activeSession.value?.character.avatar_large ||
    activeSession.value?.character.avatar ||
    activeSession.value?.character.avatar_thumbnail ||
    undefined,
);
const marginPortraitWidth = computed(() => {
  if (!proseWidth.value) return 0;
  const margin = (readingColumnWidth.value - proseWidth.value) / 2;
  const available = margin - 2.5 * fontSize.value;
  return available >= 8.5 * fontSize.value ? Math.min(available, 18 * fontSize.value) : 0;
});

const historyOverride = ref(false);
const recentExchange = computed(() => messages.value.slice(-2));
const focusExchange = computed(() => focusLatest.value && !historyOverride.value);
const visibleMessages = computed(() =>
  focusExchange.value ? recentExchange.value : messages.value,
);
const latestId = computed(() => messages.value.at(-1)?.id);
const openingReplyId = computed(() =>
  hasMore.value ? undefined : messages.value.find((message) => message.role === "assistant")?.id,
);

function toggleHistory() {
  focusLatest.value = !focusExchange.value;
  historyOverride.value = false;
  if (focusLatest.value) scrollToBottom();
}

watch(activeSessionId, () => (historyOverride.value = false));
const { chatWidth } = useChatWidth();
const fullReadingWidth = computed(() => chatWidth.value === "full");
const dialogueWithArt = computed(() => illustrated.value && !chronicle.value);
const wideIllustratedDialogue = computed(() => {
  if (!dialogueWithArt.value) return false;
  // A portrait takes 7.5rem plus bubble padding. Keep it compact if the
  // full-size image would crowd the chosen measure or make Full smaller than Wide.
  const prose = parseFloat(CHAT_WIDTHS[fullReadingWidth.value ? "wide" : chatWidth.value]);
  return readingColumnWidth.value >= (prose + 12.5) * fontSize.value;
});
const readingStyle = computed(() => {
  const prose = CHAT_WIDTHS[chatWidth.value];
  const bubblePadding = wideIllustratedDialogue.value ? 10 : 5.5;
  return {
    "--chat-max-width": prose,
    "--chat-surface-width":
      chronicle.value || fullReadingWidth.value ? prose : `calc(${prose} + ${bubblePadding}rem)`,
  };
});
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
    wideIllustratedDialogue,
    chatWidth,
    sceneSrc,
    zen,
    showPinnedTales,
  ],
  (
    [first, last, , mode, artworkOn, wideArt, measure, art, focused, left],
    [
      previousFirst,
      previousLast,
      ,
      previousMode,
      previousArtworkOn,
      previousWideArt,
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
      artworkOn !== previousArtworkOn ||
      wideArt !== previousWideArt;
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

// Auto-title (once) after the first exchange, when the chat has no title yet.
async function maybeGenerateTitle() {
  const session = activeSession.value;
  if (!session || (session.title || "").trim()) return;
  if (messages.value.length < 2) return;
  await generateTitle(session.id);
}

watch(isGenerating, (now, was) => {
  if (was && !now) void maybeGenerateTitle();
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

const inputRef = ref<InstanceType<typeof ParchmentInput> | null>(null);
const { personas } = usePersonas();
const activePersona = computed(() =>
  personas.value.find((item) => item.id === activeSession.value?.persona_id),
);
const personaName = computed(() => activePersona.value?.name);
const personaPortrait = computed(
  () =>
    activePersona.value?.avatar_large ||
    activePersona.value?.avatar ||
    activePersona.value?.avatar_thumbnail ||
    undefined,
);
const illustratedPlayerId = computed(
  () => recentExchange.value.findLast((msg) => msg.role === "user")?.id,
);
const drafts = new Map<string, string>();
const draftText = ref("");
const suggestionsOpen = ref(false);
const pendingSuggestion = ref("");
let suggestionRevision = 0;

const toast = useAppToast();

watch(
  [showStoryTools, activeSessionId, bookmarkRevision],
  async ([show, id], [wasShown, previousId]) => {
    const revision = ++notesRevision;
    if (show !== wasShown || id !== previousId) {
      noteBookmarks.value = [];
      showCharacter.value = false;
    }
    if (!show || !id) return;
    try {
      const bookmarks = await listSavedPassages(id);
      if (revision === notesRevision) noteBookmarks.value = bookmarks;
    } catch {
      if (revision === notesRevision) toast.error(t("chat.bookmarkFailed"));
    }
  },
);

function closeTools() {
  toolsOpen.value = false;
}

let jumpRevision = 0;
async function jumpToPassage(id: string) {
  closeTools();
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
  if (!passage) {
    toast.info(t("chat.passageMissing"));
    return;
  }
  passage.scrollIntoView({ block: "start" });
  passage.tabIndex = -1;
  passage.focus({ preventScroll: true });
  updateScrollState();
}

watch(activeSessionId, () => {
  jumpRevision++;
  toolsOpen.value = false;
  toolsSection.value = "story";
  chaptersEditor.value?.close();
  branchEditor.value?.close();
});
watch(
  [() => route.query.passage, messagesLoading, activeSession],
  ([id, loading, session], previous) => {
    if (
      typeof id === "string" &&
      !loading &&
      session &&
      (!previous || id !== previous[0] || previous[1] || session.id !== previous[2]?.id)
    ) {
      void jumpToPassage(id);
    }
  },
  { immediate: true },
);

async function updateChapter(update: ChapterUpdate) {
  try {
    if (await saveChapter(chapterTarget.value, update)) chaptersEditor.value?.close();
  } catch {
    toast.error(t("chat.chapterFailed"));
  }
}

async function openBranch(id: string) {
  const passage = messages.value.find((item) => item.id === id);
  if (!passage) return;
  branchAnchor.value = passage;
  branchAlternatives.value = [];
  branchEditor.value?.open();
  if (passage.role === "assistant") {
    const alternatives = await loadAlternatives(id);
    if (branchAnchor.value === passage) branchAlternatives.value = alternatives;
  }
}

async function submitBranch(body: components["schemas"]["ChatBranchCreate"]) {
  const sourceId = activeSessionId.value;
  try {
    const branch = await createBranch(sourceId, body);
    if (!branch) return;
    chatSessions.value.unshift(branch);
    if (activeSessionId.value !== sourceId) return;
    branchEditor.value?.close();
    selectSession(branch.id);
  } catch {
    toast.error(t("chat.branchFailed"));
  }
}

async function handlePassageAction(id: string, action: string) {
  if (action === "regen") {
    if (messages.value.at(-1)?.id === id) await regenerate();
  } else if (action === "copy") {
    const message = messages.value.find((item) => item.id === id);
    if (!message) return;
    try {
      await navigator.clipboard.writeText(message.content);
      toast.success(t("common.copied"));
    } catch {
      toast.error(t("chat.copyFailed"));
    }
  } else if (action === "branch") {
    await openBranch(id);
  } else if (action === "chapter") {
    chapterTarget.value = id;
    chaptersEditor.value?.open();
  } else if (action === "bookmark") {
    const message = messages.value.find((item) => item.id === id);
    if (!message) return;
    try {
      const saved = await setSaved(id, !message.is_bookmarked);
      const current = messages.value.find((item) => item.id === id);
      if (saved && current) {
        current.is_bookmarked = saved.is_bookmarked;
        bookmarkRevision.value++;
      }
    } catch {
      toast.error(t("chat.bookmarkFailed"));
    }
  } else if (action === "alternatives") {
    const session = activeSessionId.value;
    const items = await loadAlternatives(id);
    if (session === activeSessionId.value && items.length < 2) toast.info(t("chat.noAlternatives"));
  }
}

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

function handleSend(text: string) {
  clearSuggestions();
  sendMessage(text);
  scrollToBottom();
}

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

function selectSession(id: string) {
  tales.value?.close();
  activeSessionId.value = id;
  router.push({ name: "chat", params: { chatId: id } });
}

watch(
  () => route.params.chatId,
  (id) => {
    if (id && typeof id === "string") activeSessionId.value = id;
  },
);

// --- Chat Rename & Delete ---

async function handleRename(newTitle: string) {
  if (!activeSessionId.value) return;
  await updateChat(activeSessionId.value, { title: newTitle });
}

// Per-chat model override — snapshots the model onto this chat only; the
// profile it came from is left untouched (see backend `_set_model`).
async function handleChangeModel(modelId: string) {
  if (!activeSessionId.value) return;
  await updateChat(activeSessionId.value, { model_id: modelId });
}

// Per-chat task-model override — `null` clears it back to "same as chat model".
async function handleChangeTaskModel(modelId: string | null) {
  if (!activeSessionId.value) return;
  await updateChat(activeSessionId.value, { task_model_id: modelId });
}

// Per-chat persona — `null` clears it back to "none".
async function handleChangePersona(personaId: string | null) {
  if (!activeSessionId.value) return;
  await updateChat(activeSessionId.value, { persona_id: personaId });
}

async function handleApplyProfile(profileId: string) {
  if (!activeSessionId.value) return;
  await applyProfile(activeSessionId.value, profileId);
}

async function handleDeleteChat() {
  if (!activeSessionId.value) return;
  const deletedId = activeSessionId.value;
  await deleteChat(deletedId);
  // Navigate to first remaining session or empty state
  const remaining = chatSessions.value;
  if (remaining.length > 0) {
    activeSessionId.value = remaining[0].id;
    router.replace({ name: "chat", params: { chatId: remaining[0].id } });
  } else {
    activeSessionId.value = "";
    router.replace({ name: "chats" });
  }
}

// --- Message Editing ---

async function handleEditMessage(messageId: string, content: string) {
  await editMessage(messageId, content);
}
</script>

<template>
  <!-- Loading state -->
  <div
    v-if="sessionsLoading && chatSessions.length === 0"
    class="flex h-full flex-1 items-center justify-center"
  >
    <AppIcon name="i-lucide-loader-circle" class="size-6 animate-spin text-muted-foreground" />
  </div>

  <!-- Empty state -->
  <div
    v-else-if="chatSessions.length === 0"
    class="flex h-full flex-1 flex-col overflow-hidden p-8 lg:px-12"
  >
    <!-- Header -->
    <header class="shrink-0 animate-fade-in-up pb-4">
      <div>
        <h1 class="font-story text-2xl font-bold tracking-wide text-foreground">
          {{ $t("chat.activeTales") || "Active Tales" }}
        </h1>
        <p class="mt-1 text-sm text-muted-foreground">Your active roleplay chat sessions.</p>
      </div>
    </header>

    <!-- Empty Content -->
    <EmptyState
      icon="i-lucide-scroll-text"
      title="No Tales Begun"
      description="You haven't started any chat sessions yet. Head over to the Character Library, pick a companion, and begin your journey."
      action-label="Browse Characters"
      @action="router.push('/characters')"
    />
  </div>

  <!-- Normal chat view -->
  <div v-else ref="readingPane" class="flex h-full overflow-hidden">
    <aside
      v-if="showPinnedTales"
      class="flex w-68 shrink-0 flex-col border-e bg-base-100/50"
      :aria-label="t('chat.activeTales')"
    >
      <h2 class="border-b px-5 py-4 font-story text-2xl">{{ t("chat.activeTales") }}</h2>
      <ChatSessionList
        v-model:search="taleSearch"
        :sessions="chatSessions"
        :active-session-id="activeSessionId"
        :loading="sessionsLoading"
        :has-more="hasMoreSessions"
        @select="selectSession"
        @load-more="loadMoreSessions"
      />
    </aside>
    <NavigationDrawer ref="tales" :label="t('chat.activeTales')">
      <ChatSessionList
        v-model:search="taleSearch"
        :sessions="chatSessions"
        :active-session-id="activeSessionId"
        :loading="sessionsLoading"
        :has-more="hasMoreSessions"
        @select="selectSession"
        @load-more="loadMoreSessions"
      />
    </NavigationDrawer>

    <div
      v-if="activeSession"
      ref="readingColumn"
      class="relative isolate flex min-w-0 flex-1 flex-col overflow-hidden bg-base-100/25"
      :style="readingStyle"
    >
      <ChatHeader
        ref="header"
        v-model:presentation="presentation"
        v-model:illustrated="illustrated"
        :focus-exchange="focusExchange"
        :character-name="activeSession.character.name"
        :session-title="activeSession.title || t('chat.untitled')"
        :persona-name="personaName"
        :zen="zen"
        :tales-expanded="showPinnedTales"
        :tales-dockable="canDockTales"
        :tools-expanded="showTools"
        :tools-modeless="toolsModeless"
        @toggle-tales="toggleTales"
        @toggle-history="toggleHistory"
        @toggle-tools="toolsOpen = !toolsOpen"
        @toggle-zen="zen = !zen"
      />

      <NavigationDrawer
        ref="chaptersEditor"
        end
        :label="t('chat.chapters')"
        @close="chapterTarget = ''"
      >
        <ChapterEditor
          v-if="chapterTarget"
          :key="chapterTarget"
          :chapter="chaptersById.get(chapterTarget)"
          :saving="savingChapter"
          @save="updateChapter"
        />
      </NavigationDrawer>

      <NavigationDrawer
        ref="branchEditor"
        end
        :label="t('chat.branchFromHere')"
        @close="branchAnchor = undefined"
      >
        <BranchEditor
          v-if="branchAnchor"
          :key="branchAnchor.id"
          :source-title="activeSession.title || t('chat.untitled')"
          :passage="branchAnchor"
          :alternatives="branchAlternatives"
          :creating="creatingBranch"
          @create="submitBranch"
        />
      </NavigationDrawer>

      <div
        v-if="activeSession.branch_from_message_id"
        class="flex shrink-0 flex-wrap justify-between gap-2 border-b px-3 py-2 text-xs"
      >
        <span
          >{{ t("chat.branchTimeline") }} · {{ activeSession.title || t("chat.untitled") }}</span
        >
        <RouterLink
          v-if="activeSession.parent_chat_id"
          :to="{
            name: 'chat',
            params: { chatId: activeSession.parent_chat_id },
            query: { passage: activeSession.branch_from_message_id },
          }"
          class="text-primary hover:underline"
          >{{ t("chat.sourceTimeline") }}</RouterLink
        >
      </div>

      <section v-if="showRecap && activeSession.preview" class="border-b bg-base-200 px-4 py-2">
        <div class="mx-auto flex max-w-(--chat-max-width,32rem) items-start gap-2">
          <details class="min-w-0 flex-1">
            <summary class="min-h-11 py-2 font-story text-lg">{{ t("chat.previously") }}</summary>
            <p class="max-h-[25dvh] overflow-y-auto pb-2 font-chat text-story wrap-anywhere">
              {{ activeSession.preview }}
            </p>
          </details>
          <button class="btn btn-ghost min-h-11" @click="showRecap = false">
            {{ t("chat.skipRecap") }}
          </button>
        </div>
      </section>

      <SceneArt
        v-if="illustrated"
        :artwork="sceneSrc"
        :character-portrait="chronicle ? characterPortrait : undefined"
        :character-name="activeSession.character.name"
        :player-portrait="chronicle ? personaPortrait : undefined"
        :player-name="personaName || t('chat.you')"
        :portrait-width="chronicle ? marginPortraitWidth : 0"
      />

      <!-- Message List -->
      <div
        ref="messageListRef"
        data-passage-list
        class="flex-1 overflow-y-auto px-3 py-6 [overflow-anchor:none] sm:px-5"
        @scroll.passive="updateScrollState"
      >
        <div
          ref="proseColumn"
          class="mx-auto max-w-(--chat-max-width,32rem) space-y-5"
          :class="{ 'sm:max-w-(--chat-surface-width)': !chronicle }"
        >
          <!-- Load More -->
          <div v-if="hasMore && !focusExchange" class="flex justify-center py-2">
            <button
              class="text-xs text-muted-foreground transition-colors hover:text-primary"
              @click="loadMore"
            >
              {{ $t("chat.loadEarlier") }}
            </button>
          </div>

          <header
            v-if="!focusExchange && !hasMore && !messagesLoading"
            class="overflow-hidden rounded-lg border-b"
          >
            <SceneArtwork v-if="sceneSrc && !illustrated" :src="sceneSrc" />
            <p class="px-4 py-3 text-center text-xs text-muted-foreground">
              {{ $t("chat.sessionBegan") }} ·
              {{ new Date(activeSession.created_at).toLocaleDateString() }}
            </p>
          </header>

          <!-- Loading messages -->
          <div v-if="messagesLoading && messages.length === 0" class="flex justify-center py-8">
            <AppIcon
              name="i-lucide-loader-circle"
              class="size-6 animate-spin text-muted-foreground"
            />
          </div>

          <!-- Messages -->
          <template v-for="msg in visibleMessages" :key="msg.id">
            <div
              v-if="chaptersById.has(msg.id)"
              class="border-y border-primary/20 py-7 text-center"
            >
              <span aria-hidden="true" class="text-primary">✦</span>
              <h2 class="font-story text-3xl wrap-anywhere">
                {{ chaptersById.get(msg.id)?.chapter_title }}
              </h2>
              <p
                v-if="
                  chaptersById.get(msg.id)?.chapter_location ||
                  chaptersById.get(msg.id)?.chapter_time
                "
                class="mt-1 text-sm text-muted-foreground"
              >
                {{
                  [
                    chaptersById.get(msg.id)?.chapter_location,
                    chaptersById.get(msg.id)?.chapter_time,
                  ]
                    .filter(Boolean)
                    .join(" · ")
                }}
              </p>
            </div>
            <MessageBubble
              :message="msg"
              :chronicle="chronicle"
              :wide-portrait="wideIllustratedDialogue"
              :turn-portrait="
                dialogueWithArt
                  ? msg.role === 'assistant'
                    ? characterPortrait
                    : msg.role === 'user'
                      ? personaPortrait
                      : undefined
                  : undefined
              "
              :player-name="
                dialogueWithArt && msg.id === illustratedPlayerId ? personaName : undefined
              "
              :editorial="chronicle"
              :opening-reply="msg.id === openingReplyId"
              :current="msg.id === latestId"
              :can-chapter="!isGenerating"
              :can-branch="!isGenerating"
              :has-chapter="chaptersById.has(msg.id)"
              :can-bookmark="!isGenerating"
              :bookmark-pending="bookmarkPending.has(msg.id)"
              :can-regenerate="!isGenerating && msg.id === latestId && msg.role === 'assistant'"
              :character-name="msg.role === 'assistant' ? activeSession.character.name : undefined"
              :character-avatar="msg.role === 'assistant' ? characterAvatar : undefined"
              :alternative-count="getAlternativeCount(msg.id)"
              :current-alt-index="getCurrentAltIndex(msg.id)"
              :streaming="isGenerating && msg.id === latestId && msg.role === 'assistant'"
              @edit="handleEditMessage"
              @swipe="handleSwipe"
              @action="handlePassageAction"
            />
          </template>

          <!-- Generation failure (rejection / empty / content-filtered): surface
               inline with a retry instead of a silent blank reply. -->
          <div
            v-if="generationErrorMessage"
            class="mx-auto flex w-full max-w-2xl items-start gap-3 rounded-xl border border-error/40 bg-error/10 px-4 py-3"
          >
            <AppIcon name="i-lucide-triangle-alert" class="mt-0.5 size-4 shrink-0 text-error" />
            <div class="min-w-0 flex-1">
              <p class="text-sm text-foreground">{{ generationErrorMessage }}</p>
              <div class="mt-2 flex items-center gap-3">
                <button
                  class="flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-content transition-colors hover:bg-primary/90"
                  @click="handleRetry"
                >
                  <AppIcon name="i-lucide-rotate-ccw" class="size-3.5" />
                  {{ $t("chat.error.retry") }}
                </button>
                <button
                  class="text-xs text-muted-foreground transition-colors hover:text-foreground"
                  @click="dismissGenerationError"
                >
                  {{ $t("chat.error.dismiss") }}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <button v-if="!nearLatest" class="btn btn-ghost self-center" @click="scrollToBottom">
        {{ t("chat.latest") }}
      </button>
      <div
        v-if="ambientPlaying || ambientLoading"
        class="mx-auto flex w-full max-w-(--chat-max-width,32rem) flex-wrap items-center gap-1 px-3 text-xs text-muted-foreground"
      >
        <span>{{ t(`chat.ambience.${ambientTrack}`) }}</span>
        <button
          class="btn btn-ghost min-h-11"
          :aria-pressed="ambientMuted"
          @click="ambientMuted = !ambientMuted"
        >
          {{ t(ambientMuted ? "chat.ambience.unmute" : "chat.ambience.mute") }}
        </button>
        <button class="btn btn-ghost min-h-11" @click="stopAmbience">
          {{ t("chat.ambience.stop") }}
        </button>
      </div>
      <!-- Input -->
      <ParchmentInput
        ref="inputRef"
        v-model="draftText"
        :persona-name="personaName"
        :generating="isGenerating"
        @send="handleSend"
        @stop="stop"
      >
        <template #tools>
          <button
            v-if="showMoodChips"
            class="btn btn-ghost min-h-11"
            :aria-expanded="suggestionsOpen"
            aria-controls="reply-suggestions"
            @click="toggleSuggestions"
          >
            {{ t("chat.suggest.button") }}
          </button>
        </template>
        <template #suggestions>
          <div
            v-if="showMoodChips"
            v-show="suggestionsOpen"
            id="reply-suggestions"
            class="max-h-[min(12rem,25dvh)] overflow-y-auto border-t py-2"
          >
            <div v-if="pendingSuggestion" class="flex flex-col gap-2">
              <p class="font-chat text-story wrap-anywhere">{{ pendingSuggestion }}</p>
              <div class="flex flex-wrap gap-2">
                <button
                  class="btn btn-ghost"
                  @click="acceptSuggestion(draftText.trimEnd() + '\n\n' + pendingSuggestion)"
                >
                  {{ t("chat.insertSuggestion") }}
                </button>
                <button class="btn btn-ghost" @click="acceptSuggestion(pendingSuggestion)">
                  {{ t("chat.replaceDraft") }}
                </button>
                <button class="btn btn-ghost" @click="pendingSuggestion = ''">
                  {{ t("common.cancel") }}
                </button>
              </div>
            </div>

            <template v-else-if="replySuggestions.length">
              <ReplySuggestions
                :items="replySuggestions"
                :disabled="isGenerating"
                @select="offerSuggestion"
              />
              <button
                class="text-3xs text-muted-foreground transition-colors hover:text-primary"
                @click="replySuggestions = []"
              >
                {{ $t("chat.suggest.back") }}
              </button>
            </template>

            <template v-else>
              <MoodChips :chips="toneChips" :disabled="suggesting" @select="handleToneSelect" />
              <div class="flex items-center gap-4">
                <button
                  :disabled="suggesting"
                  class="flex items-center gap-1.5 text-2xs font-medium text-muted-foreground transition-colors hover:text-primary disabled:opacity-50"
                  @click="loadSuggestions"
                >
                  <AppIcon
                    :name="suggesting ? 'i-lucide-loader-circle' : 'i-lucide-sparkles'"
                    class="size-3.5"
                    :class="{ 'animate-spin': suggesting }"
                  />
                  {{ suggesting ? $t("chat.suggest.loading") : $t("chat.getSuggestions") }}
                </button>
                <button
                  v-if="!autoGenerateTones || !sceneTones.length"
                  :disabled="suggesting"
                  class="flex items-center gap-1.5 text-2xs font-medium text-muted-foreground transition-colors hover:text-primary disabled:opacity-50"
                  @click="loadTones"
                >
                  <AppIcon name="i-lucide-drama" class="size-3.5" />
                  {{ $t("chat.suggest.tones") }}
                </button>
              </div>
            </template>
          </div>
        </template>
      </ParchmentInput>
    </div>

    <!-- No session selected -->
    <div v-else class="flex flex-1 items-center justify-center">
      <button class="btn" @click="tales?.open()">{{ $t("chat.selectTale") }}</button>
    </div>

    <SceneTools
      v-if="activeSession"
      :key="activeSession.id"
      v-model:section="toolsSection"
      :show="showTools"
      :modeless="toolsModeless"
      :top="toolsTop"
      :character-id="activeSession.character.id"
      :chat-id="activeSession.id"
      :session-title="activeSession.title || $t('chat.untitled')"
      :current-model-id="activeSession.model.id"
      :current-model-name="activeSession.model.name"
      :current-task-model-id="activeSession.task_model_id"
      :current-profile-name="activeSession.last_profile_name"
      :current-persona-id="activeSession.persona_id"
      @close="closeTools"
      @rename="handleRename"
      @delete="handleDeleteChat"
      @apply-profile="handleApplyProfile"
      @change-model="handleChangeModel"
      @change-task-model="handleChangeTaskModel"
      @change-persona="handleChangePersona"
    >
      <template #story>
        <SceneNotes
          :key="activeSession.id"
          :chat-id="activeSession.id"
          :character-id="activeSession.character.id"
          :character-name="activeSession.character.name"
          :persona-name="personaName"
          :bookmarks="noteBookmarks"
          @jump="jumpToPassage"
          @navigate="closeTools"
        >
          <template #character>
            <details
              class="rounded-lg border"
              @toggle="showCharacter = ($event.target as HTMLDetailsElement).open"
            >
              <summary class="min-h-11 cursor-pointer px-3 py-2">
                {{ t("chat.drawer.tabs.character") }}
              </summary>
              <ChatDrawerCharacterTab
                v-if="showCharacter"
                :character-id="activeSession.character.id"
              />
            </details>
          </template>
          <template #ambience>
            <AmbienceControls
              v-model:track="ambientTrack"
              v-model:volume="ambientVolume"
              v-model:muted="ambientMuted"
              :playing="ambientPlaying"
              :loading="ambientLoading"
              :failed="ambientFailed"
              @play="playAmbience"
              @stop="stopAmbience"
            />
          </template>
          <template #chapters>
            <section v-if="chapters.length || chaptersError">
              <h3 class="font-story text-xl">{{ t("chat.chapters") }}</h3>
              <p v-if="chaptersError" role="alert">{{ t("chat.chapterFailed") }}</p>
              <ol>
                <li v-for="chapter in chapters" :key="chapter.id">
                  <button
                    class="btn btn-ghost min-h-11 text-start"
                    @click="jumpToPassage(chapter.id)"
                  >
                    {{ chapter.chapter_title }}
                  </button>
                </li>
              </ol>
            </section>
          </template>
        </SceneNotes>
      </template>
      <template #setup>
        <label class="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2 text-sm">
          {{ t("chat.sceneArt") }}
          <select v-model="sceneArtwork" class="select select-sm w-auto">
            <option value="none">{{ t("chat.noSceneArt") }}</option>
            <option value="archive">{{ t("chat.sceneArchive") }}</option>
          </select>
        </label>
      </template>
    </SceneTools>
  </div>
</template>
