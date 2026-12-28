<script setup lang="ts">
import { reactive, onMounted, watch, computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter, useRoute } from "vue-router";
import { usePreset } from "@/composables/usePreset";
import { useConfirmAction } from "@/composables/useConfirmAction";
import { useAppToast } from "@/composables/useToast";
import { formatDate } from "@/utils/date";
import { routeParam } from "@/utils/route";
const router = useRouter();
const route = useRoute();
const {
  preset,
  loading,
  saving,
  deleting,
  error,
  fetchPreset,
  savePreset,
  deletePreset,
  setDefault,
} = usePreset();
const toast = useAppToast();
const { t } = useI18n();

const form = reactive({
  name: "",
  description: "",
  is_default: false,
  parameters: [] as { key: string; value: string | number }[],
});

onMounted(async () => {
  const id = routeParam(route.params.id);
  await fetchPreset(id);
});

watch(preset, (p) => {
  if (p) {
    form.name = p.name;
    form.description = p.description || "";
    form.is_default = p.is_default;
    form.parameters = p.parameters
      ? Object.entries(p.parameters).map(([key, value]) => ({
          key,
          value: formatParameter(value),
        }))
      : [];
  }
});

const parameterCount = computed(() => form.parameters.length);

function toggleDefault() {
  form.is_default = !form.is_default;
}

function addParameter() {
  form.parameters.push({ key: "", value: "" });
}

function removeParameter(index: number) {
  form.parameters.splice(index, 1);
}

function formatParameter(value: unknown): string {
  return typeof value === "string" ? value : (JSON.stringify(value) ?? "");
}

function parametersToObject(): Record<string, unknown> {
  const obj: Record<string, unknown> = {};
  const original = preset.value?.parameters ?? {};
  for (const param of form.parameters) {
    const key = param.key.trim();
    if (!key) continue;
    const text = String(param.value);
    // Keep untouched values typed, including numeric-looking strings.
    if (Object.hasOwn(original, key) && formatParameter(original[key]) === text) {
      obj[key] = original[key];
      continue;
    }
    try {
      obj[key] = JSON.parse(text);
    } catch {
      obj[key] = text;
    }
  }
  return obj;
}

function canonicalJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
  if (value && typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>).sort(([a], [b]) =>
      a.localeCompare(b),
    );
    return `{${entries.map(([k, v]) => `${JSON.stringify(k)}:${canonicalJson(v)}`).join(",")}}`;
  }
  return JSON.stringify(value) ?? "undefined";
}

async function handleSave() {
  if (!preset.value) return;
  const updates: Record<string, unknown> = {};
  if (form.name !== preset.value.name) updates.name = form.name;
  if (form.description !== (preset.value.description || ""))
    updates.description = form.description || null;
  if (form.is_default !== preset.value.is_default) updates.is_default = form.is_default;
  const nextParameters = parametersToObject();
  if (canonicalJson(nextParameters) !== canonicalJson(preset.value.parameters ?? {})) {
    updates.parameters = nextParameters;
  }

  if (Object.keys(updates).length === 0) {
    toast.info(t("connections.preset.toast.noChanges"));
    return;
  }

  try {
    await savePreset(preset.value.id, updates);
    toast.success(t("connections.preset.toast.updated"));
  } catch {
    toast.error(t("connections.preset.toast.saveFailed"));
  }
}

const { armed: confirmDelete, trigger: handleDelete } = useConfirmAction(async () => {
  if (!preset.value) return;
  try {
    await deletePreset(preset.value.id);
    toast.success(t("connections.preset.toast.deleted"));
    router.push({ path: "/loadouts", query: { tab: "presets" } });
  } catch {
    toast.error(t("connections.preset.toast.deleteFailed"));
  }
});

async function handleSetDefault() {
  if (!preset.value) return;
  try {
    await setDefault(preset.value.id);
    toast.success(t("connections.preset.toast.defaultSet"));
  } catch {
    toast.error(t("connections.preset.toast.setDefaultFailed"));
  }
}

