<script setup lang="ts">
import { fallbackAvatarUrl } from "@/utils/avatar";
import type { ChatCharacterInfo } from "@/types/chat";

const props = defineProps<{
  character: ChatCharacterInfo;
  sessionTitle: string;
}>();

const emit = defineEmits<{
  openTales: [];
  openMenu: [];
  openNotes: [];
}>();

function avatarSrc(): string {
  return (
    props.character.avatar_thumbnail ||
    props.character.avatar ||
    fallbackAvatarUrl(props.character.name, 80)
  );
}
</script>

<template>
  <header
    class="z-10 grid min-h-15.5 shrink-0 grid-cols-[auto_minmax(0,1fr)_auto] items-center border-b bg-base-100/80 gap-2 px-3 backdrop-blur-sm"
  >
    <button
      aria-haspopup="dialog"
      class="flex min-h-11 items-center justify-center justify-self-start px-2 rounded-lg text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground"
      @click="emit('openTales')"
    >
      {{ $t("nav.sessions") }}
    </button>

    <div class="flex min-w-0 items-center justify-center gap-3 justify-self-center">
      <div class="relative hidden shrink-0 sm:block">
        <img
          :src="avatarSrc()"
          :alt="character.name"
          class="size-9 rounded-full object-cover ring-2 ring-primary/30"
        />
      </div>
      <div class="min-w-0 text-center">
        <h2
          class="truncate font-story text-sm leading-tight font-semibold text-foreground"
          style="letter-spacing: 0.03em"
        >
          {{ character.name }}
        </h2>
        <p class="mt-0.5 truncate text-2xs leading-tight text-muted-foreground">
          {{ sessionTitle }}
        </p>
      </div>
    </div>

    <div class="flex items-center justify-self-end">
      <button
        class="btn btn-ghost btn-square min-h-11 min-w-11"
        :aria-label="$t('chat.sceneNotes')"
        :title="$t('chat.sceneNotes')"
        @click="emit('openNotes')"
      >
        <AppIcon name="i-lucide-book-open" class="size-4" />
      </button>
      <button
        :aria-label="$t('chat.sessionMenu')"
        class="flex size-11 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground"
        @click="emit('openMenu')"
      >
        <AppIcon name="i-lucide-more-horizontal" class="size-5" />
      </button>
    </div>
  </header>
</template>
