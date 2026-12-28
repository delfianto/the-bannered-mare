<script setup lang="ts">
import { useTemplateRef } from "vue";

defineProps<{
  characterName: string;
  sessionTitle: string;
  personaName?: string;
  zen: boolean;
  talesExpanded: boolean;
  talesDockable: boolean;
  toolsExpanded: boolean;
  toolsDockable: boolean;
}>();

const toolsButton = useTemplateRef<HTMLButtonElement>("toolsButton");
defineExpose({ focusTools: () => toolsButton.value?.focus({ preventScroll: true }) });

const presentation = defineModel<string>("presentation", { required: true });

const emit = defineEmits<{
  toggleTales: [];
  toggleTools: [];
  toggleZen: [];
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
          <option value="chronicle">{{ $t("chat.chronicle") }}</option>
          <option value="dialogue">{{ $t("chat.dialogue") }}</option>
          <option value="cinematic">{{ $t("chat.cinematic") }}</option>
        </select>
        <button
          ref="toolsButton"
          class="btn btn-ghost min-h-11 gap-1.5 px-2 text-xs"
          :aria-label="$t('chat.sceneTools')"
          :aria-expanded="toolsExpanded"
          :aria-haspopup="toolsDockable ? undefined : 'dialog'"
          @click="emit('toggleTools')"
        >
          <AppIcon name="i-lucide-book-open" class="size-4" />
          {{ $t("chat.sceneTools") }}
        </button>
      </template>
      <button class="btn btn-ghost min-h-11 px-2 text-xs" @click="emit('toggleZen')">
        {{ $t(zen ? "chat.exitZen" : "chat.zen") }}
      </button>
    </div>
  </header>
</template>
