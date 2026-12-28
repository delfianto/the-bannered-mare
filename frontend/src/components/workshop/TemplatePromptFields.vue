<script setup lang="ts">
defineProps<{ componentOrder: string[] }>();
const systemPrompt = defineModel<string>("systemPrompt", { required: true });
const componentsEnabled = defineModel<Record<string, boolean>>("componentsEnabled", {
  required: true,
});

function toggleComponent(key: string) {
  componentsEnabled.value = { ...componentsEnabled.value, [key]: !componentsEnabled.value[key] };
}

function humanize(str: string): string {
  return str.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
</script>
<template>
  <!-- System Template card -->
  <div class="rounded-xl border bg-base-200/50 p-5">
    <h2
      class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
    >
      {{ $t("connections.template.systemTemplate") }}
    </h2>
    <textarea
      v-model="systemPrompt"
      rows="8"
      :placeholder="$t('connections.template.systemTemplatePlaceholder')"
      class="min-h-50 w-full rounded-lg border bg-base-300/40 px-4 py-3 font-mono text-sm text-foreground transition-all outline-none placeholder:text-muted-foreground focus:border-primary/40 focus:focus-ring"
    />
    <p class="mt-2 text-2xs text-muted-foreground/60">
      {{ $t("connections.template.systemTemplateHint") }}
    </p>
  </div>

  <!-- Component Ordering card -->
  <div class="rounded-xl border bg-base-200/50 p-5">
    <h2
      class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
    >
      {{ $t("connections.template.components") }}
    </h2>
    <div v-if="componentOrder.length > 0" class="space-y-2">
      <div
        v-for="component in componentOrder"
        :key="component"
        class="flex items-center justify-between rounded-lg border border-border/50 bg-base-300/20 px-4 py-3"
      >
        <div class="flex items-center gap-3">
          <AppIcon name="i-lucide-grip-vertical" class="size-4 text-muted-foreground/40" />
          <span class="text-sm text-foreground">{{ humanize(component) }}</span>
        </div>
        <AppToggle
          :model-value="componentsEnabled[component]"
          :aria-label="component"
          @change="toggleComponent(component)"
        />
      </div>
    </div>
    <p v-else class="text-sm text-muted-foreground">
      {{ $t("connections.template.noComponents") }}
    </p>
  </div>
</template>
