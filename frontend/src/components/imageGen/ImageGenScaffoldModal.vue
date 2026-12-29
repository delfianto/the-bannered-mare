<script setup lang="ts">
import { computed, reactive, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useProviders } from "@/composables/useProviders";
import Modal from "@/components/shared/Modal.vue";

export type ImageGenMode = "portrait" | "scene";
export type ImageAspectPreset = "3:4" | "1:1" | "16:9";

export interface ImageGenDraft {
  mode: ImageGenMode;
  providerId: string | null;
  providerType: string | null;
  promptMode: "direct" | "draft";
  prompt: string;
  aspectRatio: ImageAspectPreset;
  useReference: boolean;
  setAsSceneArt: boolean;
  negativePrompt: string;
  steps: number;
  cfgScale: number;
  imageSize: "1K" | "2K" | "4K";
  quality: "auto" | "low" | "medium" | "high";
  background: "auto" | "opaque" | "transparent";
}

const props = defineProps<{
  show: boolean;
  mode: ImageGenMode;
  initialPrompt: string;
  hasSourceImage?: boolean;
  title?: string;
}>();

const emit = defineEmits<{
  close: [];
  generate: [draft: ImageGenDraft];
}>();

const { t } = useI18n();
const { providers } = useProviders();

const imageProviders = computed(() =>
  providers.value.filter((p) => p.enabled && (p.capabilities?.includes("image") ?? false)),
);

const aspectPresets: { value: ImageAspectPreset; labelKey: string; dims: string }[] = [
  { value: "3:4", labelKey: "imageGen.aspect.portrait", dims: "768×1024" },
  { value: "1:1", labelKey: "imageGen.aspect.square", dims: "1024×1024" },
  { value: "16:9", labelKey: "imageGen.aspect.scene", dims: "1280×720" },
];

const form = reactive({
  providerId: "",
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
  () => imageProviders.value.find((p) => p.id === form.providerId) ?? null,
);

const selectedType = computed(() => selectedProvider.value?.provider_type ?? null);

watch(
  () => props.show,
  (open) => {
    if (!open) return;
    form.prompt = props.initialPrompt;
    form.aspectRatio = props.mode === "portrait" ? "3:4" : "16:9";
    form.promptMode = props.mode === "scene" ? "draft" : "direct";
    form.useReference = false;
    form.setAsSceneArt = props.mode === "scene";
    if (!form.providerId || !imageProviders.value.some((p) => p.id === form.providerId)) {
      const ready =
        imageProviders.value.find((p) => p.image_api_key_configured ?? p.api_key_configured) ??
        imageProviders.value[0];
      form.providerId = ready?.id ?? "";
    }
  },
  { immediate: true },
);

const modalTitle = computed(
  () =>
    props.title ?? t(props.mode === "portrait" ? "imageGen.portraitTitle" : "imageGen.sceneTitle"),
);

const canGenerate = computed(() => !!form.prompt.trim());

function handleGenerate() {
  if (!canGenerate.value) return;
  emit("generate", {
    mode: props.mode,
    providerId: selectedProvider.value?.id ?? null,
    providerType: selectedType.value,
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
  <Modal :show="show" :title="modalTitle" max-width="lg" @close="emit('close')">
    <div class="space-y-4">
      <!-- Scaffold notice -->
      <div
        class="flex items-start gap-2 rounded-lg border border-info/30 bg-info/10 px-3 py-2 text-xs text-foreground"
      >
        <AppIcon name="i-lucide-info" class="mt-0.5 size-4 shrink-0 text-info" />
        <span>{{ $t("imageGen.scaffoldNotice") }}</span>
      </div>

      <!-- Provider -->
      <div>
        <span class="mb-1 block text-xs font-medium text-muted-foreground">
          {{ $t("imageGen.provider") }}
        </span>
        <div
          v-if="imageProviders.length === 0"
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
          class="h-10 w-full rounded-lg border bg-base-100 px-3 text-sm text-foreground outline-none focus:border-primary/40 focus:focus-ring"
        >
          <option v-for="p in imageProviders" :key="p.id" :value="p.id">
            {{ p.name }} ({{ p.provider_type }})
          </option>
        </select>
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
          :placeholder="$t('imageGen.promptPlaceholder')"
          class="w-full resize-y rounded-lg border bg-base-100 px-3 py-2 text-sm text-foreground outline-none placeholder:text-muted-foreground/50 focus:border-primary/40 focus:focus-ring"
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
          class="rounded-lg border px-4 py-2 text-sm text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground"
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
          <AppIcon name="i-lucide-sparkles" class="size-4" />
          {{ $t("imageGen.generate") }}
        </button>
      </div>
    </div>
  </Modal>
</template>
