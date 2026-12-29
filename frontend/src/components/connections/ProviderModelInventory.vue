<script setup lang="ts">
import { computed, onScopeDispose, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import type { useProvider } from "@/composables/useProvider";
import { useModels } from "@/composables/useModels";
import { useProviderModelFilter } from "@/composables/useProviderModelFilter";
import { useLocalModelManagement } from "@/composables/useLocalModelManagement";
import { timeAgo as timeAgoUtil } from "@/utils/date";
import ModelCreateModal from "./ModelCreateModal.vue";

const props = defineProps<{ controller: ReturnType<typeof useProvider> }>();
const { t } = useI18n();
const {
  provider,
  availableModels,
  modelsLoading,
  syncing,
  modelsError,
  pendingModelAction,
  searchResults,
  searchingModels,
  savingFilter,
  syncNow,
  searchModels,
  clearSearch,
  setModelFilter,
  loadModel,
  unloadModel,
  deleteModel,
} = props.controller;

const isLocalProvider = computed(
  () => provider.value?.provider_type === "ollama" || provider.value?.provider_type === "lmstudio",
);

const {
  models: persistedModels,
  hasMore: hasMorePersisted,
  error: registryError,
  loadPage: loadPersistedModels,
} = useModels({ pageSize: 100, autoLoad: false, append: true });
const checkingRegistry = ref(false);
let registryRevision = 0;
onScopeDispose(() => registryRevision++);

async function reloadPersistedModels() {
  const id = provider.value?.id;
  if (!id) return;
  const revision = ++registryRevision;
  checkingRegistry.value = true;
  let page = 1;
  do {
    await loadPersistedModels(page++, { provider_id: id });
  } while (revision === registryRevision && hasMorePersisted.value && !registryError.value);
  if (revision === registryRevision) checkingRegistry.value = false;
}

// A discovered identifier counts as persisted when some registry has a route
// binding it to *this* provider — models are registries now, so the match is
// against each registry's embedded routes rather than a flat provider_id.
function isPersisted(modelIdentifier: string): boolean {
  return persistedModels.value.some((m) =>
    m.routes.some(
      (r) => r.provider_id === provider.value?.id && r.model_identifier === modelIdentifier,
    ),
  );
}

// Model filter (search + allow-list chips) — see useProviderModelFilter.
const {
  modelSearchQuery,
  showSearchResults,
  allowedModels,
  isFiltered,
  onSearchInput,
  addToFilter,
  removeFromFilter,
  clearFilter,
} = useProviderModelFilter(provider, { searchModels, clearSearch, setModelFilter });

// Local-model runtime actions (Ollama/LM Studio) — see useLocalModelManagement.
const { handleSyncNow, handleLoadModel, handleUnloadModel, handleDeleteModel } =
  useLocalModelManagement(provider, {
    syncNow,
    loadModel,
    unloadModel,
    deleteModel,
    reloadPersisted: reloadPersistedModels,
  });

watch(() => provider.value?.id, reloadPersistedModels, { immediate: true });

function timeAgo(iso: string): string {
  return timeAgoUtil(iso, t);
}

function formatSize(bytes: number | null | undefined): string | null {
  if (!bytes) return null;
  const gb = bytes / 1024 ** 3;
  return `${gb.toFixed(1)} GB`;
}

// ── Add-as-Model modal (opens in place so cancelling leaves you here) ──
const showAddModel = ref(false);
const addModelPrefill = ref<
  | {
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
    }
  | undefined
>();

// Open the create form prefilled so the user can review detected capabilities and confirm.
function handleAddModel(m: {
  identifier: string;
  display_name?: string;
  max_context_length?: number | null;
  max_output_tokens?: number | null;
  supports_vision?: boolean | null;
  supports_reasoning?: boolean | null;
  supports_tools?: boolean | null;
  metadata_source?: string | null;
}) {
  if (!provider.value) return;
  addModelPrefill.value = {
    provider_id: provider.value.id,
    model_identifier: m.identifier,
    name: m.display_name || m.identifier,
    metadata: {
      max_context_length: m.max_context_length,
      max_output_tokens: m.max_output_tokens,
      supports_vision: m.supports_vision,
      supports_reasoning: m.supports_reasoning,
      supports_tools: m.supports_tools,
      metadata_source: m.metadata_source,
    },
  };
  showAddModel.value = true;
}

const openMenuModel = ref<string | null>(null);

function toggleMenu(identifier: string) {
  if (openMenuModel.value === identifier) {
    openMenuModel.value = null;
  } else {
    openMenuModel.value = identifier;
  }
}
</script>

<template>
  <!-- Available Models -->
  <div v-if="provider" class="rounded-xl border bg-base-200/50 p-5">
    <div class="mb-4 flex items-center justify-between">
      <div>
        <h2
          class="font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
        >
          {{ $t("connections.provider.availableModels") }}
        </h2>
        <p class="mt-0.5 text-3xs text-muted-foreground">
          {{
            provider.last_synced_at
              ? $t("connections.provider.lastSynced", {
                  time: timeAgo(provider.last_synced_at),
                })
              : $t("connections.provider.neverSynced")
          }}
        </p>
      </div>
      <button
        class="flex h-8 items-center gap-1.5 rounded-lg border px-3 text-xs font-medium text-foreground transition-colors hover:bg-base-300 disabled:pointer-events-none disabled:opacity-50"
        :disabled="syncing"
        @click="handleSyncNow"
      >
        <AppIcon
          :name="syncing ? 'i-lucide-loader-2' : 'i-lucide-refresh-cw'"
          class="size-3.5"
          :class="{ 'animate-spin': syncing }"
        />
        {{ syncing ? $t("connections.provider.syncing") : $t("connections.provider.syncNow") }}
      </button>
    </div>

    <!-- Model filter: search + chips narrow the list below (empty = show all) -->
    <div class="mb-4 space-y-2">
      <div class="relative">
        <AppIcon
          name="i-lucide-search"
          class="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
        />
        <input
          v-model="modelSearchQuery"
          type="text"
          :placeholder="$t('connections.provider.searchToFilter')"
          class="h-10 w-full rounded-lg border bg-base-300/40 pr-9 pl-9 font-mono text-sm text-foreground outline-none transition-all placeholder:font-sans placeholder:text-muted-foreground focus:border-primary/40 focus:focus-ring"
          @input="onSearchInput"
          @focus="modelSearchQuery && (showSearchResults = true)"
        />
        <AppIcon
          v-if="searchingModels"
          name="i-lucide-loader-2"
          class="absolute top-1/2 right-3 size-4 -translate-y-1/2 animate-spin text-muted-foreground"
        />

        <!-- Results dropdown -->
        <div
          v-if="showSearchResults && modelSearchQuery"
          class="absolute z-40 mt-1 w-full overflow-hidden rounded-lg border bg-base-200 shadow-lg"
        >
          <div class="fixed inset-0 -z-1" @click="showSearchResults = false" />
          <div
            v-if="searchingModels && searchResults.length === 0"
            class="px-3 py-2 text-xs text-muted-foreground"
          >
            {{ $t("connections.provider.searching") }}
          </div>
          <div
            v-else-if="searchResults.length === 0"
            class="px-3 py-2 text-xs text-muted-foreground"
          >
            {{ $t("connections.provider.noMatchingModels") }}
          </div>
          <ul v-else class="max-h-64 overflow-y-auto py-1">
            <li v-for="r in searchResults" :key="r.identifier">
              <button
                class="flex w-full items-center justify-between gap-2 px-3 py-1.5 text-left transition-colors hover:bg-base-300/60 disabled:cursor-not-allowed disabled:opacity-40"
                :disabled="isFiltered(r.identifier) || savingFilter"
                @click="addToFilter(r.identifier)"
              >
                <span class="min-w-0 truncate font-mono text-xs text-foreground">{{
                  r.identifier
                }}</span>
                <AppIcon
                  :name="isFiltered(r.identifier) ? 'i-lucide-check' : 'i-lucide-plus'"
                  class="size-3.5 shrink-0"
                  :class="isFiltered(r.identifier) ? 'text-success' : 'text-muted-foreground'"
                />
              </button>
            </li>
          </ul>
        </div>
      </div>

      <!-- Active filter chips -->
      <div v-if="allowedModels.length > 0" class="flex flex-wrap items-center gap-1.5">
        <span class="text-3xs tracking-wide text-muted-foreground uppercase">{{
          $t("connections.provider.filterLabel")
        }}</span>
        <span
          v-for="id in allowedModels"
          :key="id"
          class="inline-flex items-center gap-1 rounded-full bg-primary/10 py-0.5 pr-1 pl-2.5 text-2xs font-medium text-primary"
        >
          <span class="max-w-55 truncate font-mono">{{ id }}</span>
          <button
            class="flex size-4 items-center justify-center rounded-full transition-colors hover:bg-primary/20 disabled:opacity-50"
            :disabled="savingFilter"
            :aria-label="$t('connections.provider.removeFromFilter')"
            @click="removeFromFilter(id)"
          >
            <AppIcon name="i-lucide-x" class="size-3" />
          </button>
        </span>
        <button
          class="ml-1 text-3xs text-muted-foreground underline-offset-2 transition-colors hover:text-foreground hover:underline disabled:opacity-50"
          :disabled="savingFilter"
          @click="clearFilter"
        >
          {{ $t("connections.provider.clearAll") }}
        </button>
      </div>
      <p v-else class="text-3xs text-muted-foreground">
        {{ $t("connections.provider.noFilterSet") }}
      </p>
    </div>

    <div v-if="modelsLoading" class="flex justify-center py-6">
      <AppIcon name="i-lucide-loader-2" class="size-5 animate-spin text-muted-foreground" />
    </div>

    <div v-else-if="modelsError" class="flex flex-col items-center gap-2 py-6 text-center">
      <AppIcon name="i-lucide-alert-circle" class="size-5 text-error" />
      <p class="text-xs text-muted-foreground">{{ modelsError.message }}</p>
    </div>

    <div v-else-if="availableModels.length === 0" class="py-6 text-center">
      <p class="text-xs text-muted-foreground">
        {{
          allowedModels.length > 0
            ? $t("connections.provider.noModelsMatchFilter")
            : $t("connections.provider.noModelsOnServer")
        }}
      </p>
    </div>

    <ul v-else class="space-y-2">
      <li
        v-for="model in availableModels"
        :key="model.identifier"
        class="relative flex items-center justify-between rounded-lg bg-base-300/40 px-3 py-2"
      >
        <div class="min-w-0 pr-4">
          <p class="truncate text-sm text-foreground">{{ model.display_name }}</p>
          <p class="text-3xs text-muted-foreground">
            {{ [formatSize(model.size_bytes), model.quantization].filter(Boolean).join(" • ") }}
          </p>
        </div>
        <div class="flex shrink-0 items-center gap-2">
          <span
            v-if="isLocalProvider"
            class="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-3xs font-medium"
            :class="
              model.state === 'loaded' ? 'bg-success/10 text-success' : 'bg-warning/10 text-warning'
            "
          >
            <span
              class="size-1.5 rounded-full"
              :class="model.state === 'loaded' ? 'bg-success' : 'bg-warning'"
            />
            {{
              model.state === "loaded"
                ? $t("connections.provider.loaded")
                : $t("connections.provider.notLoaded")
            }}
          </span>

          <!-- Context Dropdown Menu -->
          <div class="relative">
            <button
              class="flex size-7 items-center justify-center rounded-md border text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground disabled:pointer-events-none disabled:opacity-50"
              :disabled="pendingModelAction === model.identifier"
              @click.stop="toggleMenu(model.identifier)"
            >
              <AppIcon
                v-if="pendingModelAction === model.identifier"
                name="i-lucide-loader-2"
                class="size-3.5 animate-spin"
              />
              <AppIcon v-else name="i-lucide-ellipsis-vertical" class="size-3.5" />
            </button>

            <Transition
              enter-active-class="transition duration-150 ease-out"
              enter-from-class="scale-95 opacity-0"
              enter-to-class="scale-100 opacity-100"
              leave-active-class="transition duration-100 ease-in"
              leave-from-class="scale-100 opacity-100"
              leave-to-class="scale-95 opacity-0"
            >
              <div
                v-if="openMenuModel === model.identifier"
                class="absolute top-full right-0 z-50 mt-1 w-44 origin-top-right rounded-lg border bg-base-200 py-1 shadow-lg"
              >
                <!-- Click outside handler overlay -->
                <div class="fixed inset-0 -z-1" @click.stop="openMenuModel = null" />

                <!-- Load / Unload option -->
                <button
                  v-if="isLocalProvider"
                  class="flex w-full items-center gap-2 px-3 py-1.5 text-xs text-base-content transition-colors hover:bg-base-300/60"
                  @click="
                    openMenuModel = null;
                    model.state === 'loaded'
                      ? handleUnloadModel(model.identifier)
                      : handleLoadModel(model.identifier);
                  "
                >
                  <AppIcon
                    :name="model.state === 'loaded' ? 'i-lucide-square' : 'i-lucide-play'"
                    class="size-3.5"
                  />
                  {{
                    model.state === "loaded"
                      ? $t("connections.provider.unloadModel")
                      : $t("connections.provider.loadModel")
                  }}
                </button>

                <!-- Add as model (opens the create form prefilled) -->
                <button
                  v-if="!isPersisted(model.identifier) && registryError"
                  class="btn btn-ghost btn-xs w-full"
                  @click="reloadPersistedModels"
                >
                  {{ $t("common.retry") }}
                </button>
                <button
                  v-else-if="!isPersisted(model.identifier)"
                  :disabled="checkingRegistry"
                  class="flex w-full items-center gap-2 px-3 py-1.5 text-xs text-base-content transition-colors hover:bg-base-300/60"
                  @click="
                    openMenuModel = null;
                    handleAddModel(model);
                  "
                >
                  <AppIcon name="i-lucide-plus" class="size-3.5" />
                  {{ $t(checkingRegistry ? "common.loading" : "connections.provider.addAsModel") }}
                </button>
                <div
                  v-else
                  class="flex w-full cursor-not-allowed items-center gap-2 px-3 py-1.5 text-xs text-muted-foreground/60"
                >
                  <AppIcon name="i-lucide-check" class="size-3.5 text-success" />
                  {{ $t("connections.provider.added") }}
                </div>

                <!-- Delete option (Ollama only) -->
                <button
                  v-if="provider.provider_type === 'ollama'"
                  class="flex w-full items-center gap-2 px-3 py-1.5 text-xs text-error transition-colors hover:bg-error/10"
                  @click="
                    openMenuModel = null;
                    handleDeleteModel(model.identifier);
                  "
                >
                  <AppIcon name="i-lucide-trash-2" class="size-3.5" />
                  {{ $t("connections.provider.deleteModelAction") }}
                </button>
              </div>
            </Transition>
          </div>
        </div>
      </li>
    </ul>
  </div>

  <!-- Add-as-Model create modal (opens in place; cancel stays on this page) -->
  <ModelCreateModal
    :show="showAddModel"
    :prefill="addModelPrefill"
    @close="showAddModel = false"
    @created="reloadPersistedModels"
  />
</template>
