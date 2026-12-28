<script setup lang="ts">
import { ambientTracks, type AmbientTrack } from "@/composables/useAmbientSound";

defineProps<{ playing: boolean; loading: boolean; failed: boolean }>();
const track = defineModel<AmbientTrack>("track", { required: true });
const volume = defineModel<number>("volume", { required: true });
const muted = defineModel<boolean>("muted", { required: true });

defineEmits<{ play: []; stop: [] }>();
</script>

<template>
  <section class="space-y-3 border-t pt-4">
    <h3 class="font-story text-xl">{{ $t("chat.ambience.title") }}</h3>
    <label class="block text-sm">
      {{ $t("chat.ambience.sound") }}
      <select v-model="track" class="select mt-1 w-full">
        <option v-for="choice in ambientTracks" :key="choice" :value="choice">
          {{ $t(`chat.ambience.${choice}`) }}
        </option>
      </select>
    </label>
    <label class="block text-sm">
      {{ $t("chat.ambience.volume") }}
      <input v-model.number="volume" type="range" min="0" max="100" class="range mt-1 w-full" />
    </label>
    <div class="flex flex-wrap items-center gap-2">
      <button v-if="playing || loading" class="btn btn-ghost min-h-11" @click="$emit('stop')">
        {{ $t("chat.ambience.stop") }}
      </button>
      <button v-else class="btn btn-ghost min-h-11" @click="$emit('play')">
        {{ $t("chat.ambience.play") }}
      </button>
      <button class="btn btn-ghost min-h-11" :aria-pressed="muted" @click="muted = !muted">
        {{ $t(muted ? "chat.ambience.unmute" : "chat.ambience.mute") }}
      </button>
    </div>
    <p v-if="failed" role="alert" class="text-sm text-error">{{ $t("chat.ambience.failed") }}</p>
  </section>
</template>
