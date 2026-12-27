<script setup lang="ts">
import type { Character } from "@/types/discover";

defineProps<{ character: Character }>();
</script>

<template>
  <RouterLink
    :to="{ name: 'character-detail', params: { id: character.id } }"
    class="group block min-w-0 rounded-sm border bg-base-200 transition-colors hover:bg-base-300"
  >
    <div class="aspect-3/4 overflow-hidden bg-primary/10">
      <img
        v-if="character.avatar_large || character.avatar"
        :src="character.avatar_large || character.avatar || undefined"
        alt=""
        loading="lazy"
        class="size-full object-cover"
        @error="($event.currentTarget as HTMLImageElement).style.display = 'none'"
      />
    </div>
    <h3 class="p-3 font-story text-lg leading-tight wrap-anywhere group-hover:underline">
      {{ character.name }}
    </h3>
  </RouterLink>
</template>
