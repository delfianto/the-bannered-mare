<script setup lang="ts">
import { computed, reactive, watch } from "vue";
import { useI18n } from "vue-i18n";
import type {
  ImageAspectPreset,
  ImageGenDraft,
  ImageGenMode,
  ImageModelInfo,
  ImageProviderSummary,
} from "@/composables/useImageGen";
import Modal from "@/components/shared/Modal.vue";

const props = defineProps<{
  show: boolean;
  mode: ImageGenMode;
  initialPrompt: string;
  providers: ImageProviderSummary[];
  modelsByProvider: Record<string, ImageModelInfo[]>;
  loadingModels?: boolean;
  generating?: boolean;
  error?: string | null;
  hasSourceImage?: boolean;
  title?: string;
}>();

const emit = defineEmits<{
  close: [];
  providerChange: [providerId: string];
  generate: [draft: ImageGenDraft];
}>();

const { t } = useI18n();

const enabledProviders = computed(() => props.providers.filter((p) => p.enabled && p.supported));

const aspectPresets: { value: ImageAspectPreset; labelKey: string; dims: string }[] = [
  { value: "3:4", labelKey: "imageGen.aspect.portrait", dims: "768×1024" },
  { value: "1:1", labelKey: "imageGen.aspect.square", dims: "1024×1024" },
  { value: "16:9", labelKey: "imageGen.aspect.scene", dims: "1280×720" },
];

const form = reactive({
  providerId: "",
  model: "",
  promptMode: "direct" as "direct" | "draft",
  prompt: "",
  aspectRatio: "3:4" as ImageAspectPreset,
  useReference: false,
  setAsSceneArt: false,
  negativePrompt: "",
  steps: 20 as number | "",
  cfgScale: 6 as number | "",
  imageSize: "1K" as "1K" | "2K" | "4K",
  quality: "auto" as "auto" | "low" | "medium" | "high",
  background: "auto" as "auto" | "opaque" | "transparent",
});

const selectedProvider = computed(
  () => enabledProviders.value.find((p) => p.id === form.providerId) ?? null,
);

const selectedType = computed(() => selectedProvider.value?.provider_type ?? null);

const availableModels = computed(() =>
  form.providerId ? (props.modelsByProvider[form.providerId] ?? []) : [],
);

watch(
  () => props.show,
  (open) => {
    if (!open) return;
    form.prompt = props.initialPrompt;
    form.aspectRatio = props.mode === "portrait" ? "3:4" : "16:9";
    form.promptMode = props.mode === "scene" ? "draft" : "direct";
    form.useReference = false;
    form.setAsSceneArt = props.mode === "scene";
    if (!form.providerId || !enabledProviders.value.some((p) => p.id === form.providerId)) {
      const ready =
        enabledProviders.value.find((p) => p.api_key_configured) ?? enabledProviders.value[0];
      form.providerId = ready?.id ?? "";
    }
    if (form.providerId) {
      form.model = selectedProvider.value?.default_model ?? "";
      emit("providerChange", form.providerId);
    }
  },
  { immediate: true },
);

watch(
  () => props.providers,
  () => {
    if (!props.show || form.providerId) return;
    const ready =
      enabledProviders.value.find((p) => p.api_key_configured) ?? enabledProviders.value[0];
    if (ready) {
      form.providerId = ready.id;
      form.model = ready.default_model ?? "";
      emit("providerChange", ready.id);
    }
  },
);

watch(
  () => form.providerId,
  (next, prev) => {
    if (!next || next === prev || !props.show) return;
    form.model = selectedProvider.value?.default_model ?? "";
    emit("providerChange", next);
  },
);

watch(availableModels, (list) => {
  if (!form.model && list.length > 0 && !selectedProvider.value?.default_model) {
    form.model = list[0]!.id;
  }
});

const modalTitle = computed(
  () =>
    props.title ?? t(props.mode === "portrait" ? "imageGen.portraitTitle" : "imageGen.sceneTitle"),
);

const canGenerate = computed(
  () =>
    !props.generating &&
    !!form.prompt.trim() &&
    !!selectedProvider.value?.api_key_configured &&
    (!!form.model || !!selectedProvider.value?.default_model),
);

