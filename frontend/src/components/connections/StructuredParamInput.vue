<script setup lang="ts">
import { computed } from "vue";
import type { ParamSchema } from "@/types/params";

const props = defineProps<{ schema: ParamSchema }>();
const currentValue = defineModel<unknown>({ required: true });
const schemaType = computed(() => props.schema.type);
defineSlots<{
  field(props: {
    paramKey: string;
    schema: ParamSchema;
    modelValue: unknown;
    update: (value: unknown) => void;
  }): unknown;
}>();

// Tag input for list of strings
const tagItems = computed({
  get: () => (Array.isArray(currentValue.value) ? (currentValue.value as string[]) : []),
  set: (val) => {
    currentValue.value = val;
  },
});

function addTag(value: string) {
  const trimmed = value.trim();
  if (trimmed && !tagItems.value.includes(trimmed)) {
    tagItems.value = [...tagItems.value, trimmed];
  }
}

function removeTag(index: number) {
  const copy = [...tagItems.value];
  copy.splice(index, 1);
  tagItems.value = copy;
}

function handleTagKeydown(event: KeyboardEvent) {
  if (event.key === "Enter") {
    event.preventDefault();
    const target = event.target as HTMLInputElement;
    addTag(target.value);
    target.value = "";
  }
}

// List of objects
const listItems = computed({
  get: () =>
    Array.isArray(currentValue.value) ? (currentValue.value as Record<string, unknown>[]) : [],
  set: (val) => {
    currentValue.value = val;
  },
});

function updateListItem(index: number, val: Record<string, unknown>) {
  const copy = [...listItems.value];
  copy[index] = val;
  listItems.value = copy;
}

// Object properties
const objectValue = computed({
  get: () => {
    if (typeof currentValue.value === "object" && currentValue.value !== null) {
      return currentValue.value as Record<string, unknown>;
    }
    return {};
  },
  set: (val) => {
    currentValue.value = val;
  },
});

function updateObjectProp(key: string, val: unknown) {
  objectValue.value = { ...objectValue.value, [key]: val };
}
</script>
<template>
  <!-- List of strings (tag input) -->
  <template v-if="schemaType === 'list' && schema.item_schema?.type === 'string'">
    <div class="w-full space-y-2">
      <div class="flex flex-wrap gap-1.5">
        <span
          v-for="(tag, i) in tagItems"
          :key="i"
          class="inline-flex items-center gap-1 rounded-full bg-base-300 px-2.5 py-0.5 text-xs text-foreground"
        >
          {{ tag }}
          <button
            class="ml-0.5 text-muted-foreground hover:text-foreground"
            :aria-label="'Remove ' + tag"
            @click="removeTag(i)"
          >
            <AppIcon name="i-lucide-x" class="size-3" />
          </button>
        </span>
      </div>
      <input
        type="text"
        placeholder="Type and press Enter"
        class="h-9 w-full rounded-lg border bg-base-300/40 px-3 text-sm text-foreground transition-all outline-none placeholder:text-muted-foreground focus:border-primary/40 focus:focus-ring"
        @keydown="handleTagKeydown"
      />
    </div>
  </template>

  <!-- List of objects -->
  <template v-else-if="schemaType === 'list' && schema.item_schema?.type === 'object'">
    <div class="w-full space-y-3">
      <div
        v-for="(item, i) in listItems"
        :key="i"
        class="rounded-lg border border-border/50 bg-base-300/10 p-3"
      >
        <div class="mb-1 text-3xs font-medium text-muted-foreground uppercase">
          Item {{ i + 1 }}
        </div>
        <div class="space-y-2">
          <div
            v-for="(propSchema, propKey) in schema.item_schema.properties"
            :key="propKey"
            class="flex items-center justify-between gap-3"
          >
            <span class="shrink-0 font-mono text-xs text-muted-foreground">{{ propKey }}</span>
            <slot
              name="field"
              :param-key="String(propKey)"
              :schema="propSchema"
              :model-value="item?.[propKey]"
              :update="(val: unknown) => updateListItem(i, { ...item, [propKey]: val })"
            />
          </div>
        </div>
      </div>
    </div>
  </template>

  <!-- Object with properties -->
  <template v-else-if="schemaType === 'object' && schema.properties">
    <div class="w-full space-y-2">
      <div
        v-for="(propSchema, propKey) in schema.properties"
        :key="propKey"
        class="flex items-center justify-between gap-3"
      >
        <span class="shrink-0 font-mono text-xs text-muted-foreground">{{ propKey }}</span>
        <slot
          name="field"
          :param-key="String(propKey)"
          :schema="propSchema"
          :model-value="objectValue[String(propKey)]"
          :update="(val: unknown) => updateObjectProp(String(propKey), val)"
        />
      </div>
    </div>
  </template>
</template>
