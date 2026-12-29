<script setup lang="ts">
import type { components } from "@/api/schema";
import type { Message } from "@/types/chat";
import SceneArtwork from "@/components/shared/SceneArtwork.vue";
import MessageBubble from "./MessageBubble.vue";

defineProps<{
  messages: Message[];
  chaptersById: ReadonlyMap<string, components["schemas"]["ChapterResponse"]>;
  loading: boolean;
  hasMore: boolean;
  focused: boolean;
  generating: boolean;
  chronicle: boolean;
  illustrated: boolean;
  dialogueWithArt: boolean;
  sceneSrc?: string;
  characterName: string;
  sessionCreatedAt: string;
  characterPortrait?: string;
  characterAvatar?: string;
  personaPortrait: string;
  personaName?: string;
  illustratedPlayerId?: string;
  latestId?: string;
  openingReplyId?: string;
  bookmarkPending: ReadonlySet<string>;
  illustratingIds?: ReadonlySet<string>;
  illustrationsByMessage?: ReadonlyMap<
    string,
    { id: string | null; url: string; prompt: string }[]
  >;
  unconfirmedPassages: ReadonlySet<string>;
  generationError: string | null;
  savePassage: (id: string, text: string) => Promise<void>;
  getAlternativeCount: (id: string) => number | undefined;
}>();

const emit = defineEmits<{
  loadMore: [];
  action: [id: string, action: string];
  swipe: [id: string, direction: "left" | "right"];
  setSceneArt: [url: string];
  retry: [];
  dismissError: [];
}>();
</script>

<template>
  <!-- Load More -->
  <div v-if="hasMore && !focused" class="flex justify-center py-2">
    <button
      class="text-xs text-muted-foreground transition-colors hover:text-primary"
      @click="emit('loadMore')"
    >
      {{ $t("chat.loadEarlier") }}
    </button>
  </div>

  <header v-if="!focused && !hasMore && !loading" class="overflow-hidden rounded-lg border-b">
    <SceneArtwork v-if="sceneSrc && !illustrated" :src="sceneSrc" />
    <p class="px-4 py-3 text-center text-xs text-muted-foreground">
      {{ $t("chat.sessionBegan") }} ·
      {{ new Date(sessionCreatedAt).toLocaleDateString() }}
    </p>
  </header>

  <!-- Loading messages -->
  <div v-if="loading && messages.length === 0" class="flex justify-center py-8">
    <AppIcon name="i-lucide-loader-circle" class="size-6 animate-spin text-muted-foreground" />
  </div>

  <!-- Messages -->
  <template v-for="msg in messages" :key="msg.id">
    <div v-if="chaptersById.has(msg.id)" class="border-y border-primary/20 py-7 text-center">
      <span aria-hidden="true" class="text-primary">✦</span>
      <h2 class="font-story text-3xl wrap-anywhere">
        {{ chaptersById.get(msg.id)?.chapter_title }}
      </h2>
      <p
        v-if="chaptersById.get(msg.id)?.chapter_location || chaptersById.get(msg.id)?.chapter_time"
        class="mt-1 text-sm text-muted-foreground"
      >
        {{
          [chaptersById.get(msg.id)?.chapter_location, chaptersById.get(msg.id)?.chapter_time]
            .filter(Boolean)
            .join(" · ")
        }}
      </p>
    </div>
    <MessageBubble
      :message="msg"
      :chronicle="chronicle"
      :turn-portrait="
        dialogueWithArt
          ? msg.role === 'assistant'
            ? characterPortrait
            : msg.role === 'user'
              ? personaPortrait
              : undefined
          : undefined
      "
      :player-name="dialogueWithArt && msg.id === illustratedPlayerId ? personaName : undefined"
      :editorial="chronicle"
      :opening-reply="msg.id === openingReplyId"
      :current="msg.id === latestId"
      :can-chapter="!generating && !unconfirmedPassages.has(msg.id)"
      :can-branch="!generating && !unconfirmedPassages.has(msg.id)"
      :has-chapter="chaptersById.has(msg.id)"
      :can-bookmark="!generating && !unconfirmedPassages.has(msg.id)"
      :bookmark-pending="bookmarkPending.has(msg.id)"
      :can-illustrate="!generating && !unconfirmedPassages.has(msg.id) && msg.role === 'assistant'"
      :illustrating="illustratingIds?.has(msg.id) ?? false"
      :illustrations="illustrationsByMessage?.get(msg.id)"
      :can-regenerate="!generating && msg.id === latestId && msg.role === 'assistant'"
      :character-name="msg.role === 'assistant' ? characterName : undefined"
      :character-avatar="msg.role === 'assistant' ? characterAvatar : undefined"
      :alternative-count="getAlternativeCount(msg.id)"
      :current-alt-index="msg.active_index ?? 0"
      :streaming="generating && msg.id === latestId && msg.role === 'assistant'"
      :save-passage="unconfirmedPassages.has(msg.id) ? undefined : savePassage"
      @swipe="(id, direction) => emit('swipe', id, direction)"
      @action="(id, action) => emit('action', id, action)"
      @set-scene-art="(url) => emit('setSceneArt', url)"
    />
  </template>

  <!-- Generation failure (rejection / empty / content-filtered): surface
     inline with a retry instead of a silent blank reply. -->
  <div
    v-if="generationError"
    class="mx-auto flex w-full max-w-2xl items-start gap-3 rounded-xl border border-error/40 bg-error/10 px-4 py-3"
  >
    <AppIcon name="i-lucide-triangle-alert" class="mt-0.5 size-4 shrink-0 text-error" />
    <div class="min-w-0 flex-1">
      <p class="text-sm text-foreground">{{ generationError }}</p>
      <div class="mt-2 flex items-center gap-3">
        <button
          class="flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-content transition-colors hover:bg-primary/90"
          @click="emit('retry')"
        >
          <AppIcon name="i-lucide-rotate-ccw" class="size-3.5" />
          {{ $t("chat.error.retry") }}
        </button>
        <button
          class="text-xs text-muted-foreground transition-colors hover:text-foreground"
          @click="emit('dismissError')"
        >
          {{ $t("chat.error.dismiss") }}
        </button>
      </div>
    </div>
  </div>
</template>
