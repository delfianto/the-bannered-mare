<script setup lang="ts">
import { ref, computed, nextTick, useId } from "vue";
import { recoverPersonaPortrait } from "@/utils/avatar";
import type { Message } from "@/types/chat";
import CharacterAvatar from "@/components/shared/CharacterAvatar.vue";
import NarrativeText from "./NarrativeText.vue";
import QuillTypingIndicator from "./QuillTypingIndicator.vue";

const props = defineProps<{
  message: Message;
  chronicle?: boolean;
  editorial?: boolean;
  openingReply?: boolean;
  current?: boolean;
  canRegenerate?: boolean;
  characterName?: string;
  characterAvatar?: string;
  turnPortrait?: string;
  playerName?: string;
  alternativeCount?: number;
  currentAltIndex?: number;
  streaming?: boolean;
  canBookmark?: boolean;
  bookmarkPending?: boolean;
  canIllustrate?: boolean;
  illustrating?: boolean;
  illustrations?: { id: string | null; url: string; prompt: string }[];
  canChapter?: boolean;
  canBranch?: boolean;
  hasChapter?: boolean;
  savePassage?: (id: string, content: string) => Promise<void>;
}>();

const emit = defineEmits<{
  swipe: [messageId: string, direction: "left" | "right"];
  action: [messageId: string, action: string];
  setSceneArt: [url: string];
}>();

const tools = ref<HTMLDetailsElement | null>(null);
const editor = ref<HTMLTextAreaElement | null>(null);
const isUser = computed(() => props.message.role === "user");

// The response bubble is created empty before the first token arrives; while it
// is still empty and streaming, show the composing (quill) animation in its place.
const isPending = computed(() => props.streaming === true && !props.message.content);

// Inline edit state
const isEditing = ref(false);
const editContent = ref("");
const saving = ref(false);
const editError = ref("");
const editErrorId = useId();

// Alternative counter display
const hasAlternatives = computed(
  () => props.alternativeCount != null && props.alternativeCount > 0,
);