function isNumericValue(value: string | number): boolean {
  return String(value).trim() !== "" && !isNaN(Number(value));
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

    <template v-if="preset && !loading">
      <!-- Header -->
      <header
        class="z-20 flex h-15 shrink-0 items-center justify-between border-b bg-base-100/80 px-6 backdrop-blur-sm"
      >
        <div class="flex items-center gap-3">
          <button
            class="flex size-9 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground"
            :aria-label="$t('connections.preset.backToPresets')"
            @click="router.push({ path: '/loadouts', query: { tab: 'presets' } })"
          >
            <AppIcon name="i-lucide-arrow-left" class="size-5" />
          </button>
          <div class="flex items-center gap-2">
            <div class="flex size-6 items-center justify-center rounded-md bg-primary">
              <AppIcon name="i-lucide-sliders-horizontal" class="size-3.5 text-primary-content" />
            </div>
            <h1 class="font-story text-base font-semibold tracking-wider text-foreground">
              {{ $t("connections.preset.editTitle") }}
            </h1>
          </div>
        </div>

        <div class="flex items-center gap-2">
          <!-- Delete button -->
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

          <!-- Save button -->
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
        </div>
      </header>

      <!-- Content -->
      <div class="flex-1 overflow-y-auto p-6">
        <div class="mx-auto grid max-w-6xl gap-6 lg:grid-cols-5">
          <!-- Left column (3 cols) -->
          <div class="space-y-6 lg:col-span-3">
            <!-- Basic Info card -->
            <div class="rounded-xl border bg-base-200/50 p-5">
              <h2
                class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
              >
                {{ $t("common.basicInfo") }}
              </h2>
              <div class="space-y-4">
                <!-- Name -->
                <label class="block">
                  <span
                    class="mb-1.5 block font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
                  >
                    {{ $t("connections.preset.name") }}
                  </span>
                  <input
                    v-model="form.name"
                    type="text"
                    :placeholder="$t('connections.preset.namePlaceholder')"
                    class="input-field"
                  />
                </label>

                <!-- Description -->
                <label class="block">
                  <span
                    class="mb-1.5 block font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
                  >
                    {{ $t("connections.preset.description") }}
                  </span>
                  <textarea
                    v-model="form.description"
                    rows="3"
                    :placeholder="$t('connections.preset.descriptionPlaceholder')"
                    class="w-full rounded-lg border bg-base-300/40 px-4 py-3 text-sm text-foreground transition-all outline-none placeholder:text-muted-foreground focus:border-primary/40 focus:focus-ring"
                  />
                </label>

                <!-- Is Default toggle -->
                <div class="flex items-center justify-between">
                  <label
                    class="font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
                  >
                    {{ $t("connections.preset.isDefault") }}
                  </label>
                  <AppToggle
                    :model-value="form.is_default"
                    :aria-label="$t('connections.preset.isDefault')"
                    @change="toggleDefault"
                  />
                </div>
              </div>
            </div>

            <!-- Parameters card -->
            <div class="rounded-xl border bg-base-200/50 p-5">
              <h2
                class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
              >
                {{ $t("connections.preset.params") }}
              </h2>
              <div class="space-y-2">
                <div
                  v-for="(param, index) in form.parameters"
                  :key="index"
                  class="flex items-center gap-3"
                >
                  <!-- Parameter name -->
                  <input
                    v-model="param.key"
                    type="text"
                    :placeholder="$t('connections.preset.paramNamePlaceholder')"
                    class="h-11 w-50 shrink-0 rounded-lg border bg-base-300/40 px-4 font-mono text-sm text-foreground transition-all outline-none placeholder:text-muted-foreground focus:border-primary/40 focus:focus-ring"
                  />
                  <!-- Parameter value -->
                  <input
                    v-model="param.value"
                    :type="isNumericValue(param.value) ? 'number' : 'text'"
                    :step="isNumericValue(param.value) ? 'any' : undefined"
                    :placeholder="$t('connections.preset.paramValuePlaceholder')"
                    class="h-11 flex-1 rounded-lg border bg-base-300/40 px-4 text-sm text-foreground transition-all outline-none placeholder:text-muted-foreground focus:border-primary/40 focus:focus-ring"
                  />
                  <!-- Remove button -->
                  <button
                    class="flex size-9 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-error/10 hover:text-error"
                    :aria-label="$t('connections.preset.removeParam')"
                    @click="removeParameter(index)"
                  >
                    <AppIcon name="i-lucide-x" class="size-4" />
                  </button>
                </div>
              </div>
              <button
                class="mt-3 flex items-center gap-2 rounded-lg border border-dashed px-4 py-2 text-sm text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground"
                @click="addParameter"
              >
                <AppIcon name="i-lucide-plus" class="size-4" />
                {{ $t("connections.preset.addParam") }}
              </button>
            </div>
          </div>

          <!-- Right column (2 cols) -->
          <div class="space-y-6 lg:col-span-2">
            <!-- Metadata card -->
            <div class="rounded-xl border bg-base-200/50 p-5">
              <h2
                class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
              >
                {{ $t("connections.preset.metadata") }}
              </h2>
              <div class="space-y-3">
                <!-- Is Default status -->
                <div class="flex items-center justify-between">
                  <span class="text-sm text-muted-foreground">{{
                    $t("connections.preset.defaultStatus")
                  }}</span>
                  <span
                    class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium"
                    :class="
                      preset.is_default
                        ? 'bg-success/10 text-success'
                        : 'bg-base-300 text-muted-foreground'
                    "
                  >
                    <span
                      class="size-1.5 rounded-full"
                      :class="preset.is_default ? 'bg-success' : 'bg-muted-foreground'"
                    />
                    {{ preset.is_default ? $t("common.yes") : $t("common.no") }}
                  </span>
                </div>

                <!-- Set as Default button -->
                <button
                  v-if="!preset.is_default"
                  class="flex w-full items-center justify-center gap-2 rounded-lg border px-4 py-2.5 text-sm font-medium text-foreground transition-colors hover:bg-base-300"
                  :disabled="saving"
                  @click="handleSetDefault"
                >
                  <AppIcon
                    :name="saving ? 'i-lucide-loader-2' : 'i-lucide-star'"
                    class="size-4"
                    :class="{ 'animate-spin': saving }"
                  />
                  {{ saving ? $t("common.saving") : $t("connections.preset.setDefault") }}
                </button>

                <div class="h-px bg-border/50" />

                <!-- Parameter count -->
                <div class="flex items-center justify-between">
                  <span class="text-sm text-muted-foreground">{{
                    $t("connections.preset.parameterCount")
                  }}</span>
                  <span class="text-sm text-foreground">{{ parameterCount }}</span>
                </div>

                <!-- Timestamps -->
                <div class="border-t border-border/50 pt-3">
                  <div class="space-y-1.5 text-2xs text-muted-foreground/60">
                    <div class="flex justify-between">
                      <span>{{ $t("common.created") }}</span>
                      <span>{{ formatDate(preset.created_at) }}</span>
                    </div>
                    <div class="flex justify-between">
                      <span>{{ $t("common.updated") }}</span>
                      <span>{{ formatDate(preset.updated_at) }}</span>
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
