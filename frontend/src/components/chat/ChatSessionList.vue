<script setup lang="ts">
import { fallbackAvatarUrl } from "@/utils/avatar";
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import type { Chat } from "@/types/chat";
import { timeAgo as timeAgoUtil } from "@/utils/date";

const { t } = useI18n();

const props = defineProps<{
  sessions: Chat[];
  activeSessionId: string;
  loading?: boolean;
  hasMore?: boolean;
}>();

const emit = defineEmits<{
  loadMore: [];
  select: [id: string];
}>();

const search = defineModel<string>("search", { required: true });

const filtered = computed(() => {
  const q = search.value.trim().toLowerCase();
  if (!q) return props.sessions;
  return props.sessions.filter(
    (s) => s.character.name.toLowerCase().includes(q) || (s.title ?? "").toLowerCase().includes(q),
  );
});

function timeAgo(dateStr: string): string {
  return timeAgoUtil(dateStr, t);
}

function avatarSrc(chat: Chat): string {
  return (
    chat.character.avatar_thumbnail ||
    chat.character.avatar ||
    fallbackAvatarUrl(chat.character.name, 80)
  );
}
</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <!-- Search -->
    <div class="px-4 pt-4 pb-3">
      <div class="flex items-center min-h-11 gap-2 rounded-lg border bg-base-100/60 px-3">
        <AppIcon name="i-lucide-search" class="size-3.5 shrink-0 text-muted-foreground" />
        <input
          v-model="search"
          type="text"
          :placeholder="$t('chat.searchPlaceholder')"
          :aria-label="$t('chat.searchPlaceholder')"
          autocomplete="off"
          class="min-w-0 flex-1 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground"
        />
      </div>
    </div>

    <!-- Loading -->
    <div v-if="loading && !sessions.length" class="flex flex-1 items-center justify-center">
      <AppIcon name="i-lucide-loader-circle" class="size-5 animate-spin text-muted-foreground" />
    </div>

    <!-- Session List -->
    <div v-else class="flex-1 space-y-1 overflow-y-auto px-3 pb-3">
      <button
        v-for="session in filtered"
        :key="session.id"
        class="group relative flex w-full min-h-17 items-start gap-3 rounded-lg px-3 py-3 text-left transition-all duration-200"
        :class="session.id === activeSessionId ? 'bg-base-300' : 'hover:bg-base-300/50'"
        :aria-current="session.id === activeSessionId ? 'true' : undefined"
        @click="emit('select', session.id)"
      >
        <!-- Active bar -->
        <span
          v-if="session.id === activeSessionId"
          class="absolute top-1/2 left-0 h-6 w-0.75 -translate-y-1/2 rounded-full bg-primary"
        />

        <!-- Avatar -->
        <div class="relative mt-0.5 shrink-0">
          <img
            :src="avatarSrc(session)"
            alt=""
            class="size-9 rounded-full object-cover ring-1 ring-border"
          />
        </div>

        <!-- Info -->
        <div class="min-w-0 flex-1">
          <p
            class="line-clamp-2 font-story text-lg leading-tight text-foreground wrap-anywhere"
            :title="session.title || $t('chat.untitled')"
          >
            {{ session.title || $t("chat.untitled") }}
          </p>
          <p class="mt-1 flex flex-wrap items-baseline gap-x-2 text-xs text-muted-foreground">
            <span class="truncate">{{ session.character.name }}</span>
            <span class="shrink-0">{{ timeAgo(session.updated_at) }}</span>
          </p>
        </div>
      </button>
      <button
        v-if="hasMore"
        class="btn btn-ghost w-full"
        :disabled="loading"
        @click="emit('loadMore')"
      >
        {{ $t("chat.loadEarlier") }}
      </button>
    </div>
  </div>
</template>
