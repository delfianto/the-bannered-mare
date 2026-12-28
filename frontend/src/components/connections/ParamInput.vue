<script setup lang="ts">
import { computed } from "vue";
import StructuredParamInput from "./StructuredParamInput.vue";
import JsonParamInput from "./JsonParamInput.vue";
import type { ParamSchema } from "@/types/params";

const props = defineProps<{
  paramKey: string;
  schema: ParamSchema;
  modelValue: unknown;
  layout?: "horizontal" | "vertical";
}>();

const emit = defineEmits<{
  "update:modelValue": [value: unknown];
}>();

const layout = computed(() => props.layout || "horizontal");

const currentValue = computed({
  get: () => props.modelValue,
  set: (val) => emit("update:modelValue", val),
});

const schemaType = computed(() => props.schema?.type || "string");

const isEnabledDisabledEnum = computed(
  () =>
    schemaType.value === "enum" &&
    props.schema?.str_values?.length === 2 &&
    props.schema.str_values.includes("enabled") &&
    props.schema.str_values.includes("disabled"),
);

const hasRange = computed(
  () => props.schema?.min_value !== undefined && props.schema?.max_value !== undefined,
);

const step = computed(() => (schemaType.value === "float" ? 0.01 : 1));

const numberValue = computed({
  get: () => {
    const v = currentValue.value;
    return typeof v === "number" ? v : ((props.schema?.default as number | undefined) ?? 0);
  },
  set: (val) => {
    const num = typeof val === "string" ? parseFloat(val) : val;
    if (!isNaN(num)) {
      currentValue.value = schemaType.value === "int" ? Math.round(num) : num;
    }
  },
});

const boolValue = computed({
  get: () => !!currentValue.value,
  set: (val) => {
    currentValue.value = val;
  },
});

const enabledDisabledValue = computed({
  get: () => currentValue.value === "enabled",
  set: (val) => {
    currentValue.value = val ? "enabled" : "disabled";
  },
});

const stringValue = computed({
  get: () => (typeof currentValue.value === "string" ? currentValue.value : ""),
  set: (val) => {
    currentValue.value = val;
  },
});

const selectValue = computed({
  get: () =>
    currentValue.value != null
      ? String(currentValue.value)
      : props.schema?.default != null
        ? String(props.schema.default)
        : "",
  set: (val) => {
    currentValue.value = val;
  },
});

// Enum values are stored as raw API tokens (e.g. "MEDIA_RESOLUTION_HIGH",
// "BLOCK_MEDIUM_AND_ABOVE", "minimal") but shown human-friendly: strip the known
// API prefix, de-underscore, and sentence-case — keeping the raw value as the
// stored value. A few tiers read better with an explicit label.
const ENUM_LABEL_OVERRIDES: Record<string, string> = { xhigh: "Extra High" };

function humanizeEnumValue(v: string): string {
  if (v in ENUM_LABEL_OVERRIDES) return ENUM_LABEL_OVERRIDES[v];
  const cleaned = v
    .replace(/^(MEDIA_RESOLUTION|HARM_CATEGORY|HARM_BLOCK_THRESHOLD)_/, "")
    .replace(/_/g, " ")
    .trim()
    .toLowerCase();
  return cleaned ? cleaned.charAt(0).toUpperCase() + cleaned.slice(1) : v;
}

const enumItems = computed(() =>
  ((props.schema?.str_values as string[] | undefined) || []).map((v) => ({
    label: humanizeEnumValue(v),
    value: v,
  })),
);

const selectLabel = computed(() => (selectValue.value ? humanizeEnumValue(selectValue.value) : ""));
</script>

