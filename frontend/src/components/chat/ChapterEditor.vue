<script setup lang="ts">
import { ref } from "vue";
import type { Chapter, ChapterUpdate } from "@/composables/useChapters";

const props = defineProps<{ chapter?: Chapter; saving: boolean }>();
const emit = defineEmits<{ save: [update: ChapterUpdate] }>();
const title = ref(props.chapter?.chapter_title ?? "");
const location = ref(props.chapter?.chapter_location ?? "");
const time = ref(props.chapter?.chapter_time ?? "");

function submit() {
  if (!title.value.trim()) return;
  emit("save", {
    chapter_title: title.value,
    chapter_location: location.value,
    chapter_time: time.value,
  });
}
</script>

<template>
  <form class="space-y-4 p-4" @submit.prevent="submit">
    <label class="block text-sm">
      {{ $t("chat.chapterTitle") }}
      <input v-model="title" required maxlength="160" class="input mt-1 w-full" />
    </label>
    <label class="block text-sm">
      {{ $t("chat.chapterLocation") }}
      <input v-model="location" maxlength="120" class="input mt-1 w-full" />
    </label>
    <label class="block text-sm">
      {{ $t("chat.chapterTime") }}
      <input v-model="time" maxlength="120" class="input mt-1 w-full" />
    </label>
    <div class="flex flex-wrap gap-2">
      <button class="btn btn-primary" type="submit" :disabled="saving || !title.trim()">
        {{ $t("common.save") }}
      </button>
      <button
        v-if="chapter"
        type="button"
        class="btn btn-ghost"
        :disabled="saving"
        @click="emit('save', { chapter_title: null })"
      >
        {{ $t("chat.removeChapter") }}
      </button>
    </div>
  </form>
</template>
