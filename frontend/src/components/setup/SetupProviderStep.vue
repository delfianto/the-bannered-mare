<script setup lang="ts">
import { useSetupProviderReadiness } from "@/composables/useSetupProviderReadiness";

const emit = defineEmits<{ next: []; skip: [] }>();
const { localProviders, cloudProviders, providersLoading, localStatus } =
  useSetupProviderReadiness();

const providerTypeIcons: Record<string, string> = {
  openai: "i-lucide-bot",
  anthropic: "i-lucide-brain",
  google: "i-lucide-sparkles",
  ollama: "i-lucide-server",
  openrouter: "i-lucide-route",
  arliai: "i-lucide-flame",
  xai: "i-lucide-zap",
  lmstudio: "i-lucide-cpu",
  custom: "i-lucide-settings",
};
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border bg-base-200/50 p-5">
      <h2
        class="mb-3 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
      >
        {{ $t("setup.localProviders") }}
      </h2>
      <div v-if="providersLoading" class="flex justify-center py-4">
        <AppIcon name="i-lucide-loader-2" class="size-5 animate-spin text-muted-foreground" />
      </div>
      <div v-else-if="localProviders.length === 0" class="text-xs text-muted-foreground">
        {{ $t("setup.noLocalProviders") }}
      </div>
      <ul v-else class="space-y-2">
        <li
          v-for="provider in localProviders"
          :key="provider.id"
          class="flex items-center justify-between rounded-lg bg-base-300/40 px-3 py-2.5"
        >
          <span class="flex items-center gap-2 text-sm text-foreground">
            <AppIcon
              :name="providerTypeIcons[provider.provider_type] || 'i-lucide-settings'"
              class="size-4 text-muted-foreground"
            />
            {{ provider.name }}
          </span>
          <span
            v-if="localStatus[provider.id]?.loading"
            class="flex items-center gap-1.5 text-xs text-muted-foreground"
          >
            <AppIcon name="i-lucide-loader-2" class="size-3.5 animate-spin" />
            {{ $t("setup.checking") }}
          </span>
          <span
            v-else-if="localStatus[provider.id]?.reachable"
            class="inline-flex items-center gap-1.5 rounded-full bg-success/10 px-2.5 py-0.5 text-xs font-medium text-success"
          >
            <span class="size-1.5 rounded-full bg-success" />
            {{ $t("setup.modelsFound", { count: localStatus[provider.id]?.modelCount ?? 0 }) }}
          </span>
          <span
            v-else
            class="inline-flex items-center gap-1.5 rounded-full bg-warning/10 px-2.5 py-0.5 text-xs font-medium text-warning"
          >
            <span class="size-1.5 rounded-full bg-warning" />
            {{ $t("setup.notReachable") }}
          </span>
        </li>
      </ul>
    </div>

    <div class="rounded-xl border bg-base-200/50 p-5">
      <h2
        class="mb-3 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
      >
        {{ $t("setup.cloudProviders") }}
      </h2>
      <ul class="space-y-2">
        <li
          v-for="provider in cloudProviders"
          :key="provider.id"
          class="flex items-center justify-between rounded-lg bg-base-300/40 px-3 py-2.5"
        >
          <span class="flex items-center gap-2 text-sm text-foreground">
            <AppIcon
              :name="providerTypeIcons[provider.provider_type] || 'i-lucide-settings'"
              class="size-4 text-muted-foreground"
            />
            {{ provider.name }}
          </span>
          <span
            class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium"
            :class="
              provider.api_key_configured
                ? 'bg-success/10 text-success'
                : 'bg-warning/10 text-warning'
            "
          >
            <span
              class="size-1.5 rounded-full"
              :class="provider.api_key_configured ? 'bg-success' : 'bg-warning'"
            />
            {{
              provider.api_key_configured
                ? $t("setup.keyConfigured")
                : $t("setup.setEnvVar", { envVar: provider.env_var_name })
            }}
          </span>
        </li>
      </ul>
    </div>

    <div class="flex items-center justify-between">
      <button
        class="text-xs text-muted-foreground underline-offset-2 hover:text-foreground hover:underline"
        @click="emit('skip')"
      >
        {{ $t("setup.doManually") }}
      </button>
      <button
        class="flex h-9 items-center gap-2 rounded-lg bg-primary px-5 text-sm font-medium text-primary-content shadow-sm transition-all hover:shadow-[0_2px_12px_var(--color-primary)/0.3]"
        @click="emit('next')"
      >
        {{ $t("setup.next") }}
        <AppIcon name="i-lucide-arrow-right" class="size-4" />
      </button>
    </div>
  </div>
</template>
