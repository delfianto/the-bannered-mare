<script setup lang="ts">
import type { components } from "@/api/schema";
defineProps<{
  preview: components["schemas"]["TemplatePreviewResponse"] | null;
  previewing: boolean;
}>();
const emit = defineEmits<{ preview: [] }>();
</script>
<template>
  <!-- Preview card -->
  <div class="rounded-xl border bg-base-200/50 p-5">
    <h2
      class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
    >
      {{ $t("connections.template.preview") }}
    </h2>
    <p class="mb-3 text-sm text-muted-foreground">
      {{ $t("connections.template.previewScope") }}
    </p>
    <button
      class="flex w-full items-center justify-center gap-2 rounded-lg border px-4 py-2.5 text-sm font-medium text-foreground transition-colors hover:bg-base-300"
      :disabled="previewing"
      @click="emit('preview')"
    >
      <AppIcon
        :name="previewing ? 'i-lucide-loader-2' : 'i-lucide-eye'"
        class="size-4"
        :class="{ 'animate-spin': previewing }"
      />
      {{ previewing ? $t("common.loading") : $t("connections.template.previewTemplate") }}
    </button>
    <div v-if="preview" class="mt-4 rounded-lg border border-border/50 bg-base-300/20 p-4">
      <pre class="font-mono text-xs leading-relaxed whitespace-pre-wrap text-foreground">{{
        preview.rendered
      }}</pre>
    </div>
  </div>
</template>
