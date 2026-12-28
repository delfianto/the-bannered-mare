<script setup lang="ts">
import { computed, ref } from "vue";

const props = defineProps<{
  src?: string | null;
  name: string;
  imageClass?: string;
}>();

const failedSrc = ref<string | null>();
const initials = computed(() =>
  props.name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => Array.from(part)[0])
    .join("")
    .toUpperCase(),
);
</script>

<template>
  <span class="relative inline-grid place-items-center overflow-hidden" aria-hidden="true">
    <img
      v-if="src && src !== failedSrc"
      :key="src"
      :src="src"
      :class="imageClass"
      alt=""
      loading="lazy"
      class="size-full object-cover"
      @error="failedSrc = src"
    />
    <span v-else class="grid size-full place-items-center bg-primary/15 font-story text-primary">
      {{ initials || "?" }}
    </span>
  </span>
</template>
