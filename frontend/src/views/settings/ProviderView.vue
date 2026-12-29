<script setup lang="ts">
import { reactive, onMounted, watch, computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter, useRoute } from "vue-router";
import { useProvider } from "@/composables/useProvider";
import { useAppToast } from "@/composables/useToast";
import { formatDate } from "@/utils/date";
import { routeParam } from "@/utils/route";
import ProviderModelInventory from "@/components/connections/ProviderModelInventory.vue";
import anthropicIcon from "@/assets/icons/anthropic.svg";
import googleIcon from "@/assets/icons/google.svg";
import ollamaIcon from "@/assets/icons/ollama.svg";
import openaiIcon from "@/assets/icons/openai.svg";
import openrouterIcon from "@/assets/icons/openrouter.svg";
import xaiIcon from "@/assets/icons/xai.svg";
import otherIcon from "@/assets/icons/other.svg";

const router = useRouter();
const route = useRoute();
const { t } = useI18n();
const providerController = useProvider();
const { provider, loading, saving, error, fetchProvider, saveProvider, fetchAvailableModels } =
  providerController;
const toast = useAppToast();

// Local providers (Ollama/LM Studio) have no API-key env var, so a green
// "configured" or an amber warning both mislead — show a neutral "No key needed".
const apiKeyStatus = computed(() => {
  const p = provider.value;
  if (p && !p.env_var_name) {
    return {
      label: t("connections.provider.noKeyNeeded"),
      badge: "bg-base-300 text-muted-foreground",
      dot: "bg-muted-foreground/50",
    };
  }
  return p?.api_key_configured
    ? {
        label: t("connections.provider.keyConfigured"),
        badge: "bg-success/10 text-success",
        dot: "bg-success",
      }
    : {
        label: t("connections.provider.keyNotSet"),
        badge: "bg-warning/10 text-warning",
        dot: "bg-warning",
      };
});

const providerIcons: Record<string, string> = {
  openai: openaiIcon,
  anthropic: anthropicIcon,
  google: googleIcon,
  ollama: ollamaIcon,
  openrouter: openrouterIcon,
  xai: xaiIcon,
  custom: otherIcon,
};

function getIcon(providerType: string): string {
  return providerIcons[providerType] || otherIcon;
}

const form = reactive({
  name: "",
  base_url: "",
  enabled: true,
});

onMounted(async () => {
  const id = routeParam(route.params.id);
  await Promise.all([fetchProvider(id), fetchAvailableModels(id)]);
});

watch(provider, (p) => {
  if (p) {
    form.name = p.name;
    form.base_url = p.base_url || "";
    form.enabled = p.enabled;
  }
});

function toggleEnabled() {
  form.enabled = !form.enabled;
}

async function handleSave() {
  if (!provider.value) return;
  const updates: Record<string, unknown> = {};
  if (form.name !== provider.value.name) updates.name = form.name;
  if (form.base_url !== (provider.value.base_url || "")) updates.base_url = form.base_url || null;
  if (form.enabled !== provider.value.enabled) updates.enabled = form.enabled;

  if (Object.keys(updates).length === 0) {
    toast.info(t("connections.provider.toast.noChanges"));
    return;
  }

  try {
    await saveProvider(provider.value.id, updates);
    toast.success(t("connections.provider.toast.updated"));
  } catch (e) {
    toast.error(t("connections.provider.toast.saveFailed"));
  }
}
</script>

