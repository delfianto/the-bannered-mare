<script setup lang="ts">
import { reactive, computed } from "vue";
import { useI18n } from "vue-i18n";
import type { components } from "@/api/schema";

type ModelCreate = components["schemas"]["ModelCreate"];
type ProviderResponse = components["schemas"]["ProviderResponse"];

const { t } = useI18n();

const props = defineProps<{
  providers: ProviderResponse[];
  prefill?: {
    provider_id?: string;
    model_identifier?: string;
    name?: string;
    metadata?: {
      max_context_length?: number | null;
      max_output_tokens?: number | null;
      supports_vision?: boolean | null;
      supports_reasoning?: boolean | null;
      supports_tools?: boolean | null;
      metadata_source?: string | null;
    };
  };
  saving?: boolean;
}>();

const detectedBadges = computed(() => {
  const m = props.prefill?.metadata;
  if (!m) return [];
  const badges: string[] = [];
  if (m.max_context_length) badges.push(`${Math.round(m.max_context_length / 1000)}k ctx`);
  if (m.max_output_tokens) badges.push(`${Math.round(m.max_output_tokens / 1000)}k out`);
  if (m.supports_vision) badges.push("Vision");
  if (m.supports_reasoning) badges.push("Reasoning");
  if (m.supports_tools) badges.push("Tools");
  return badges;
});

const emit = defineEmits<{
  submit: [payload: ModelCreate];
  cancel: [];
}>();

const form = reactive({
  name: props.prefill?.name || "",
  model_identifier: props.prefill?.model_identifier || "",
  provider_id: props.prefill?.provider_id || "",
  enabled: true,
});

const providerItems = computed(() =>
  props.providers
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((p) => ({ label: p.name, value: p.id })),
);
const providerName = computed(
  () =>
    props.providers.find((p) => p.id === form.provider_id)?.name ||
    t("connections.model.selectProvider"),
);
const identifierHint = computed(
  () => props.providers.find((p) => p.id === form.provider_id)?.identifier_hint || "",
);

const canCreate = computed(
  () => !!form.name.trim() && !!form.model_identifier.trim() && !!form.provider_id,
);

function toggleEnabled() {
  form.enabled = !form.enabled;
}

function onSubmit() {
  if (!canCreate.value) return;
  emit("submit", {
    display_name: form.name.trim(),
    enabled: form.enabled,
    routes: [
      {
        provider_id: form.provider_id,
        model_identifier: form.model_identifier.trim(),
        enabled: true,
      },
    ],
  });
}
</script>

<template>
  <div class="space-y-4">
    <label class="block">
      <span class="mb-1 block text-xs font-medium text-muted-foreground">{{
        $t("connections.model.name")
      }}</span>
      <input
        v-model="form.name"
        type="text"
        :placeholder="$t('connections.model.namePlaceholder')"
        class="w-full rounded-lg border bg-base-100 px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground/50 focus:ring-1 focus:ring-primary focus:outline-none"
      />
    </label>

    <div>
      <span class="mb-1 block text-xs font-medium text-muted-foreground">{{
        $t("connections.model.provider")
      }}</span>
      <SelectMenu v-model="form.provider_id" :items="providerItems" value-key="value">
        <button
          type="button"
          class="flex h-10 w-full items-center justify-between gap-1.5 rounded-lg border bg-base-100 px-3 text-sm text-foreground outline-none"
        >
          <span class="truncate">{{ providerName }}</span>
          <AppIcon name="i-lucide-chevron-down" class="size-4 shrink-0 text-muted-foreground" />
        </button>
      </SelectMenu>
    </div>

    <label class="block">
      <span class="mb-1 block text-xs font-medium text-muted-foreground">{{
        $t("connections.model.identifier")
      }}</span>
      <input
        v-model="form.model_identifier"
        type="text"
        :placeholder="$t('connections.model.identifierPlaceholder')"
        class="w-full rounded-lg border bg-base-100 px-3 py-2 font-mono text-sm text-foreground placeholder:font-sans placeholder:text-muted-foreground/50 focus:ring-1 focus:ring-primary focus:outline-none"
      />
      <p v-if="identifierHint" class="mt-1 text-xs text-muted-foreground/70">
        {{ identifierHint }}
      </p>
    </label>

    <div
      v-if="detectedBadges.length > 0"
      class="flex flex-wrap items-center gap-1.5 rounded-lg border bg-base-200/60 px-3 py-2 text-xs"
    >
      <span class="text-muted-foreground">{{ $t("connections.model.detectedMetadata") }}</span>
      <span
        v-for="badge in detectedBadges"
        :key="badge"
        class="rounded-full bg-info/10 px-2 py-0.5 font-mono text-2xs text-info"
      >
        {{ badge }}
      </span>
      <span
        v-if="prefill?.metadata?.metadata_source"
        class="ml-auto font-mono text-3xs text-muted-foreground"
      >
        {{ prefill.metadata.metadata_source }}
      </span>
    </div>

    <div class="flex items-center justify-between rounded-lg border bg-base-100 px-3 py-2.5">
      <span class="text-sm text-muted-foreground">{{ $t("connections.model.enabled") }}</span>
      <AppToggle :model-value="form.enabled" aria-label="Enabled" @change="toggleEnabled" />
    </div>

    <div class="flex items-center gap-3 pt-1">
      <button
        class="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-content transition-colors hover:bg-primary/90 disabled:opacity-50"
        :disabled="saving || !canCreate"
        @click="onSubmit"
      >
        {{ saving ? $t("connections.model.creating") : $t("connections.model.createModel") }}
      </button>
      <button
        class="rounded-lg border px-4 py-2 text-sm text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground"
        @click="$emit('cancel')"
      >
        {{ $t("common.cancel") }}
      </button>
    </div>
  </div>
</template>
