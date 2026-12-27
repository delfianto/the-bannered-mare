<script setup lang="ts">
import type { Character } from "@/types/discover";
import CharacterCard from "./HomeCharacterCard.vue";

defineProps<{ characters: Character[] }>();
</script>

<template>
  <section>
    <div class="mb-4 flex flex-wrap items-center justify-between gap-2">
      <h2 class="font-story text-2xl">{{ $t("home.discoverCharacters") }}</h2>
      <RouterLink to="/characters" class="btn btn-ghost min-h-11">{{
        $t("home.browseAll")
      }}</RouterLink>
    </div>
    <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <CharacterCard
        v-for="character in characters.slice(0, 4)"
        :key="character.id"
        :character="character"
      />
    </div>
  </section>
</template>
