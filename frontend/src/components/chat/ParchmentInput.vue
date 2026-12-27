<script setup lang="ts">
import { ref, computed, watch, nextTick } from "vue";

const props = defineProps<{
  disabled?: boolean;
  generating?: boolean;
  personaName?: string;
}>();

const emit = defineEmits<{
  send: [message: string];
  stop: [];
}>();

const value = defineModel<string>({ default: "" });
const textareaRef = ref<HTMLTextAreaElement | null>(null);

const canSend = computed(() => value.value.trim().length > 0);

function focus() {
  void nextTick(() => textareaRef.value?.focus());
}

defineExpose({ focus });

watch(
  value,
  () => {
    const el = textareaRef.value;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 140) + "px";
  },
  { flush: "post" },
);

function handleSend() {
  if (!canSend.value || props.disabled || props.generating) return;
  emit("send", value.value.trim());
  value.value = "";
}

function handleKeyDown(e: KeyboardEvent) {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
    e.preventDefault();
    handleSend();
  }
}
</script>

<template>
  <div
    class="mx-auto w-full max-w-(--chat-max-width,72rem) px-3 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-4"
  >
    <div class="border-t border-primary/25 pt-2">
      <label v-if="personaName" for="story-draft" class="text-xs text-muted-foreground">
        {{ $t("chat.writingAs", { name: personaName }) }}
      </label>
      <textarea
        id="story-draft"
        ref="textareaRef"
        v-model="value"
        :placeholder="$t('chat.inputPlaceholder')"
        :aria-label="$t('chat.inputPlaceholder')"
        rows="2"
        class="block max-h-35 w-full resize-none rounded-sm bg-transparent px-1 py-1 font-chat text-story leading-relaxed text-foreground placeholder:text-muted-foreground"
        :disabled="disabled || generating"
        @keydown="handleKeyDown"
      />
      <div class="flex items-center justify-between gap-2">
        <div class="min-w-0"><slot name="tools" /></div>
        <!-- Stop button (while generating) — same slot as Send, morphed -->
        <button
          v-if="generating"
          :aria-label="$t('chat.stopGeneration')"
          class="flex size-11 shrink-0 items-center justify-center rounded-full bg-base-300 text-foreground shadow-sm transition-all duration-200 hover:bg-base-300/70 active:scale-0.92"
          @click="$emit('stop')"
        >
          <AppIcon name="i-lucide-square" class="size-3.5" />
        </button>

        <!-- Send button -->
        <button
          v-else
          :aria-label="$t('chat.sendMessage')"
          :disabled="!canSend || disabled"
          class="flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-full px-4 text-sm font-medium transition-all duration-200 active:scale-0.92"
          :class="
            canSend && !disabled
              ? 'bg-primary text-primary-content shadow-sm hover:shadow-[0_2px_12px_var(--color-primary)/0.3]'
              : 'cursor-not-allowed bg-base-300 text-muted-foreground'
          "
          @click="handleSend"
        >
          {{ $t("chat.sendLabel") }}
          <AppIcon name="i-lucide-arrow-up" class="size-4" />
        </button>
      </div>
      <slot name="suggestions" />
    </div>

    <p class="mt-2 hidden text-center text-3xs pointer-fine:block text-muted-foreground opacity-60">
      {{ $t("chat.inputHint") }}
    </p>
  </div>
</template>