const formattedTime = computed(() => {
  try {
    return new Date(props.message.created_at).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
});

function handleAction(action: string) {
  if (action === "edit") {
    isEditing.value = true;
    editContent.value = props.message.content;
    editError.value = "";
    if (tools.value) tools.value.open = false;
    void nextTick(() => editor.value?.focus());
  } else {
    emit("action", props.message.id, action);
  }
}

async function saveEdit() {
  if (saving.value || !props.savePassage) return;
  const trimmed = editContent.value.trim();
  if (!trimmed || trimmed === props.message.content) {
    cancelEdit();
    return;
  }
  saving.value = true;
  editError.value = "";
  try {
    await props.savePassage(props.message.id, trimmed);
  } catch (error) {
    editError.value = error instanceof Error ? error.message : String(error);
    void nextTick(() => editor.value?.focus({ preventScroll: true }));
    return;
  } finally {
    saving.value = false;
  }
  cancelEdit();
}

function cancelEdit() {
  if (saving.value) return;
  isEditing.value = false;
  void nextTick(() => tools.value?.querySelector("summary")?.focus());
}

const actionsAbove = ref(false);
const actionsMaxHeight = ref(0);

function positionActions() {
  const menu = tools.value;
  if (!menu?.open) return;
  const viewport = menu.closest("[data-passage-list]")?.getBoundingClientRect();
  const anchor = menu.getBoundingClientRect();
  const above = anchor.top - (viewport?.top ?? 0);
  const below = (viewport?.bottom ?? window.innerHeight) - anchor.bottom;
  actionsAbove.value = above > below;
  actionsMaxHeight.value = Math.max(above, below);
}

function dismissActions(event: KeyboardEvent) {
  const menu = tools.value;
  if (!menu?.open) return;
  event.stopPropagation();
  menu.open = false;
  menu.querySelector("summary")?.focus({ preventScroll: true });
}

function hideFailedPortrait(event: Event) {
  const image = event.currentTarget as HTMLImageElement;
  if (isUser.value) recoverPersonaPortrait(image);
  else image.style.visibility = "hidden";
}

function handleEditKeydown(e: KeyboardEvent) {
  if (e.key === "Escape") {
    cancelEdit();
  }
}
</script>

<template>
  <article
    :data-message-id="message.id"
    :aria-label="editorial ? characterName || (isUser ? $t('chat.you') : undefined) : undefined"
    :class="
      chronicle
        ? ['min-w-0', isUser && 'border-s-2 border-primary/30 ps-3']
        : ['mx-auto flex gap-3', isUser && 'flex-row-reverse']
    "
  >
    <CharacterAvatar
      v-if="!chronicle && !isUser && characterName && !turnPortrait"
      :src="characterAvatar"
      :name="characterName"
      class="mt-1 size-9 shrink-0 rounded-full max-sm:hidden"
    />

    <div
      :class="
        chronicle ? 'min-w-0' : 'w-full min-w-0 sm:max-w-[calc(var(--chat-max-width,32rem)+2.5rem)]'
      "
    >
      <AppIcon
        v-if="message.is_bookmarked && !turnPortrait"
        name="i-lucide-bookmark"
        class="float-end size-4 text-primary"
        :aria-label="$t('bookmarks.pinnedFragments')"
      />
      <p
        v-if="!turnPortrait && (isUser || (characterName && (!editorial || openingReply)))"
        class="mb-1 text-xs font-medium text-base-content/70"
        :aria-hidden="editorial || undefined"
      >
        {{ characterName || $t("chat.you") }}
      </p>
      <div
        :class="
          chronicle
            ? ''
            : [
                'rounded-xl px-1.5 py-3 sm:px-5 sm:py-4',
                turnPortrait
                  ? 'bg-base-100 ring-1 ring-inset ring-base-content/15'
                  : isUser
                    ? 'bg-primary/10'
                    : 'bg-base-300/60',
              ]
        "
      >
        <div v-if="turnPortrait" class="mb-1.5 flex items-start gap-2">
          <div class="min-w-0 flex-1 text-xs wrap-anywhere">
            <p class="font-semibold">{{ characterName || $t("chat.you") }}</p>
            <p v-if="isUser && playerName" class="text-muted-foreground">
              {{ $t("chat.writingAs", { name: playerName }) }}
            </p>
          </div>
          <AppIcon
            v-if="message.is_bookmarked"
            name="i-lucide-bookmark"
            class="size-4 shrink-0 text-primary"
            :aria-label="$t('bookmarks.pinnedFragments')"
          />
        </div>

        <!-- Edit mode -->
        <template v-if="isEditing">
          <textarea
            ref="editor"
            v-model="editContent"
            :aria-label="$t('chat.actions.edit')"
            :aria-describedby="editError ? editErrorId : undefined"
            :readonly="saving"
            class="w-full resize-none rounded-lg border bg-base-300/40 px-3 py-2 text-sm leading-relaxed text-foreground outline-none focus:border-primary/40 focus:ring-1 focus:ring-primary/30"
            rows="4"
            @keydown="handleEditKeydown"
          />
          <p v-if="editError" :id="editErrorId" role="alert" class="mt-2 text-sm text-error">
            {{ editError }}
          </p>
          <div class="mt-2 flex items-center justify-end gap-2">
            <button
              class="rounded-md px-3 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground"
              :disabled="saving"
              @click="cancelEdit"
            >
              {{ $t("common.cancel") }}
            </button>
            <button
              class="rounded-md bg-primary px-3 py-1.5 text-xs text-primary-content transition-colors hover:bg-primary/90"
              :disabled="saving"
              @click="saveEdit"
            >
              {{ $t("common.save") }}
            </button>
          </div>
        </template>

        <!-- Composing animation — empty assistant bubble awaiting first token -->
        <QuillTypingIndicator v-else-if="isPending" :character-name="characterName" />

        <!-- Normal display -->
        <NarrativeText v-else :content="message.content">
          <template v-if="turnPortrait" #portrait>
            <span
              :key="turnPortrait"
              aria-hidden="true"
              class="dialogue-portrait pointer-events-none relative mb-1 block aspect-4/5 w-[clamp(5rem,calc(1.5rem+22%),13rem)] max-w-[30%] overflow-hidden rounded-xl"
              :class="isUser ? 'float-start me-3' : 'float-end ms-3'"
            >
              <img
                :src="turnPortrait"
                alt=""
                loading="lazy"
                decoding="async"
                class="absolute inset-0 size-full object-cover object-[center_28%]"
                @error="hideFailedPortrait"
              />
            </span>
          </template>
        </NarrativeText>
      </div>

      <!-- Generated scene illustrations -->
      <div v-if="illustrations?.length" class="mt-2 grid gap-2 sm:grid-cols-2">
        <figure
          v-for="img in illustrations"
          :key="img.id ?? img.url"
          class="group relative overflow-hidden rounded-xl border bg-base-200/60"
        >
          <img :src="img.url" :alt="img.prompt" class="aspect-video w-full object-cover" />
          <button
            type="button"
            class="absolute right-2 bottom-2 inline-flex items-center gap-1 rounded-lg bg-base-100/85 px-2.5 py-1 text-2xs font-medium text-foreground backdrop-blur-sm transition-opacity hover:bg-base-100 sm:opacity-0 sm:group-hover:opacity-100 sm:focus-visible:opacity-100"
            @click="emit('setSceneArt', img.url)"
          >
            <AppIcon name="i-lucide-image" class="size-3" />
            {{ $t("imageGen.useAsSceneArt") }}
          </button>
        </figure>
      </div>

      <!-- Inline illustration shimmer (pending generation state) -->
      <div
        v-if="illustrating"
        role="status"
        class="mt-2 flex aspect-video w-full max-w-md flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-primary/40 bg-base-200/70 px-4 text-center"
      >
        <AppIcon name="i-lucide-sparkles" class="size-5 animate-pulse text-primary" />
        <p class="text-xs font-medium text-foreground">
          {{ $t("imageGen.illustratingPlaceholder") }}
        </p>
      </div>

      <!-- Bottom row: actions + alt counter + timestamp -->
      <div
        v-if="!isPending"
        class="flex flex-wrap items-center gap-1"
        :class="editorial ? 'justify-end' : ['mt-1.5', isUser ? 'mr-1 flex-row-reverse' : 'ml-1']"
      >
        <template v-if="!isEditing">
          <button
            v-if="canRegenerate"
            class="btn btn-ghost min-h-11 min-w-11"
            :class="editorial ? 'gap-1.5 px-2.5 text-xs' : 'btn-square'"
            :title="$t('chat.actions.regenerate')"
            :aria-label="$t('chat.actions.regenerate')"
            @click="handleAction('regen')"
          >
            <AppIcon name="i-lucide-rotate-ccw" class="size-4" />
            <span v-if="editorial">{{ $t("chat.actions.regenerate") }}</span>
          </button>
          <details
            ref="tools"
            class="relative"
            @toggle="positionActions"
            @keydown.esc="dismissActions"
          >
            <summary
              class="btn btn-ghost btn-square list-none text-muted-foreground"
              :class="
                editorial && !current
                  ? 'btn-sm min-h-8 min-w-8 pointer-coarse:min-h-11 pointer-coarse:min-w-11'
                  : 'min-h-11 min-w-11'
              "
              :aria-label="$t('chat.passageActions')"
            >
              <AppIcon name="i-lucide-more-horizontal" class="size-4" />
            </summary>
            <div
              class="absolute z-10 grid min-w-36 overflow-y-auto overscroll-contain rounded-lg border bg-base-100 p-1 shadow-lg"
              :class="[
                actionsAbove ? 'bottom-full' : 'top-full',
                editorial || isUser ? 'inset-e-0' : 'inset-s-0',
              ]"
              :style="{ maxHeight: `min(20rem, ${actionsMaxHeight}px)` }"
            >
              <button
                v-if="isUser && savePassage"
                :title="$t('chat.actions.edit')"
                class="btn btn-ghost justify-start"
                @click="handleAction('edit')"
              >
                {{ $t("chat.actions.edit") }}
              </button>
              <button class="btn btn-ghost justify-start" @click="handleAction('copy')">
                {{ $t("chat.actions.copy") }}
              </button>
              <button
                v-if="!isUser && !hasAlternatives"
                class="btn btn-ghost justify-start"
                @click="handleAction('alternatives')"
              >
                {{ $t("chat.alternatives") }}
              </button>
              <div
                v-if="editorial && !current && hasAlternatives && !isUser"
                class="flex items-center justify-between"
              >
                <button
                  class="btn btn-ghost btn-square min-h-11 min-w-11"
                  :aria-label="$t('chat.swipe.previous')"
                  @click="emit('swipe', message.id, 'left')"
                >
                  <AppIcon name="i-lucide-chevron-left" class="size-4" />
                </button>
                <span class="text-xs text-muted-foreground">
                  {{ (currentAltIndex ?? 0) + 1 }} / {{ alternativeCount }}
                </span>
                <button
                  class="btn btn-ghost btn-square min-h-11 min-w-11"
                  :aria-label="$t('chat.swipe.next')"
                  @click="emit('swipe', message.id, 'right')"
                >
                  <AppIcon name="i-lucide-chevron-right" class="size-4" />
                </button>
              </div>
              <button
                v-if="canIllustrate"
                class="btn btn-ghost justify-start"
                :disabled="illustrating"
                @click="handleAction('illustrate')"
              >
                <AppIcon name="i-lucide-image" class="size-4" />
                {{ $t("chat.actions.illustrate") }}
              </button>
              <button
                v-if="canBookmark"
                class="btn btn-ghost justify-start"
                :disabled="bookmarkPending"
                @click="handleAction('bookmark')"
              >
                {{
                  $t(message.is_bookmarked ? "bookmarks.removeBookmark" : "chat.actions.bookmark")
                }}
              </button>
              <button
                v-if="canChapter"
                class="btn btn-ghost justify-start"
                @click="handleAction('chapter')"
              >
                {{ $t(hasChapter ? "chat.editChapter" : "chat.addChapter") }}
              </button>
              <button
                v-if="canBranch"
                class="btn btn-ghost justify-start"
                @click="handleAction('branch')"
              >
                {{ $t("chat.branchFromHere") }}
              </button>
              <time class="px-3 py-2 text-xs text-muted-foreground" :datetime="message.created_at">
                {{ formattedTime }}
              </time>
            </div>
          </details>
        </template>

        <div
          v-if="hasAlternatives && !isUser && !isEditing && (!editorial || current)"
          class="flex items-center"
        >
          <button
            class="btn btn-ghost btn-square min-h-11 min-w-11"
            :aria-label="$t('chat.swipe.previous')"
            @click="emit('swipe', message.id, 'left')"
          >
            <AppIcon name="i-lucide-chevron-left" class="size-4" />
          </button>
          <span class="text-xs text-muted-foreground">
            {{ (currentAltIndex ?? 0) + 1 }} / {{ alternativeCount }}
          </span>
          <button
            class="btn btn-ghost btn-square min-h-11 min-w-11"
            :aria-label="$t('chat.swipe.next')"
            @click="emit('swipe', message.id, 'right')"
          >
            <AppIcon name="i-lucide-chevron-right" class="size-4" />
          </button>
        </div>
      </div>
    </div>
  </article>
</template>

<style scoped>
.dialogue-portrait {
  mask-image: radial-gradient(ellipse farthest-corner at 50% 40%, black 56%, transparent 100%);
}

.dialogue-portrait::after {
  position: absolute;
  inset: 0;
  content: "";
  backdrop-filter: blur(5px);
  mask-image: radial-gradient(ellipse farthest-corner at 50% 40%, transparent 46%, black 90%);
}
</style>
