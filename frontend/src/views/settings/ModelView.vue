<script setup lang="ts">
import { reactive, onMounted, watch, computed, provide } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter, useRoute } from "vue-router";
import { useModel } from "@/composables/useModel";
import { useConfirmAction } from "@/composables/useConfirmAction";
import { useSettingsStore } from "@/stores/settings";
import { useAppToast } from "@/composables/useToast";
import ModelInferenceParams from "@/components/connections/ModelInferenceParams.vue";
import AppTooltip from "@/components/shared/AppTooltip.vue";
import ModelIdentityFields from "@/components/connections/ModelIdentityFields.vue";
import { jsonParameterValidationKey } from "@/components/connections/jsonParameterValidation";
import ModelRoutes from "@/components/connections/ModelRoutes.vue";
import { formatDate } from "@/utils/date";
import { routeParam } from "@/utils/route";

const { t } = useI18n();
const router = useRouter();
const route = useRoute();
const {
  model,
  loading,
  saving,
  deleting,
  error,
  fetchModel,
  saveModel,
  deleteModel,
  addRoute,
  deleteRoute,
  setActiveRoute,
} = useModel();
const settingsStore = useSettingsStore();
const toast = useAppToast();

const form = reactive({
  display_name: "",
  enabled: true,
  parameters: {} as Record<string, unknown>,
});

const invalidParameters = reactive(new Set<string>());
provide(jsonParameterValidationKey, (id, invalid) => {
  if (invalid) invalidParameters.add(id);
  else invalidParameters.delete(id);
});

const modelId = computed(() => routeParam(route.params.id));
watch(modelId, fetchModel, { immediate: true });

onMounted(() => Promise.all([settingsStore.fetchProviders(), settingsStore.fetchParameterDocs()]));

function resetDraft(
  current: Pick<NonNullable<typeof model.value>, "display_name" | "enabled" | "parameters">,
) {
  form.display_name = current.display_name;
  form.enabled = current.enabled;
  form.parameters = current.parameters ? { ...current.parameters } : {};
}

watch(
  () => model.value?.id,
  () => {
    if (model.value) resetDraft(model.value);
  },
);

const resolvedCapabilities = computed(() => model.value?.resolved_capabilities ?? null);
const capabilityParameters = computed(() => {
  if (!resolvedCapabilities.value?.parameters) return {};
  return resolvedCapabilities.value.parameters as Record<string, any>;
});

function toggleEnabled() {
  form.enabled = !form.enabled;
}

function onUpdateParameters(params: Record<string, unknown>) {
  form.parameters = params;
}

function providerFor(id: string) {
  return settingsStore.providers.find((p) => p.id === id);
}
const routes = computed(() => model.value?.routes ?? []);
const activeRouteId = computed(() => model.value?.active_route_id ?? routes.value[0]?.id ?? null);
const activeRoute = computed(
  () => routes.value.find((r) => r.id === activeRouteId.value) ?? routes.value[0] ?? null,
);
const activeProvider = computed(() =>
  activeRoute.value ? providerFor(activeRoute.value.provider_id) : null,
);
const activeProviderName = computed(() => activeProvider.value?.name || "—");
const activeIdentifierStyle = computed(() => activeProvider.value?.identifier_style || "");
const activeIdentifierHint = computed(() => activeProvider.value?.identifier_hint || "");

async function handleSetActive(routeId: string) {
  if (!model.value || routeId === model.value.active_route_id) return;
  try {
    await setActiveRoute(model.value.id, routeId);
    toast.success(t("connections.model.toast.activeRouteUpdated"));
  } catch {
    toast.error(t("connections.model.toast.activeRouteFailed"));
  }
}

async function handleRemoveRoute(routeId: string) {
  if (!model.value) return;
  try {
    await deleteRoute(model.value.id, routeId);
    toast.success(t("connections.model.toast.routeRemoved"));
  } catch {
    toast.error(t("connections.model.toast.routeRemoveFailed"));
  }
}

async function handleAddRoute(providerId: string, identifier: string) {
  if (!model.value || saving.value) return false;
  try {
    await addRoute(model.value.id, { provider_id: providerId, model_identifier: identifier });
    toast.success(t("connections.model.toast.routeAdded"));
    return true;
  } catch {
    toast.error(t("connections.model.toast.routeAddFailed"));
    return false;
  }
}

