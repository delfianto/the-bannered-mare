<script setup lang="ts">
import { computed } from "vue";
import { recoverPersonaPortrait } from "@/utils/avatar";

const props = defineProps<{
  artwork?: string;
  characterPortrait?: string;
  characterName: string;
  playerPortrait?: string;
  playerName: string;
  portraitWidth: number;
}>();

const portraits = computed(() =>
  [
    { side: "start", name: props.characterName, src: props.characterPortrait },
    { side: "end", name: props.playerName, src: props.playerPortrait },
  ].filter(({ src }) => src),
);

function hideFailedImage(event: Event) {
  (event.currentTarget as HTMLImageElement).style.visibility = "hidden";
}

function recoverCastPortrait(event: Event, side: string) {
  if (side === "end") recoverPersonaPortrait(event.currentTarget as HTMLImageElement);
  else hideFailedImage(event);
}
</script>

<template>
  <section class="shrink-0" :aria-label="$t('chat.sceneArtToggle')">
    <div
      aria-hidden="true"
      class="pointer-events-none absolute inset-0 -z-10 overflow-hidden bg-base-200"
    >
      <img
        v-if="artwork"
        :key="artwork"
        :src="artwork"
        alt=""
        class="absolute inset-0 size-full object-cover"
        @error="hideFailedImage"
      />
      <div
        class="absolute inset-0 bg-linear-to-t from-base-300/75 via-base-100/15 to-base-100/35"
      />
      <div
        class="absolute inset-y-0 start-1/2 w-[min(100%,calc(var(--chat-surface-width,var(--chat-max-width,32rem))+2.5rem))] bg-base-100/94 ltr:-translate-x-1/2 rtl:translate-x-1/2"
      />
      <template v-if="portraitWidth">
        <img
          v-for="{ side, src } in portraits"
          :key="`${side}-${src}`"
          :src="src"
          alt=""
          class="absolute bottom-5 aspect-3/4 max-h-[calc(100%-6rem)] rounded-t-full rounded-b-xl border border-base-content/15 object-cover object-top shadow-xl"
          :class="side === 'start' ? 'start-4' : 'end-4'"
          :style="{ width: `${portraitWidth}px` }"
          @error="recoverCastPortrait($event, side)"
        />
      </template>
    </div>

    <div
      v-if="!portraitWidth && portraits.length"
      class="relative isolate mx-auto flex max-w-(--chat-max-width,32rem) flex-wrap justify-between gap-2 overflow-hidden border-b px-3 py-1.5"
    >
      <template v-if="artwork">
        <img
          :key="artwork"
          :src="artwork"
          alt=""
          class="absolute inset-0 -z-20 size-full object-cover object-[center_35%]"
          @error="hideFailedImage"
        />
        <div aria-hidden="true" class="absolute inset-0 -z-10 bg-base-100/90" />
      </template>
      <div
        v-for="{ side, name, src } in portraits"
        :key="side"
        class="flex min-w-0 items-center gap-2"
        :class="side === 'end' ? 'flex-row-reverse text-end' : ''"
      >
        <img
          :key="src"
          :src="src"
          alt=""
          class="aspect-square w-11 shrink-0 rounded-md border object-cover object-top"
          @error="recoverCastPortrait($event, side)"
        />
        <span class="text-xs font-medium wrap-anywhere">{{ name }}</span>
      </div>
    </div>
  </section>
</template>
