<script setup lang="ts">
import type { ComponentPublicInstance } from "vue";
import { useI18n } from "vue-i18n";
import type { useChatComposer } from "@/composables/useChatComposer";
import MoodChips from "./MoodChips.vue";
import ParchmentInput from "./ParchmentInput.vue";
import ReplySuggestions from "./ReplySuggestions.vue";

const props = defineProps<{
  composer: ReturnType<typeof useChatComposer>;
  personaName?: string;
  generating: boolean;
  suggesting: boolean;
}>();
const emit = defineEmits<{ send: [text: string]; stop: [] }>();
const { t } = useI18n();

const {
  draftText,
  showMoodChips,
  suggestionsOpen,
  pendingSuggestion,
  replySuggestions,
  toneChips,
  sceneTones,
  autoGenerateTones,
  toggleSuggestions,
  loadSuggestions,
  loadTones,
  handleToneSelect,
  acceptSuggestion,
  offerSuggestion,
} = props.composer;
function connectInput(instance: Element | ComponentPublicInstance | null) {
  props.composer.inputRef.value = instance as InstanceType<typeof ParchmentInput> | null;
}
</script>

<template>
  <!-- Input -->
  <ParchmentInput
    :ref="connectInput"
    v-model="draftText"
    :persona-name="personaName"
    :generating="generating"
    @send="emit('send', $event)"
    @stop="emit('stop')"
  >
    <template #tools>
      <button
        v-if="showMoodChips"
        class="btn btn-ghost min-h-11"
        :aria-expanded="suggestionsOpen"
        aria-controls="reply-suggestions"
        @click="toggleSuggestions"
      >
        {{ t("chat.suggest.button") }}
      </button>
    </template>
    <template #suggestions>
      <div
        v-if="showMoodChips"
        v-show="suggestionsOpen"
        id="reply-suggestions"
        class="max-h-[min(12rem,25dvh)] overflow-y-auto border-t py-2"
      >
        <div v-if="pendingSuggestion" class="flex flex-col gap-2">
          <p class="font-chat text-story wrap-anywhere">{{ pendingSuggestion }}</p>
          <div class="flex flex-wrap gap-2">
            <button
              class="btn btn-ghost"
              @click="acceptSuggestion(draftText.trimEnd() + '\n\n' + pendingSuggestion)"
            >
              {{ t("chat.insertSuggestion") }}
            </button>
            <button class="btn btn-ghost" @click="acceptSuggestion(pendingSuggestion)">
              {{ t("chat.replaceDraft") }}
            </button>
            <button class="btn btn-ghost" @click="pendingSuggestion = ''">
              {{ t("common.cancel") }}
            </button>
          </div>
        </div>

        <template v-else-if="replySuggestions.length">
          <ReplySuggestions
            :items="replySuggestions"
            :disabled="generating"
            @select="offerSuggestion"
          />
          <button
            class="text-3xs text-muted-foreground transition-colors hover:text-primary"
            @click="replySuggestions = []"
          >
            {{ $t("chat.suggest.back") }}
          </button>
        </template>

        <template v-else>
          <MoodChips :chips="toneChips" :disabled="suggesting" @select="handleToneSelect" />
          <div class="flex items-center gap-4">
            <button
              :disabled="suggesting"
              class="flex items-center gap-1.5 text-2xs font-medium text-muted-foreground transition-colors hover:text-primary disabled:opacity-50"
              @click="loadSuggestions"
            >
              <AppIcon
                :name="suggesting ? 'i-lucide-loader-circle' : 'i-lucide-sparkles'"
                class="size-3.5"
                :class="{ 'animate-spin': suggesting }"
              />
              {{ suggesting ? $t("chat.suggest.loading") : $t("chat.getSuggestions") }}
            </button>
            <button
              v-if="!autoGenerateTones || !sceneTones.length"
              :disabled="suggesting"
              class="flex items-center gap-1.5 text-2xs font-medium text-muted-foreground transition-colors hover:text-primary disabled:opacity-50"
              @click="loadTones"
            >
              <AppIcon name="i-lucide-drama" class="size-3.5" />
              {{ $t("chat.suggest.tones") }}
            </button>
          </div>
        </template>
      </div>
    </template>
  </ParchmentInput>
</template>