async function handleSave() {
  if (!model.value || invalidParameters.size) return;
  const updates: Record<string, unknown> = {};
  if (form.display_name !== model.value.display_name) updates.display_name = form.display_name;
  if (form.enabled !== model.value.enabled) updates.enabled = form.enabled;
  if (JSON.stringify(form.parameters) !== JSON.stringify(model.value.parameters ?? {}))
    updates.parameters = form.parameters;

  if (Object.keys(updates).length === 0) {
    toast.info(t("connections.model.toast.noChanges"));
    return;
  }

  try {
    const id = model.value.id;
    const submittedDraft = JSON.stringify(form);
    const saved = await saveModel(id, updates);
    if (modelId.value !== id) return;
    if (JSON.stringify(form) === submittedDraft) resetDraft(saved);
    await fetchModel(id);
    toast.success(t("connections.model.toast.updated"));
  } catch {
    toast.error(t("connections.model.toast.saveFailed"));
  }
}

const { armed: confirmDelete, trigger: handleDelete } = useConfirmAction(async () => {
  if (!model.value) return;
  try {
    await deleteModel(model.value.id);
    toast.success(t("connections.model.toast.deleted"));
    router.push({ path: "/connections", query: { tab: "models" } });
  } catch {
    toast.error(t("connections.model.toast.deleteFailed"));
  }
});
</script>

