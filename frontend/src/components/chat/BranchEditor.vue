<script setup lang="ts">
import { ref } from "vue";
import type { Message } from "@/types/chat";
import type { components } from "@/api/schema";
import NarrativeText from "./NarrativeText.vue";

type Alternative = components["schemas"]["AlternativeResponse"];
type BranchRequest = components["schemas"]["ChatBranchCreate"];

defineProps<{
  sourceTitle: string;
  passage: Message;
  alternatives: Alternative[];
  creating: boolean;
}>();
const emit = defineEmits<{ create: [body: BranchRequest] }>();
const title = ref("");
const selected = ref("");
</script>

<template>
  <form
    class="space-y-4 p-4"
    @submit.prevent="
      emit('create', { title, message_id: passage.id, alternative_id: selected || undefined })
    "
  >
    <p class="font-story text-lg">{{ sourceTitle }}</p>
    <label class="block text-sm">
      {{ $t("chat.branchTitle") }}
      <input v-model="title" required maxlength="200" class="input mt-1 w-full" />
    </label>
    <label v-if="alternatives.length > 1" class="block text-sm">
      {{ $t("chat.alternatives") }}
      <select v-model="selected" class="select mt-1 w-full" :aria-label="$t('chat.alternatives')">
        <option value="">{{ $t("chat.activePassage") }}</option>
        <option v-for="alternative in alternatives" :key="alternative.id" :value="alternative.id">
          {{ $t("chat.alternativeNumber", { number: alternative.ordinal + 1 }) }}
        </option>
      </select>
    </label>
    <div class="max-h-56 overflow-auto border-s-2 border-primary/30 ps-3">
      <NarrativeText
        :content="alternatives.find((item) => item.id === selected)?.content ?? passage.content"
      />
    </div>
    <button class="btn btn-primary" type="submit" :disabled="creating || !title.trim()">
      {{ $t("chat.createBranch") }}
    </button>
  </form>
</template>
