<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import type { components } from "@/api/schema";
import { providersForFamily } from "@/utils/modelProviderFilter";
import AppTooltip from "@/components/shared/AppTooltip.vue";

type Model = components["schemas"]["ModelResponse"];
const props = defineProps<{
  routes: Model["routes"];
  activeRouteId: string | null;
  familyId: string;
  family?: components["schemas"]["ModelFamilyResponse"] | null;
  providers: components["schemas"]["ProviderResponse"][];
  saving: boolean;
  addRoute: (providerId: string, identifier: string) => Promise<boolean>;
}>();

const emit = defineEmits<{ activate: [id: string]; remove: [id: string] }>();
const { t } = useI18n();

function providerName(id: string) {
  return props.providers.find((provider) => provider.id === id)?.name || id;
}

function identifierHintFor(id: string) {
  return props.providers.find((provider) => provider.id === id)?.identifier_hint || "";
}

// ── Add-route form (provider gated by the model's family) ──
const newRouteProviderId = ref("");
const newRouteIdentifier = ref("");

// Only providers the family supports AND the model doesn't already route through
// — a model has at most one route per provider.
const routeProviderItems = computed(() => {
  const usedProviderIds = new Set(props.routes.map((r) => r.provider_id));
  return providersForFamily(props.providers, props.family)
    .filter((p) => !usedProviderIds.has(p.id))
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((p) => ({ label: p.name, value: p.id }));
});
// Every supported provider already has a route → nothing left to add.
const allProvidersRouted = computed(
  () => !!props.familyId && props.routes.length > 0 && routeProviderItems.value.length === 0,
);
const newRouteProviderName = computed(
  () => providerName(newRouteProviderId.value) || t("connections.model.selectProvider"),
);
const newRouteHint = computed(() => identifierHintFor(newRouteProviderId.value));
const canAddRoute = computed(() => !!newRouteProviderId.value && !!newRouteIdentifier.value.trim());

// Drop a chosen provider the (possibly just-changed) family can no longer serve.
watch(
  () => props.familyId,
  () => {
    if (
      newRouteProviderId.value &&
      !routeProviderItems.value.some((i) => i.value === newRouteProviderId.value)
    ) {
      newRouteProviderId.value = "";
    }
  },
);

async function handleAddRoute() {
  if (!canAddRoute.value || props.saving) return;
  if (await props.addRoute(newRouteProviderId.value, newRouteIdentifier.value.trim())) {
    newRouteProviderId.value = "";
    newRouteIdentifier.value = "";
  }
}
</script>

<template>
  <!-- Routes card -->
  <div class="rounded-xl border bg-base-200/50 p-5">
    <h2
      class="mb-1 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
    >
      {{ $t("connections.model.routes") }}
    </h2>
    <p class="mb-4 text-xs text-muted-foreground/70">
      {{ $t("connections.model.routesHint") }}
    </p>

    <!-- Empty -->
    <p
      v-if="routes.length === 0"
      class="rounded-lg border border-dashed bg-base-300/20 px-4 py-6 text-center text-sm text-muted-foreground"
    >
      {{ $t("connections.model.noRoutes") }}
    </p>

    <!-- Route list: the checked radio is the active "Route via" target -->
    <fieldset v-else class="space-y-2">
      <legend class="sr-only">{{ $t("connections.model.routeVia") }}</legend>
      <div
        v-for="r in routes"
        :key="r.id"
        class="flex items-center gap-3 rounded-lg border bg-base-300/40 px-3 py-2.5"
        :class="r.id === activeRouteId ? 'border-primary/50' : ''"
      >
        <input
          type="radio"
          name="active-route"
          class="radio radio-sm radio-primary shrink-0"
          :checked="r.id === activeRouteId"
          :disabled="saving"
          :aria-label="$t('connections.model.routeVia')"
          @change="emit('activate', r.id)"
        />
        <div class="min-w-0 flex-1">
          <div class="flex items-center gap-2">
            <span class="text-sm font-medium text-foreground">{{
              providerName(r.provider_id)
            }}</span>
            <span
              v-if="r.id === activeRouteId"
              class="rounded-full bg-primary/10 px-1.5 py-0.5 text-3xs font-medium text-primary"
            >
              {{ $t("connections.model.activeRoute") }}
            </span>
          </div>
          <div class="flex items-center gap-1">
            <span class="truncate font-mono text-xs leading-none text-muted-foreground">{{
              r.model_identifier
            }}</span>
            <AppTooltip
              v-if="identifierHintFor(r.provider_id)"
              :text="identifierHintFor(r.provider_id)"
              side="top"
              wide
              class="inline-flex shrink-0 items-center"
            >
              <AppIcon
                name="i-lucide-info"
                class="size-3.5 text-muted-foreground/40 transition-colors hover:text-muted-foreground"
                :aria-label="$t('connections.model.identifierFormat')"
              />
            </AppTooltip>
          </div>
        </div>
        <button
          class="flex size-7 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-error/10 hover:text-error disabled:pointer-events-none disabled:opacity-40"
          :disabled="saving || routes.length === 1"
          :aria-label="$t('connections.model.removeRoute')"
          @click="emit('remove', r.id)"
        >
          <AppIcon name="i-lucide-trash-2" class="size-3.5" />
        </button>
      </div>
    </fieldset>

    <!-- Add route -->
    <div class="mt-4 border-t border-border/50 pt-4">
      <span
        class="mb-2 block font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
      >
        {{ $t("connections.model.addRoute") }}
      </span>
      <!-- Every supported provider already has a route — nothing to add. -->
      <p
        v-if="allProvidersRouted"
        class="rounded-lg border border-dashed bg-base-300/20 px-4 py-3 text-center text-xs text-muted-foreground"
      >
        {{ $t("connections.model.allProvidersRouted") }}
      </p>
      <template v-else>
        <div class="flex flex-col gap-2 sm:flex-row">
          <SelectMenu
            v-model="newRouteProviderId"
            :items="routeProviderItems"
            value-key="value"
            :search-input="false"
            class="sm:w-48"
            :disabled="!familyId"
          >
            <button
              class="flex h-10 w-full items-center justify-between gap-1.5 rounded-lg border bg-base-300/40 px-3 text-sm text-foreground outline-none disabled:cursor-not-allowed disabled:opacity-50"
              :disabled="!familyId"
            >
              <span class="truncate">{{ newRouteProviderName }}</span>
              <AppIcon name="i-lucide-chevron-down" class="size-4 shrink-0 text-muted-foreground" />
            </button>
          </SelectMenu>
          <input
            v-model="newRouteIdentifier"
            type="text"
            placeholder="e.g. deepseek/deepseek-v4-pro"
            class="h-10 min-w-0 flex-1 rounded-lg border bg-base-300/40 px-3 font-mono text-sm text-foreground outline-none transition-all placeholder:font-sans placeholder:text-muted-foreground focus:border-primary/40 focus:focus-ring"
            @keydown.enter="handleAddRoute"
          />
          <button
            class="flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-lg bg-primary px-4 text-sm font-medium text-primary-content transition-colors hover:bg-primary/90 disabled:opacity-50"
            :disabled="saving || !canAddRoute"
            @click="handleAddRoute"
          >
            <AppIcon name="i-lucide-plus" class="size-4" />
            {{ $t("connections.model.addRoute") }}
          </button>
        </div>
        <p v-if="newRouteHint" class="mt-1.5 text-xs text-muted-foreground/70">
          {{ newRouteHint }}
        </p>
      </template>
    </div>
  </div>
</template>