<template>
  <div class="flex h-full flex-col overflow-hidden">
    <div
      v-if="loading"
      class="absolute inset-0 z-50 flex items-center justify-center bg-base-100/80 backdrop-blur-sm"
    >
      <div class="flex flex-col items-center gap-3">
        <AppIcon name="i-lucide-loader-2" class="size-6 animate-spin text-primary" />
        <span class="text-sm text-muted-foreground">{{ $t("common.loading") }}</span>
      </div>
    </div>

    <div v-if="error && !loading" class="flex flex-1 flex-col items-center justify-center gap-3">
      <AppIcon name="i-lucide-alert-circle" class="size-8 text-error" />
      <p class="text-sm text-muted-foreground">{{ error.message }}</p>
      <button
        class="rounded-lg border px-4 py-2 text-sm text-foreground transition-colors hover:bg-base-300"
        @click="router.back()"
      >
        {{ $t("common.goBack") }}
      </button>
    </div>

    <template v-if="model && model.id === modelId && !loading">
      <header
        class="z-20 flex h-15 shrink-0 items-center justify-between border-b bg-base-100/80 px-6 backdrop-blur-sm"
      >
        <div class="flex items-center gap-3">
          <button
            class="flex size-9 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground"
            :aria-label="$t('connections.model.backToModels')"
            @click="router.push({ path: '/connections', query: { tab: 'models' } })"
          >
            <AppIcon name="i-lucide-arrow-left" class="size-5" />
          </button>
          <div class="flex items-center gap-2">
            <div class="flex size-6 items-center justify-center rounded-md bg-primary">
              <AppIcon name="i-lucide-cpu" class="size-3.5 text-primary-content" />
            </div>
            <h1 class="font-story text-base font-semibold tracking-wider text-foreground">
              {{ $t("connections.model.editTitle") }}
            </h1>
          </div>
        </div>

        <div class="flex items-center gap-2">
          <button
            class="flex h-9 items-center gap-2 rounded-lg border px-4 text-sm font-medium transition-colors"
            :class="
              confirmDelete
                ? 'border-error bg-error/10 text-error'
                : 'border-error/30 text-error hover:bg-error/10'
            "
            :disabled="deleting"
            @click="handleDelete"
          >
            <AppIcon
              :name="deleting ? 'i-lucide-loader-2' : 'i-lucide-trash-2'"
              class="size-4"
              :class="{ 'animate-spin': deleting }"
            />
            {{
              deleting
                ? $t("common.deleting")
                : confirmDelete
                  ? $t("common.deleteConfirm")
                  : $t("common.delete")
            }}
          </button>

          <button
            class="flex h-9 items-center gap-2 rounded-lg bg-primary px-5 text-sm font-medium text-primary-content shadow-sm transition-all hover:shadow-[0_2px_12px_var(--color-primary)/0.3] active:scale-0.96"
            :disabled="saving || invalidParameters.size > 0"
            @click="handleSave"
          >
            <AppIcon
              :name="saving ? 'i-lucide-loader-2' : 'i-lucide-save'"
              class="size-4"
              :class="{ 'animate-spin': saving }"
            />
            {{ saving ? $t("common.saving") : $t("common.save") }}
          </button>
        </div>
      </header>

      <div class="flex-1 overflow-y-auto p-6">
        <div class="mx-auto grid max-w-6xl gap-6 lg:grid-cols-5">
          <div class="space-y-6 lg:col-span-3">
            <ModelIdentityFields
              v-model:display-name="form.display_name"
              :original-identifier="model.original_identifier"
              :archetype-name="resolvedCapabilities?.name"
              :metadata-source="resolvedCapabilities?.metadata_source"
            />

            <ModelRoutes
              :key="model.id"
              :routes="routes"
              :active-route-id="activeRouteId"
              :providers="settingsStore.providers"
              :saving="saving"
              :add-route="handleAddRoute"
              @activate="handleSetActive"
              @remove="handleRemoveRoute"
            />

            <div class="rounded-xl border bg-base-200/50 p-5">
              <h2
                class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
              >
                {{ $t("connections.model.inferenceParams") }}
              </h2>
              <ModelInferenceParams
                :family-parameters="capabilityParameters"
                :model-parameters="form.parameters"
                :parameter-docs="settingsStore.parameterDocs"
                @update:model-parameters="onUpdateParameters"
              />
            </div>
          </div>

          <div class="space-y-6 lg:col-span-2">
            <div class="rounded-xl border bg-base-200/50 p-5">
              <h2
                class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
              >
                {{ $t("connections.model.metadata") }}
              </h2>
              <div class="space-y-3">
                <div class="flex items-center justify-between">
                  <span class="text-sm text-muted-foreground">{{
                    $t("connections.model.enabled")
                  }}</span>
                  <AppToggle
                    :model-value="form.enabled"
                    aria-label="Enabled"
                    @change="toggleEnabled"
                  />
                </div>

                <div class="h-px bg-border/50" />

                <div class="flex items-center justify-between">
                  <span class="text-sm text-muted-foreground">{{
                    $t("connections.model.routeVia")
                  }}</span>
                  <div class="flex items-center gap-1.5">
                    <span class="text-sm text-foreground">{{ activeProviderName }}</span>
                    <span
                      class="size-2 rounded-full"
                      :class="model.provider_enabled ? 'bg-success' : 'bg-error'"
                    />
                  </div>
                </div>

                <div v-if="activeIdentifierStyle" class="flex items-center justify-between">
                  <span class="text-sm text-muted-foreground">{{
                    $t("connections.model.identifierFormat")
                  }}</span>
                  <AppTooltip :text="activeIdentifierHint" side="left" wide>
                    <span
                      class="rounded-md border bg-base-300/40 px-2 py-0.5 font-mono text-xs text-foreground"
                    >
                      {{ activeIdentifierStyle }}
                    </span>
                  </AppTooltip>
                </div>

                <template v-if="resolvedCapabilities">
                  <div class="h-px bg-border/50" />
                  <div class="space-y-2 text-xs">
                    <div class="flex justify-between">
                      <span class="text-muted-foreground">Context window</span>
                      <span class="font-mono text-foreground">{{
                        resolvedCapabilities.context_window?.toLocaleString() ?? "Unknown"
                      }}</span>
                    </div>
                    <div class="flex justify-between">
                      <span class="text-muted-foreground">Max output</span>
                      <span class="font-mono text-foreground">{{
                        resolvedCapabilities.max_output_tokens?.toLocaleString() ?? "Unknown"
                      }}</span>
                    </div>
                    <div class="flex justify-between">
                      <span class="text-muted-foreground">Reasoning</span>
                      <span class="font-mono text-foreground">{{
                        resolvedCapabilities.reasoning_mode
                      }}</span>
                    </div>
                    <div class="flex justify-between">
                      <span class="text-muted-foreground">Vision</span>
                      <span class="text-foreground">{{
                        resolvedCapabilities.supports_vision ? "Yes" : "No"
                      }}</span>
                    </div>
                  </div>
                </template>

                <div class="border-t border-border/50 pt-3">
                  <div class="space-y-1.5 text-2xs text-muted-foreground/60">
                    <div class="flex justify-between">
                      <span>{{ $t("connections.model.created") }}</span>
                      <span>{{ formatDate(model.created_at) }}</span>
                    </div>
                    <div class="flex justify-between">
                      <span>{{ $t("connections.model.updated") }}</span>
                      <span>{{ formatDate(model.updated_at) }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
