<script setup lang="ts">
import { computed, ref } from "vue";
import type { Chat } from "@/types/chat";
import type { Character } from "@/types/discover";

const props = defineProps<{ sessions: Chat[]; characters: Character[] }>();
const query = ref("");
const term = computed(() => query.value.trim().toLowerCase());
const tales = computed(() =>
  props.sessions
    .filter((tale) =>
      [tale.title, tale.character.name].some((value) => value?.toLowerCase().includes(term.value)),
    )
    .slice(0, 5),
);
const cast = computed(() =>
  props.characters
    .filter((character) => character.name.toLowerCase().includes(term.value))
    .slice(0, 5),
);
</script>

<template>
  <div role="search" class="min-w-0">
    <label class="flex min-h-11 items-center gap-2 border-b">
      <AppIcon name="i-lucide-search" class="size-4 shrink-0 text-muted-foreground" />
      <input
        v-model="query"
        type="search"
        :placeholder="$t('home.searchLoaded')"
        :aria-label="$t('home.searchLoaded')"
        autocomplete="off"
        class="min-w-0 flex-1 bg-transparent text-sm"
      />
    </label>
    <ul v-if="term" class="border-b py-2 text-sm" aria-live="polite">
      <li v-for="tale in tales" :key="tale.id">
        <RouterLink
          :to="{ name: 'chat', params: { chatId: tale.id } }"
          class="block py-2 hover:underline"
        >
          {{ tale.title || $t("chat.untitled") }} · {{ tale.character.name }}
        </RouterLink>
      </li>
      <li v-for="character in cast" :key="character.id">
        <RouterLink
          :to="{ name: 'character-detail', params: { id: character.id } }"
          class="block py-2 hover:underline"
        >
          {{ character.name }}
        </RouterLink>
      </li>
      <li v-if="!tales.length && !cast.length" class="py-2 text-muted-foreground">
        {{ $t("home.noSearchMatches") }}
      </li>
    </ul>
  </div>
</template>