function handleGenerate() {
  if (!canGenerate.value || !selectedProvider.value) return;
  emit("generate", {
    mode: props.mode,
    providerId: selectedProvider.value.id,
    providerType: selectedType.value,
    model: form.model || selectedProvider.value.default_model || null,
    promptMode: form.promptMode,
    prompt: form.prompt.trim(),
    aspectRatio: form.aspectRatio,
    useReference: props.mode === "portrait" && !!props.hasSourceImage && form.useReference,
    setAsSceneArt: props.mode === "scene" && form.setAsSceneArt,
    negativePrompt: form.negativePrompt.trim(),
    steps: Number(form.steps) || 20,
    cfgScale: Number(form.cfgScale) || 6,
    imageSize: form.imageSize,
    quality: form.quality,
    background: form.background,
  });
}
</script>

<template>
  <Modal :show="show" :title="modalTitle" max-width="lg" @close="!generating && emit('close')">
    <div class="space-y-4">
      <!-- Error feedback -->
      <div
        v-if="error"
        role="alert"
        class="flex items-start gap-2 rounded-lg border border-error/40 bg-error/10 px-3 py-2 text-xs text-foreground"
      >
        <AppIcon name="i-lucide-triangle-alert" class="mt-0.5 size-4 shrink-0 text-error" />
        <span>{{ error }}</span>
      </div>

      <!-- Provider -->
      <div>
        <span class="mb-1 block text-xs font-medium text-muted-foreground">
          {{ $t("imageGen.provider") }}
        </span>
        <div
          v-if="enabledProviders.length === 0"
          class="flex items-center justify-between rounded-lg border bg-base-200/50 px-3 py-2 text-xs text-muted-foreground"
        >
          <span>{{ $t("imageGen.noProviders") }}</span>
          <RouterLink
            to="/connections?tab=providers"
            class="font-medium text-primary hover:underline"
            @click="emit('close')"
          >
            {{ $t("nav.connections") }}
          </RouterLink>
        </div>
        <select
          v-else
          v-model="form.providerId"
          :disabled="generating"
          class="h-10 w-full rounded-lg border bg-base-100 px-3 text-sm text-foreground outline-none focus:border-primary/40 focus:focus-ring disabled:opacity-60"
        >
          <option v-for="p in enabledProviders" :key="p.id" :value="p.id">
            {{ p.name }} ({{ p.provider_type }})
            {{ p.api_key_configured ? "" : `— ${$t("connections.provider.keyNotSet")}` }}
          </option>
        </select>
      </div>

      <!-- Model picker (preselects configured settings default) -->
      <div v-if="selectedProvider">
        <span
          class="mb-1 flex items-center justify-between text-xs font-medium text-muted-foreground"
        >
          <span>{{ $t("imageGen.model") }}</span>
          <span v-if="selectedProvider.default_model" class="text-3xs font-normal opacity-80">
            {{ $t("imageGen.defaultModel", { model: selectedProvider.default_model }) }}
          </span>
        </span>
        <select
          v-if="availableModels.length > 0"
          v-model="form.model"
          :disabled="generating || loadingModels"
          class="h-10 w-full rounded-lg border bg-base-100 px-3 font-mono text-xs text-foreground outline-none focus:border-primary/40 focus:focus-ring disabled:opacity-60"
        >
          <option v-if="selectedProvider.default_model" :value="selectedProvider.default_model">
            {{ selectedProvider.default_model }} ({{ $t("imageGen.useDefaultModel") }})
          </option>
          <option
            v-for="m in availableModels.filter((x) => x.id !== selectedProvider?.default_model)"
            :key="m.id"
            :value="m.id"
          >
            {{ m.name }}
          </option>
        </select>
        <input
          v-else
          v-model="form.model"
          type="text"
          :disabled="generating"
          :placeholder="selectedProvider.default_model || $t('imageGen.modelPlaceholder')"
          class="h-10 w-full rounded-lg border bg-base-100 px-3 font-mono text-xs text-foreground outline-none focus:border-primary/40 focus:focus-ring disabled:opacity-60"
        />
        <p v-if="loadingModels" class="mt-1 text-3xs text-muted-foreground">
          {{ $t("imageGen.loadingModels") }}
        </p>
      </div>

      <!-- Scene mode: draft vs direct toggle -->
      <div v-if="mode === 'scene'" class="flex items-center gap-2">
        <button
          type="button"
          class="rounded-full border px-3 py-1 text-xs font-medium transition-colors"
          :class="
            form.promptMode === 'draft'
              ? 'border-primary bg-primary/10 text-primary'
              : 'bg-base-100 text-muted-foreground hover:text-foreground'
          "
          :aria-pressed="form.promptMode === 'draft'"
          :disabled="generating"
          @click="form.promptMode = 'draft'"
        >
          {{ $t("imageGen.promptMode.draft") }}
        </button>
        <button
          type="button"
          class="rounded-full border px-3 py-1 text-xs font-medium transition-colors"
          :class="
            form.promptMode === 'direct'
              ? 'border-primary bg-primary/10 text-primary'
              : 'bg-base-100 text-muted-foreground hover:text-foreground'
          "
          :aria-pressed="form.promptMode === 'direct'"
          :disabled="generating"
          @click="form.promptMode = 'direct'"
        >
          {{ $t("imageGen.promptMode.direct") }}
        </button>
      </div>

      <!-- Editable prompt -->
      <label class="block">
        <span
          class="mb-1 flex items-center justify-between text-xs font-medium text-muted-foreground"
        >
          <span>{{ $t("imageGen.prompt") }}</span>
          <span class="text-3xs font-normal text-muted-foreground/70">
            {{ $t("imageGen.promptHint") }}
          </span>
        </span>
        <textarea
          v-model="form.prompt"
          rows="4"
          :disabled="generating"
          :placeholder="$t('imageGen.promptPlaceholder')"
          class="w-full resize-y rounded-lg border bg-base-100 px-3 py-2 text-sm text-foreground outline-none placeholder:text-muted-foreground/50 focus:border-primary/40 focus:focus-ring disabled:opacity-60"
        />
      </label>

      <!-- Aspect ratio presets -->
      <div>
        <span class="mb-1.5 block text-xs font-medium text-muted-foreground">
          {{ $t("imageGen.aspectRatio") }}
        </span>
        <div class="grid grid-cols-3 gap-2">
          <button
            v-for="preset in aspectPresets"
            :key="preset.value"
            type="button"
            class="flex flex-col items-center rounded-lg border px-2 py-2 text-center transition-colors"
            :class="
              form.aspectRatio === preset.value
                ? 'border-primary bg-primary/10 text-primary'
                : 'bg-base-100 text-muted-foreground hover:text-foreground'
            "
            :aria-pressed="form.aspectRatio === preset.value"
            :disabled="generating"
            @click="form.aspectRatio = preset.value"
          >
            <span class="text-xs font-medium">{{ $t(preset.labelKey) }}</span>
            <span class="text-3xs opacity-75">{{ preset.dims }}</span>
          </button>
        </div>
      </div>

      <!-- Contextual options -->
      <label
        v-if="mode === 'portrait' && hasSourceImage"
        class="flex cursor-pointer items-center justify-between rounded-lg border bg-base-200/40 px-3 py-2 text-xs text-foreground"
      >
        <span>{{ $t("imageGen.useCurrentPortrait") }}</span>
        <AppToggle
          :model-value="form.useReference"
          :aria-label="$t('imageGen.useCurrentPortrait')"
          @change="form.useReference = !form.useReference"
        />
      </label>

      <label
        v-if="mode === 'scene'"
        class="flex cursor-pointer items-center justify-between rounded-lg border bg-base-200/40 px-3 py-2 text-xs text-foreground"
      >
        <span>{{ $t("imageGen.setAsSceneArt") }}</span>
        <AppToggle
          :model-value="form.setAsSceneArt"
          :aria-label="$t('imageGen.setAsSceneArt')"
          @change="form.setAsSceneArt = !form.setAsSceneArt"
        />
      </label>

      <!-- Provider-specific progressive disclosure -->
      <details v-if="selectedType" class="rounded-lg border bg-base-200/30 px-3 py-2">
        <summary class="cursor-pointer text-xs font-medium text-muted-foreground">
          {{ $t("imageGen.providerOptions") }}
        </summary>
        <div class="mt-3 space-y-3">
          <template v-if="selectedType === 'google'">
            <label class="block text-xs">
              <span class="mb-1 block text-muted-foreground">{{ $t("imageGen.imageSize") }}</span>
              <select
                v-model="form.imageSize"
                :disabled="generating"
                class="h-9 w-full rounded-lg border bg-base-100 px-3 text-xs text-foreground"
              >
                <option value="1K">1K</option>
                <option value="2K">2K</option>
                <option value="4K">4K</option>
              </select>
            </label>
          </template>

          <template v-else-if="selectedType === 'openai'">
            <div class="grid grid-cols-2 gap-3 text-xs">
              <label class="block">
                <span class="mb-1 block text-muted-foreground">{{ $t("imageGen.quality") }}</span>
                <select
                  v-model="form.quality"
                  :disabled="generating"
                  class="h-9 w-full rounded-lg border bg-base-100 px-3 text-xs text-foreground"
                >
                  <option value="auto">auto</option>
                  <option value="low">low</option>
                  <option value="medium">medium</option>
                  <option value="high">high</option>
                </select>
              </label>
              <label class="block">
                <span class="mb-1 block text-muted-foreground">{{
                  $t("imageGen.background")
                }}</span>
                <select
                  v-model="form.background"
                  :disabled="generating"
                  class="h-9 w-full rounded-lg border bg-base-100 px-3 text-xs text-foreground"
                >
                  <option value="auto">auto</option>
                  <option value="opaque">opaque</option>
                  <option value="transparent">transparent</option>
                </select>
              </label>
            </div>
          </template>

          <template v-else>
            <label class="block text-xs">
              <span class="mb-1 block text-muted-foreground">{{
                $t("imageGen.negativePrompt")
              }}</span>
              <input
                v-model="form.negativePrompt"
                type="text"
                :disabled="generating"
                :placeholder="$t('imageGen.negativePlaceholder')"
                class="h-9 w-full rounded-lg border bg-base-100 px-3 text-xs text-foreground"
              />
            </label>
            <div class="grid grid-cols-2 gap-3 text-xs">
              <label class="block">
                <span class="mb-1 block text-muted-foreground">{{ $t("imageGen.steps") }}</span>
                <input
                  v-model.number="form.steps"
                  type="number"
                  min="1"
                  max="100"
                  :disabled="generating"
                  class="h-9 w-full rounded-lg border bg-base-100 px-3 text-xs text-foreground"
                />
              </label>
              <label class="block">
                <span class="mb-1 block text-muted-foreground">{{ $t("imageGen.cfgScale") }}</span>
                <input
                  v-model.number="form.cfgScale"
                  type="number"
                  min="0"
                  max="20"
                  step="0.5"
                  :disabled="generating"
                  class="h-9 w-full rounded-lg border bg-base-100 px-3 text-xs text-foreground"
                />
              </label>
            </div>
          </template>
        </div>
      </details>

      <!-- Footer -->
      <div class="flex items-center justify-end gap-2 pt-1">
        <button
          type="button"
          class="rounded-lg border px-4 py-2 text-sm text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground disabled:opacity-50"
          :disabled="generating"
          @click="emit('close')"
        >
          {{ $t("common.cancel") }}
        </button>
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-content transition-colors hover:bg-primary/90 disabled:opacity-50"
          :disabled="!canGenerate"
          @click="handleGenerate"
        >
          <AppIcon
            :name="generating ? 'i-lucide-loader-2' : 'i-lucide-sparkles'"
            class="size-4"
            :class="{ 'animate-spin': generating }"
          />
          {{ generating ? $t("imageGen.generating") : $t("imageGen.generate") }}
        </button>
      </div>
    </div>
  </Modal>
</template>
