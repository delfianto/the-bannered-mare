<script setup lang="ts">
defineProps<{
  artwork?: string;
  portrait?: string;
  portraitWidth: number;
  characterName: string;
  title: string;
  historyOpen: boolean;
}>();

defineEmits<{ toggleHistory: [] }>();

function hideFailedImage(event: Event) {
  (event.currentTarget as HTMLImageElement).style.display = "none";
}
</script>

<template>
  <section class="shrink-0" :aria-label="title">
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
        class="absolute inset-y-0 start-1/2 w-[min(100%,calc(var(--chat-max-width,32rem)+2.5rem))] ltr:-translate-x-1/2 rtl:translate-x-1/2"
        :class="
          !artwork
            ? 'bg-base-100/80'
            : portraitWidth
              ? 'bg-base-100/92'
              : 'bg-linear-to-b from-base-100/70 via-base-100/94 via-20% to-base-100/96'
        "
      />
      <img
        v-if="portrait && portraitWidth"
        :key="portrait"
        :src="portrait"
        alt=""
        class="absolute bottom-5 start-4 aspect-3/4 max-h-[calc(100%-6rem)] rounded-t-full rounded-b-xl border border-base-content/15 object-cover object-top shadow-xl"
        :style="{ width: `${portraitWidth}px` }"
        @error="hideFailedImage"
      />
    </div>

    <div
      class="relative isolate mx-auto flex min-h-13 max-w-(--chat-max-width,32rem) flex-wrap items-center justify-between gap-x-3 overflow-hidden border-b px-3 py-1.5 sm:px-2"
    >
      <template v-if="artwork && !portraitWidth">
        <img
          :key="artwork"
          :src="artwork"
          alt=""
          class="absolute inset-0 -z-20 size-full object-cover object-[center_35%]"
          @error="hideFailedImage"
        />
        <div
          aria-hidden="true"
          class="absolute inset-0 -z-10 bg-linear-to-r from-base-100/90 via-base-100/80 to-base-100/85"
        />
      </template>
      <div class="flex min-w-0 flex-1 items-center gap-3">
        <img
          v-if="portrait && !portraitWidth"
          :key="portrait"
          :src="portrait"
          alt=""
          class="aspect-4/3 w-22 shrink-0 rounded-md border border-base-content/15 object-cover object-[center_25%] sm:w-26"
          @error="hideFailedImage"
        />
        <p class="min-w-0 font-story text-lg leading-tight wrap-anywhere">{{ characterName }}</p>
      </div>
      <button
        class="btn btn-ghost ms-auto min-h-11 px-2 text-xs"
        :aria-expanded="historyOpen"
        @click="$emit('toggleHistory')"
      >
        {{ $t(historyOpen ? "chat.focusExchange" : "chat.showHistory") }}
      </button>
    </div>
  </section>
</template>
