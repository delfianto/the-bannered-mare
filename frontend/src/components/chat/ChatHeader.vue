<script setup lang="ts">
import { CHAT_PRESENTATIONS, type ChatPresentation } from "@/composables/useChatPresentation";

defineProps<{
  characterName: string;
  sessionTitle: string;
  personaName?: string;
  zen: boolean;
  talesExpanded: boolean;
  talesDockable: boolean;
  toolsExpanded: boolean;
  toolsModeless: boolean;
  focusExchange: boolean;
}>();

const presentation = defineModel<ChatPresentation>("presentation", { required: true });
const illustrated = defineModel<boolean>("illustrated", { required: true });

const emit = defineEmits<{
  toggleTales: [];
  toggleTools: [];
  toggleZen: [];
  toggleHistory: [];
}>();
</script>

<template>
  <header
    class="flex min-h-15.5 shrink-0 flex-wrap items-center gap-x-2 border-b bg-base-100/80 px-3 py-1.5 sm:px-5"
  >
    <button
      v-if="!zen"
      class="btn btn-ghost min-h-11 shrink-0"
      :aria-haspopup="talesDockable ? undefined : 'dialog'"
      :aria-expanded="talesDockable ? talesExpanded : undefined"
      @click="emit('toggleTales')"
    >
      {{ $t("nav.sessions") }}
    </button>

    <div class="min-w-0 flex-1" :class="zen ? '' : 'max-sm:order-first max-sm:ps-2'">
      <h1 class="truncate font-story text-xl leading-tight text-foreground" :title="sessionTitle">
        {{ sessionTitle }}
      </h1>
      <p class="truncate text-xs text-muted-foreground">
        {{ personaName ? $t("chat.writingAs", { name: personaName }) : characterName }}
      </p>
    </div>

    <div
      class="ms-auto flex max-w-full flex-wrap items-center justify-end gap-1"
      :class="{ 'max-sm:basis-full': !zen }"
    >
      <template v-if="!zen">
        <select
          v-model="presentation"
          :aria-label="$t('chat.presentation')"
          :title="$t('chat.presentation')"
          class="select select-ghost min-h-11 w-auto text-xs"
        >
          <option v-for="style in CHAT_PRESENTATIONS" :key="style" :value="style">
            {{ $t(`chat.${style}`) }}
          </option>
        </select>
        <button
          class="btn btn-ghost min-h-11 gap-1.5 px-2 text-xs"
          :class="{ 'bg-primary/10 text-primary': illustrated }"
          :aria-label="$t('chat.sceneArtToggle')"
          :title="$t('chat.sceneArtToggle')"
          :aria-pressed="illustrated"
          @click="illustrated = !illustrated"
        >
          <AppIcon name="i-lucide-image" class="size-4" />
          <span class="hidden sm:inline">{{ $t("chat.sceneArtToggle") }}</span>
        </button>
        <button
          class="btn btn-ghost min-h-11 min-w-11"
          :aria-label="$t(focusExchange ? 'chat.showHistory' : 'chat.focusExchange')"
          :title="$t(focusExchange ? 'chat.showHistory' : 'chat.focusExchange')"
          @click="emit('toggleHistory')"
        >
          <AppIcon :name="focusExchange ? 'i-lucide-list' : 'i-lucide-focus'" class="size-4" />
        </button>
        <button
          class="btn btn-ghost min-h-11 gap-1.5 px-2 text-xs"
          :aria-label="$t('chat.sceneTools')"
          :aria-expanded="toolsExpanded"
          :aria-haspopup="toolsModeless ? undefined : 'dialog'"
          @click="emit('toggleTools')"
        >
          <AppIcon name="i-lucide-book-open" class="size-4" />
          <span class="hidden sm:inline">{{ $t("chat.sceneTools") }}</span>
        </button>
      </template>
      <button class="btn btn-ghost min-h-11 px-2 text-xs" @click="emit('toggleZen')">
        {{ $t(zen ? "chat.exitZen" : "chat.zen") }}
      </button>
    </div>
  </header>
</template>
