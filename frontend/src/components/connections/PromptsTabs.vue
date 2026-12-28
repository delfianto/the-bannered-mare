<script setup lang="ts">
defineProps<{
  activeTab: string;
}>();

const emit = defineEmits<{
  change: [tab: string];
}>();

const tabs = [
  { id: "templates", label: "connections.tabs.templates", icon: "i-lucide-file-text" },
  { id: "fragments", label: "connections.tabs.fragments", icon: "i-lucide-puzzle" },
];
</script>

<template>
  <div class="shrink-0 border-b bg-base-100/60">
    <div class="flex flex-wrap items-center gap-1 px-3 sm:px-8">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        class="relative flex items-center gap-2 px-2 py-3 sm:px-5 text-sm font-medium transition-colors"
        :class="
          activeTab === tab.id ? 'text-foreground' : 'text-muted-foreground hover:text-foreground'
        "
        :aria-pressed="activeTab === tab.id"
        @click="emit('change', tab.id)"
      >
        <AppIcon :name="tab.icon" class="size-4" />
        <span class="font-story tracking-wide">{{ $t(tab.label) }}</span>
        <span
          v-if="activeTab === tab.id"
          class="absolute inset-x-2 bottom-0 h-0.5 rounded-full bg-primary transition-all"
        />
      </button>
    </div>
  </div>
</template>
