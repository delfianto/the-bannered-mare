<script setup lang="ts">
import CharacterAvatar from "@/components/shared/CharacterAvatar.vue";
import { previewText } from "@/utils/characterPreview";
import { useRouter } from "vue-router";
import type { Character } from "@/types/discover";
import CharacterContextMenu from "./CharacterContextMenu.vue";

const props = defineProps<{
  character: Character;
  selectMode: boolean;
  selected: boolean;
}>();

const emit = defineEmits<{
  select: [id: string];
  contextAction: [action: string, id: string];
}>();

const router = useRouter();

function handleClick() {
  if (props.selectMode) {
    emit("select", props.character.id);
  } else {
    router.push(`/characters/${props.character.id}`);
  }
}
</script>

<template>
  <article class="group relative min-w-0 rounded-sm border bg-base-200">
    <button
      type="button"
      class="block w-full text-start"
      :aria-label="character.name"
      :aria-pressed="selectMode ? selected : undefined"
      @click="handleClick"
    >
      <span class="relative block aspect-3/4 overflow-hidden rounded-t-sm bg-primary/10">
        <CharacterAvatar
          :src="character.avatar_large || character.avatar"
          :name="character.name"
          class="size-full text-5xl"
          image-class="object-top motion-safe:transition-transform group-hover:scale-105"
        />
        <span
          v-if="selectMode"
          class="absolute start-3 top-3 flex size-7 items-center justify-center rounded border bg-base-100 text-primary"
        >
          <AppIcon v-if="selected" name="i-lucide-check" class="size-4" />
        </span>
      </span>
      <span class="block p-3">
        <span class="block font-story text-lg leading-tight wrap-anywhere">{{
          character.name
        }}</span>
        <span
          v-if="character.description || character.creator_notes"
          class="mt-1 line-clamp-2 text-xs text-muted-foreground wrap-anywhere"
          >{{ previewText(character) }}</span
        >
      </span>
    </button>
    <div v-if="!selectMode" class="absolute end-2 top-2 rounded bg-base-100/90">
      <CharacterContextMenu downward @action="emit('contextAction', $event, character.id)" />
    </div>
  </article>
</template>
