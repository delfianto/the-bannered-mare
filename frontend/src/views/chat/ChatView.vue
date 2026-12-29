<script setup lang="ts">
import { DEFAULT_PERSONA_PORTRAIT } from "@/utils/avatar";
import { routeParam } from "@/utils/route";
import { ref, computed, inject, onBeforeUnmount, watch } from "vue";
import { useElementBounding, useElementSize, useLocalStorage } from "@vueuse/core";
import { useChatPresentation } from "@/composables/useChatPresentation";
import { CHAT_WIDTHS, useChatWidth } from "@/composables/useChatWidth";
import { useSceneArtwork } from "@/composables/useSceneArtwork";
import { useFontSize } from "@/composables/useFontSize";
import { useRouter, useRoute } from "vue-router";
import { useI18n } from "vue-i18n";
import { useChatSessions } from "@/composables/useChatSessions";
import { useChatMessages } from "@/composables/useChatMessages";
import { useAppToast } from "@/composables/useToast";
import { usePersonas } from "@/composables/usePersonas";
import ChatSessionList from "@/components/chat/ChatSessionList.vue";
import { useReadingViewport } from "@/composables/useReadingViewport";
import { useChatComposer } from "@/composables/useChatComposer";
import ChatTranscript from "@/components/chat/ChatTranscript.vue";
import ChatComposer from "@/components/chat/ChatComposer.vue";
import ChatHeader from "@/components/chat/ChatHeader.vue";
import SceneTools from "@/components/chat/SceneTools.vue";
import ChatDrawerCharacterTab from "@/components/chat/ChatDrawerCharacterTab.vue";
import { readingZenKey } from "@/composables/readingZen";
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
import ImageGenModal from "@/components/imageGen/ImageGenModal.vue";
import { resolveImageUrl, useImageGen, type ImageGenDraft } from "@/composables/useImageGen";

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
const showIllustrateModal = ref(false);
const illustrateTargetId = ref<string | null>(null);
const illustratingIds = ref<Set<string>>(new Set());
const imageGen = useImageGen();

interface SavedIllustration {
  id: string | null;
  url: string;
  prompt: string;
}

const storedIllustrations = useLocalStorage<Record<string, SavedIllustration[]>>(
  "chat-illustrations",
  {},
);

const illustrationsByMessage = computed(() => {
  const map = new Map<string, SavedIllustration[]>();
  for (const [msgId, list] of Object.entries(storedIllustrations.value)) {
    if (list.length) map.set(msgId, list);
  }
  return map;
});

const illustrateDraftPrompt = computed(() => {
  const msg = messages.value.find((item) => item.id === illustrateTargetId.value);
  if (!msg) return "";
  return msg.content.trim().slice(0, 320);
});

const hasCustomSceneArt = computed(() => /^(\/api\/|https?:|data:|blob:)/.test(sceneArtwork.value));

async function openIllustrateModal(messageId: string) {
  illustrateTargetId.value = messageId;
  showIllustrateModal.value = true;
  try {
    await imageGen.fetchImageProviders();
  } catch {
    // Error shown inside modal.
  }
}

async function handleImageProviderChange(providerId: string) {
  try {
    await imageGen.fetchImageModels(providerId);
  } catch {
    // Manual model input stays usable when listing fails.
  }
}

function applySceneArt(url: string) {
  sceneArtwork.value = url;
  toast.success(t("imageGen.setSceneArtDone"));
}

async function handleIllustrateGenerate(draft: ImageGenDraft) {
  const targetId = illustrateTargetId.value;
  if (!targetId) return;
  showIllustrateModal.value = false;
  const pending = new Set(illustratingIds.value);
  pending.add(targetId);
  illustratingIds.value = pending;
  try {
    const item = await imageGen.generate(draft);
    const url = resolveImageUrl(item.url);
    if (url) {
      const existing = storedIllustrations.value[targetId] ?? [];
      storedIllustrations.value = {
        ...storedIllustrations.value,
        [targetId]: [...existing, { id: item.id ?? null, url, prompt: item.prompt }],
      };
      if (draft.setAsSceneArt && item.url) {
        sceneArtwork.value = item.url;
      }
      toast.success(t("imageGen.generatedScene"));
    }
  } catch (err) {
    toast.error(t("imageGen.generateFailed"), err instanceof Error ? err.message : undefined);
  } finally {
    const next = new Set(illustratingIds.value);
    next.delete(targetId);
    illustratingIds.value = next;
  }
}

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
  unconfirmedPassages,
  regenerate,
  error: generationError,
  loadMore,
  editMessage,
  getAlternativeCount,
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
  return char.avatar_thumbnail || char.avatar || undefined;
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

