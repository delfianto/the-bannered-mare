<script setup lang="ts">
import { useTemplateRef } from "vue";

defineProps<{ label: string; end?: boolean }>();
const emit = defineEmits<{ close: [] }>();
const dialog = useTemplateRef<HTMLDialogElement>("dialog");

function open() {
  dialog.value?.showModal();
}

function close() {
  dialog.value?.close();
}

defineExpose({ open, close });
</script>

<template>
  <Teleport to="body">
    <dialog
      ref="dialog"
      :aria-label="label"
      class="fixed inset-y-0 m-0 h-dvh max-h-none w-80 max-w-full bg-base-100 text-foreground shadow-xl backdrop:bg-black/50"
      :class="end ? 'end-0 start-auto' : 'start-0 end-auto'"
      @click.self="close"
      @close="emit('close')"
    >
      <div class="flex h-full min-h-0 flex-col overflow-auto">
        <header class="flex shrink-0 items-center justify-between border-b px-4">
          <h2 class="font-story text-xl">{{ label }}</h2>
          <button class="btn btn-ghost min-h-11" autofocus @click="close">
            {{ $t("common.close") }}
          </button>
        </header>
        <slot />
      </div>
    </dialog>
  </Teleport>
</template>
