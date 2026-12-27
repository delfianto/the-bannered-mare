<script setup lang="ts">
import { ref, computed, nextTick } from "vue";

defineProps<{
  disabled?: boolean;
  generating?: boolean;
}>();

const emit = defineEmits<{
  send: [message: string];
  stop: [];
}>();

const value = ref("");
const focused = ref(false);
const textareaRef = ref<HTMLTextAreaElement | null>(null);

const canSend = computed(() => value.value.trim().length > 0);

// Prefill the composer (e.g. with an impersonated draft) and focus it so the
// user can edit before sending.
function setDraft(text: string) {
  value.value = text;
  void nextTick(() => {
    const el = textareaRef.value;
    if (!el) return;
    el.focus();
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 140) + "px";
  });
}

defineExpose({ setDraft });

function handleInput(e: Event) {
  const el = e.target as HTMLTextAreaElement;
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 140) + "px";
}

function handleSend() {
  const trimmed = value.value.trim();
  if (!trimmed) return;
  emit("send", trimmed);
  value.value = "";
  if (textareaRef.value) {
    textareaRef.value.style.height = "auto";
  }
}

function handleKeyDown(e: KeyboardEvent) {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    handleSend();
  }
}
</script>

<template>
  <div
    class="mx-auto w-full max-w-(--chat-max-width,72rem) px-3 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-4"
  >
    <div
      class="relative flex items-center gap-2 rounded-xl border bg-base-200 px-4 py-3 transition-all duration-300"
      :class="
        focused
          ? 'border-primary/40 shadow-[0_0_0_3px_var(--color-primary)/0.1,0_2px_16px_var(--color-primary)/0.08]'
          : 'border-border shadow-[0_1px_4px_var(--color-foreground)/0.04]'
      "
    >
      <!-- Quill icon -->
      <div class="hidden shrink-0 sm:block">
        <AppIcon
          name="i-lucide-pen-tool"
          class="size-5 transition-colors duration-300"
          :class="focused ? 'text-primary' : 'text-muted-foreground'"
        />
      </div>

      <!-- Textarea -->
      <textarea
        ref="textareaRef"
        v-model="value"
        :placeholder="$t('chat.inputPlaceholder')"
        rows="1"
        class="max-h-35 min-w-0 flex-1 resize-none bg-transparent text-sm leading-relaxed text-foreground outline-none placeholder:text-muted-foreground"
        :disabled="disabled || generating"
        @input="handleInput"
        @focus="focused = true"
        @blur="focused = false"
        @keydown="handleKeyDown"
      />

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
        class="flex size-11 shrink-0 items-center justify-center rounded-full transition-all duration-200 active:scale-0.92"
        :class="
          canSend && !disabled
            ? 'bg-primary text-primary-content shadow-sm hover:shadow-[0_2px_12px_var(--color-primary)/0.3]'
            : 'cursor-not-allowed bg-base-300 text-muted-foreground'
        "
        @click="handleSend"
      >
        <AppIcon name="i-lucide-arrow-up" class="size-4" />
      </button>
    </div>

    <p class="mt-2 hidden text-center text-3xs pointer-fine:block text-muted-foreground opacity-60">
      {{ $t("chat.inputHint") }}
    </p>
  </div>
</template>
