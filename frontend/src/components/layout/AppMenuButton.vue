<script setup lang="ts">
defineProps<{
  label: string;
  showLabel?: boolean;
  opensDialog?: boolean;
}>();
</script>

<template>
  <button
    type="button"
    :aria-label="label"
    :title="label"
    :aria-haspopup="opensDialog ? 'dialog' : undefined"
    class="inline-flex min-h-11 shrink-0 items-center gap-2 rounded-lg text-sm font-medium transition-colors hover:bg-base-300/60"
    :class="showLabel ? 'px-2.5' : 'justify-center'"
  >
    <span
      class="flex size-10 items-center justify-center rounded-full bg-primary text-primary-content"
    >
      <AppIcon name="i-lucide-flame" class="size-5" />
    </span>
    <span v-if="showLabel">{{ label }}</span>
  </button>
</template>