<template>
  <div class="flex h-full flex-col overflow-hidden">
    <!-- Loading overlay -->
    <div
      v-if="loading"
      class="absolute inset-0 z-50 flex items-center justify-center bg-base-100/80 backdrop-blur-sm"
    >
      <div class="flex flex-col items-center gap-3">
        <AppIcon name="i-lucide-loader-2" class="size-6 animate-spin text-primary" />
        <span class="text-sm text-muted-foreground">{{ $t("common.loading") }}</span>
      </div>
    </div>

    <!-- Error state -->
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

    <template v-if="provider && !loading">
      <!-- Header -->
      <header
        class="z-20 flex h-15 shrink-0 items-center justify-between border-b bg-base-100/80 px-6 backdrop-blur-sm"
      >
        <div class="flex items-center gap-3">
          <button
            class="flex size-9 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground"
            :aria-label="$t('connections.provider.backToProviders')"
            @click="router.push({ path: '/connections', query: { tab: 'providers' } })"
          >
            <AppIcon name="i-lucide-arrow-left" class="size-5" />
          </button>
          <div class="flex items-center gap-2">
            <div class="flex size-6 items-center justify-center rounded-md bg-primary">
              <AppIcon name="i-lucide-plug" class="size-3.5 text-primary-content" />
            </div>
            <h1 class="font-story text-base font-semibold tracking-wider text-foreground">
              {{ $t("connections.provider.editTitle") }}
            </h1>
          </div>
        </div>

        <button
          class="flex h-9 items-center gap-2 rounded-lg bg-primary px-5 text-sm font-medium text-primary-content shadow-sm transition-all hover:shadow-[0_2px_12px_var(--color-primary)/0.3] active:scale-0.96"
          :disabled="saving"
          @click="handleSave"
        >
          <AppIcon
            :name="saving ? 'i-lucide-loader-2' : 'i-lucide-save'"
            class="size-4"
            :class="{ 'animate-spin': saving }"
          />
          {{ saving ? $t("common.saving") : $t("common.save") }}
        </button>
      </header>

      <!-- Content -->
      <div class="flex-1 overflow-y-auto p-6">
        <div class="mx-auto max-w-2xl space-y-6">
          <!-- Main form card -->
          <div class="rounded-xl border bg-base-200/50 p-5">
            <!-- Provider type badge -->
            <div class="mb-5 flex items-center gap-3">
              <div class="flex size-10 items-center justify-center rounded-lg bg-base-300 p-2">
                <img
                  :src="getIcon(provider.provider_type)"
                  :alt="provider.provider_type"
                  class="size-full object-contain dark:invert"
                />
              </div>
              <div>
                <span
                  class="rounded-full bg-base-300 px-2.5 py-0.5 text-3xs font-medium tracking-wide text-foreground uppercase"
                >
                  {{ provider.provider_type }}
                </span>
                <p class="mt-0.5 text-3xs text-muted-foreground">
                  {{ $t("connections.provider.providerTypeReadonly") }}
                </p>
              </div>
            </div>

            <div class="space-y-4">
              <!-- Name -->
              <label class="block">
                <span
                  class="mb-1.5 block font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
                >
                  {{ $t("connections.provider.name") }}
                </span>
                <input
                  v-model="form.name"
                  type="text"
                  :placeholder="$t('connections.provider.namePlaceholder')"
                  class="input-field"
                />
              </label>

              <!-- Base URL -->
              <label class="block">
                <span
                  class="mb-1.5 block font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
                >
                  {{ $t("connections.provider.baseUrl") }}
                </span>
                <input
                  v-model="form.base_url"
                  type="text"
                  :placeholder="$t('connections.provider.baseUrlPlaceholder')"
                  class="input-field font-mono"
                />
              </label>

              <!-- Enabled toggle -->
              <div class="flex items-center justify-between">
                <label
                  class="font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
                >
                  {{ $t("connections.provider.enabled") }}
                </label>
                <AppToggle
                  :model-value="form.enabled"
                  :aria-label="$t('connections.provider.enabled')"
                  @change="toggleEnabled"
                />
              </div>
            </div>
          </div>

          <!-- API Key section -->
          <div class="rounded-xl border bg-base-200/50 p-5">
            <h2
              class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
            >
              {{ $t("connections.provider.apiKey") }}
            </h2>
            <div class="space-y-3">
              <div class="flex items-center justify-between">
                <span class="text-sm text-muted-foreground">{{
                  $t("connections.provider.envVar")
                }}</span>
                <code class="rounded bg-base-300 px-2 py-0.5 text-xs text-foreground">
                  {{ provider.env_var_name || $t("common.notAvailable") }}
                </code>
              </div>
              <div class="flex items-center justify-between">
                <span class="text-sm text-muted-foreground">{{ $t("common.status") }}</span>
                <span
                  class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium"
                  :class="apiKeyStatus.badge"
                >
                  <span class="size-1.5 rounded-full" :class="apiKeyStatus.dot" />
                  {{ apiKeyStatus.label }}
                </span>
              </div>
            </div>
          </div>

          <ProviderModelInventory :key="provider.id" :controller="providerController" />

          <!-- Timestamps -->
          <div class="flex items-center justify-between px-1 text-2xs text-muted-foreground/60">
            <span>{{ $t("common.created") }} {{ formatDate(provider.created_at) }}</span>
            <span>{{ $t("common.updated") }} {{ formatDate(provider.updated_at) }}</span>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
