<script setup lang="ts">
defineProps<{
  artwork?: string;
  portrait?: string;
  characterName: string;
  title: string;
  historyOpen: boolean;
}>();

defineEmits<{ toggleHistory: [] }>();
</script>

<template>
  <section
    class="relative isolate shrink-0 overflow-hidden border-b bg-base-300"
    :aria-label="title"
  >
    <img
      v-if="artwork"
      :key="artwork"
      :src="artwork"
      alt=""
      class="absolute inset-0 -z-20 size-full object-cover"
      @error="($event.currentTarget as HTMLImageElement).style.display = 'none'"
    />
    <div
      aria-hidden="true"
      class="absolute inset-0 -z-10 bg-linear-to-t from-base-100 via-base-100/70 to-base-100/10"
    />
    <div
      class="mx-auto flex max-w-(--chat-max-width,72rem) items-end gap-3 px-3 pt-4 pb-3 sm:gap-5 sm:px-5 sm:pt-7"
    >
      <img
        v-if="portrait"
        :key="portrait"
        :src="portrait"
        alt=""
        class="aspect-3/4 w-12 shrink-0 rounded-sm border object-cover object-top sm:w-20"
        @error="($event.currentTarget as HTMLImageElement).style.display = 'none'"
      />
      <div class="min-w-0 flex-1 text-foreground">
        <p class="text-xs wrap-anywhere">{{ characterName }}</p>
        <h1 class="font-story text-2xl leading-tight wrap-anywhere sm:text-4xl">{{ title }}</h1>
        <button
          class="btn btn-ghost min-h-11 px-0 text-sm"
          :aria-expanded="historyOpen"
          @click="$emit('toggleHistory')"
        >
          {{ $t(historyOpen ? "chat.focusExchange" : "chat.showHistory") }}
        </button>
      </div>
    </div>
  </section>
</template>
