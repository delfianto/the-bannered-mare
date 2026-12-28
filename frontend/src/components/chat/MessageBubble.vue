<script setup lang="ts">
import { ref, computed, nextTick } from "vue";
import type { Message } from "@/types/chat";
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
  widePortrait?: boolean;
  playerName?: string;
  alternativeCount?: number;
  currentAltIndex?: number;
  streaming?: boolean;
  canBookmark?: boolean;
  bookmarkPending?: boolean;
  canChapter?: boolean;
  canBranch?: boolean;
  hasChapter?: boolean;
}>();

const emit = defineEmits<{
  edit: [messageId: string, content: string];
  swipe: [messageId: string, direction: "left" | "right"];
  action: [messageId: string, action: string];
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
    if (tools.value) tools.value.open = false;
    void nextTick(() => editor.value?.focus());
  } else {
    emit("action", props.message.id, action);
  }
}

function saveEdit() {
  const trimmed = editContent.value.trim();
  if (trimmed && trimmed !== props.message.content) {
    emit("edit", props.message.id, trimmed);
  }
  isEditing.value = false;
  void nextTick(() => tools.value?.querySelector("summary")?.focus());
}

function cancelEdit() {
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
  (event.currentTarget as HTMLImageElement).style.visibility = "hidden";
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
        : [
            'mx-auto flex gap-3',
            !(turnPortrait && widePortrait) &&
              'sm:max-w-[calc(var(--chat-max-width,32rem)+5.5rem)]',
            isUser && 'flex-row-reverse',
          ]
    "
  >
    <img
      v-if="!chronicle && !isUser && characterAvatar && !turnPortrait"
      :src="characterAvatar"
      alt=""
      class="mt-1 hidden size-9 shrink-0 rounded-full object-cover sm:block"
    />

    <div
      :class="
        chronicle
          ? 'min-w-0'
          : [
              'w-full min-w-0',
              turnPortrait && widePortrait
                ? 'max-w-(--chat-surface-width)'
                : 'sm:max-w-[calc(var(--chat-max-width,32rem)+2.5rem)]',
            ]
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
                  ? 'relative isolate overflow-hidden bg-base-100 ring-1 ring-inset ring-base-content/15'
                  : isUser
                    ? 'bg-primary/10'
                    : 'bg-base-300/60',
                turnPortrait && widePortrait && ['min-h-30', isUser ? 'sm:pe-35' : 'sm:ps-35'],
              ]
        "
      >
        <div
          v-if="turnPortrait && widePortrait"
          aria-hidden="true"
          class="pointer-events-none absolute inset-y-0 -z-10 w-30"
          :class="isUser ? 'end-0' : 'start-0'"
        >
          <img
            :key="turnPortrait"
            :src="turnPortrait"
            alt=""
            loading="lazy"
            decoding="async"
            class="size-full object-cover object-top"
            @error="hideFailedPortrait"
          />
          <div
            class="absolute inset-0 from-base-100 from-0% via-base-100/15 via-35% to-transparent"
            :class="
              isUser
                ? 'ltr:bg-linear-to-r rtl:bg-linear-to-l'
                : 'ltr:bg-linear-to-l rtl:bg-linear-to-r'
            "
          />
        </div>
        <div v-if="turnPortrait" class="mb-2 flex items-center gap-2">
          <img
            v-if="!widePortrait"
            :key="turnPortrait"
            :src="turnPortrait"
            alt=""
            loading="lazy"
            decoding="async"
            class="size-9 shrink-0 rounded-md border object-cover object-top"
            @error="hideFailedPortrait"
          />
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
            class="w-full resize-none rounded-lg border bg-base-300/40 px-3 py-2 text-sm leading-relaxed text-foreground outline-none focus:border-primary/40 focus:ring-1 focus:ring-primary/30"
            rows="4"
            @keydown="handleEditKeydown"
          />
          <div class="mt-2 flex items-center justify-end gap-2">
            <button
              class="rounded-md px-3 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground"
              @click="cancelEdit"
            >
              {{ $t("common.cancel") }}
            </button>
            <button
              class="rounded-md bg-primary px-3 py-1.5 text-xs text-primary-content transition-colors hover:bg-primary/90"
              @click="saveEdit"
            >
              {{ $t("common.save") }}
            </button>
          </div>
        </template>

        <!-- Composing animation — empty assistant bubble awaiting first token -->
        <QuillTypingIndicator v-else-if="isPending" :character-name="characterName" />

        <!-- Normal display -->
        <NarrativeText v-else :content="message.content" />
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
                editorial || isUser ? 'end-0' : 'start-0',
              ]"
              :style="{ maxHeight: `min(20rem, ${actionsMaxHeight}px)` }"
            >
              <button
                v-if="isUser"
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
