<script setup lang="ts">
import { inject, onBeforeUnmount, ref, useId, watch } from "vue";
import { jsonParameterValidationKey } from "./jsonParameterValidation";

defineProps<{ paramKey: string; layout: "horizontal" | "vertical" }>();
const model = defineModel<unknown>({ required: true });
const report = inject(jsonParameterValidationKey, undefined);
const errorId = useId();
const draft = ref(format(model.value));
const invalid = ref(false);

function format(value: unknown) {
  return JSON.stringify(value, null, 2) ?? "";
}

function update(event: Event) {
  draft.value = (event.target as HTMLTextAreaElement).value;
  let value: unknown;
  try {
    value = JSON.parse(draft.value);
  } catch {
    invalid.value = true;
    report?.(errorId, true);
    return;
  }
  invalid.value = false;
  report?.(errorId, false);
  model.value = value;
}

watch(model, (value) => {
  const formatted = format(value);
  // Keep the caret and the user's formatting when the parent echoes our value.
  if (!invalid.value && draft.value && format(JSON.parse(draft.value)) === formatted) return;
  draft.value = formatted;
  invalid.value = false;
  report?.(errorId, false);
});

onBeforeUnmount(() => report?.(errorId, false));
</script>

<template>
  <div :class="layout === 'horizontal' ? 'w-full max-w-75' : 'w-full'">
    <textarea
      :value="draft"
      rows="4"
      :aria-label="paramKey"
      :aria-invalid="invalid || undefined"
      :aria-describedby="invalid ? errorId : undefined"
      class="w-full rounded-lg border bg-base-300/40 px-4 py-3 font-mono text-xs text-foreground outline-none focus:border-primary/40 focus:focus-ring"
      @input="update"
    />
    <p v-if="invalid" :id="errorId" class="text-sm text-error" role="alert">
      {{ $t("connections.model.invalidJson") }}
    </p>
  </div>
</template>