<template>
  <!-- Boolean toggle -->
  <template v-if="schemaType === 'boolean'">
    <AppToggle v-model="boolValue" :aria-label="paramKey" />
  </template>

  <!-- Enabled/Disabled enum as toggle -->
  <template v-else-if="isEnabledDisabledEnum">
    <AppToggle v-model="enabledDisabledValue" :aria-label="paramKey" />
  </template>

  <!-- Enum select -->
  <template v-else-if="schemaType === 'enum'">
    <SelectMenu
      v-model="selectValue"
      :items="enumItems"
      value-key="value"
      :search-input="false"
      :class="layout === 'horizontal' ? 'max-w-56' : 'w-full'"
    >
      <button
        class="flex h-9 items-center justify-between gap-2 rounded-lg border bg-base-300/40 px-3 text-sm text-foreground transition-all outline-none hover:border-muted-foreground/30"
        :class="layout === 'horizontal' ? 'w-56' : 'w-full'"
      >
        <span class="truncate">{{ selectLabel || "Select..." }}</span>
        <AppIcon name="i-lucide-chevron-down" class="size-3.5 shrink-0 text-muted-foreground" />
      </button>
    </SelectMenu>
  </template>

  <!-- Number with range slider -->
  <template v-else-if="(schemaType === 'int' || schemaType === 'float') && hasRange">
    <div class="flex items-center gap-3" :class="layout === 'horizontal' ? 'max-w-70' : 'w-full'">
      <input
        type="range"
        :min="schema.min_value"
        :max="schema.max_value"
        :step="step"
        :value="numberValue"
        class="param-slider h-2 w-full cursor-pointer"
        @input="numberValue = parseFloat(($event.target as HTMLInputElement).value)"
      />
      <input
        type="number"
        :min="schema.min_value"
        :max="schema.max_value"
        :step="step"
        :value="numberValue"
        class="h-9 w-22.5 shrink-0 rounded-lg border bg-base-300/40 px-3 text-center font-mono text-sm text-foreground transition-all outline-none focus:border-primary/40 focus:focus-ring"
        @input="numberValue = parseFloat(($event.target as HTMLInputElement).value)"
      />
    </div>
  </template>

  <!-- Number without range -->
  <template v-else-if="schemaType === 'int' || schemaType === 'float'">
    <input
      type="number"
      :step="step"
      :min="schema.min_value"
      :max="schema.max_value"
      :value="numberValue"
      class="h-9 rounded-lg border bg-base-300/40 px-3 font-mono text-sm text-foreground transition-all outline-none focus:border-primary/40 focus:focus-ring"
      :class="layout === 'horizontal' ? 'w-30' : 'w-full'"
      @input="numberValue = parseFloat(($event.target as HTMLInputElement).value)"
    />
  </template>

  <!-- String -->
  <template v-else-if="schemaType === 'string'">
    <textarea
      v-if="layout === 'vertical'"
      v-model="stringValue"
      rows="3"
      class="w-full rounded-lg border bg-base-300/40 px-4 py-3 text-sm text-foreground transition-all outline-none placeholder:text-muted-foreground focus:border-primary/40 focus:focus-ring"
    />
    <input
      v-else
      v-model="stringValue"
      type="text"
      class="h-9 max-w-70 rounded-lg border bg-base-300/40 px-3 text-sm text-foreground transition-all outline-none focus:border-primary/40 focus:focus-ring"
    />
  </template>

  <StructuredParamInput
    v-else-if="
      (schemaType === 'list' &&
        (schema.item_schema?.type === 'string' || schema.item_schema?.type === 'object')) ||
      (schemaType === 'object' && schema.properties)
    "
    v-model="currentValue"
    :schema="schema"
  >
    <template #field="{ paramKey: key, schema: childSchema, modelValue: value, update }">
      <ParamInput
        :param-key="key"
        :schema="childSchema"
        :model-value="value"
        layout="horizontal"
        @update:model-value="update"
      />
    </template>
  </StructuredParamInput>

  <JsonParamInput
    v-else-if="schemaType === 'json'"
    v-model="currentValue"
    :param-key="paramKey"
    :layout="layout"
  />

  <!-- Fallback -->
  <template v-else>
    <span class="text-xs text-muted-foreground">Unsupported type: {{ schemaType }}</span>
  </template>
</template>

<style scoped>
.param-slider {
  -webkit-appearance: none;
  appearance: none;
  background: transparent;
  border-radius: 9999px;
}

/* Track */
.param-slider::-webkit-slider-runnable-track {
  height: 6px;
  border-radius: 9999px;
  background: color-mix(in oklab, var(--color-base-content) 22%, transparent);
}

.param-slider::-moz-range-track {
  height: 6px;
  border-radius: 9999px;
  background: color-mix(in oklab, var(--color-base-content) 22%, transparent);
}

/* Thumb */
.param-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--color-primary);
  margin-top: -5px;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2);
}

.param-slider::-moz-range-thumb {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--color-primary);
  border: none;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2);
}

.param-slider:focus {
  outline: none;
}
</style>