const { chatWidth } = useChatWidth();
const fullReadingWidth = computed(() => chatWidth.value === "full");
const dialogueWithArt = computed(() => illustrated.value && !chronicle.value);
const readingStyle = computed(() => {
  const prose = CHAT_WIDTHS[chatWidth.value];
  const bubblePadding = dialogueWithArt.value ? 2.5 : 5.5;
  return {
    "--chat-max-width": prose,
    "--chat-surface-width":
      chronicle.value || fullReadingWidth.value ? prose : `calc(${prose} + ${bubblePadding}rem)`,
  };
});
const viewport = useReadingViewport({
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
const {
  recentExchange,
  focusExchange,
  visibleMessages,
  openingReplyId,
  nearLatest,
  toggleHistory,
  updateScrollState,
  scrollToBottom,
  jumpToPassage: scrollToPassage,
} = viewport;
const latestId = computed(() => messages.value.at(-1)?.id);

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
    DEFAULT_PERSONA_PORTRAIT,
);
const illustratedPlayerId = computed(
  () => recentExchange.value.findLast((msg) => msg.role === "user")?.id,
);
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

async function jumpToPassage(id: string) {
  closeTools();
  if ((await scrollToPassage(id)) === false) toast.info(t("chat.passageMissing"));
}

watch(activeSessionId, () => {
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
  } else if (action === "illustrate") {
    await openIllustrateModal(id);
  } else if (action === "alternatives") {
    const session = activeSessionId.value;
    const items = await loadAlternatives(id);
    if (session === activeSessionId.value && items.length < 2) toast.info(t("chat.noAlternatives"));
  }
}

const composer = useChatComposer({
  activeSessionId,
  messages,
  isGenerating,
  suggesting,
  fetchSuggestions,
});
function handleSend(text: string) {
  composer.clearSuggestions();
  void sendMessage(text);
  scrollToBottom();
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
        ref="messageList"
        data-passage-list
        class="flex-1 overflow-y-auto px-3 py-6 [overflow-anchor:none] sm:px-5"
        @scroll.passive="updateScrollState"
      >
        <div
          ref="proseColumn"
          class="mx-auto max-w-(--chat-max-width,32rem) space-y-5"
          :class="{ 'sm:max-w-(--chat-surface-width)': !chronicle }"
        >
          <ChatTranscript
            :messages="visibleMessages"
            :chapters-by-id="chaptersById"
            :focused="focusExchange"
            :has-more="hasMore"
            :loading="messagesLoading"
            :generating="isGenerating"
            :chronicle="chronicle"
            :illustrated="illustrated"
            :dialogue-with-art="dialogueWithArt"
            :scene-src="sceneSrc"
            :character-name="activeSession.character.name"
            :session-created-at="activeSession.created_at"
            :character-portrait="characterPortrait"
            :character-avatar="characterAvatar"
            :persona-portrait="personaPortrait"
            :persona-name="personaName"
            :illustrated-player-id="illustratedPlayerId"
            :latest-id="latestId"
            :opening-reply-id="openingReplyId"
            :bookmark-pending="bookmarkPending"
            :illustrating-ids="illustratingIds"
            :illustrations-by-message="illustrationsByMessage"
            :unconfirmed-passages="unconfirmedPassages"
            :generation-error="generationErrorMessage"
            :save-passage="editMessage"
            :get-alternative-count="getAlternativeCount"
            @load-more="loadMore"
            @action="handlePassageAction"
            @set-scene-art="applySceneArt"
            @swipe="handleSwipe"
            @retry="handleRetry"
            @dismiss-error="dismissGenerationError"
          />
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
      <ChatComposer
        :composer="composer"
        :persona-name="personaName"
        :generating="isGenerating"
        :suggesting="suggesting"
        @send="handleSend"
        @stop="stop"
      />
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
            <option v-if="hasCustomSceneArt" :value="sceneArtwork">
              {{ t("imageGen.customSceneArt") }}
            </option>
          </select>
        </label>
      </template>
    </SceneTools>

    <ImageGenModal
      :show="showIllustrateModal"
      mode="scene"
      :initial-prompt="illustrateDraftPrompt"
      :providers="imageGen.providers.value"
      :models-by-provider="imageGen.modelsByProvider.value"
      :loading-models="imageGen.loadingModels.value"
      :generating="imageGen.generating.value"
      :error="imageGen.error.value"
      @close="showIllustrateModal = false"
      @provider-change="handleImageProviderChange"
      @generate="handleIllustrateGenerate"
    />
  </div>
</template>
