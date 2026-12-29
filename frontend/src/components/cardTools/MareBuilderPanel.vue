<script setup lang="ts">
import { reactive, ref } from "vue";
import { useI18n } from "vue-i18n";
import {
  useCardTools,
  type MareBuildFormat,
  type MareBuildRequest,
  type MareInspectionReport,
} from "@/composables/useCardTools";
import { useAppToast } from "@/composables/useToast";
import { downloadBlob } from "@/utils/download";
import MareInspectionReportView from "@/components/cardTools/MareInspectionReport.vue";

const { t } = useI18n();
const { success, error: toastError } = useAppToast();
const { validateDraft, buildArtifact, importFile } = useCardTools();

const form = reactive({
  display_name: "",
  reference_token: "",
  actor_kind: "character" as "character" | "narrator" | "scenario" | "entity",
  species: "",
  gender: "",
  age: "",
  pronoun_subject: "",
  pronoun_object: "",
  pronoun_possessive: "",
  creator: "",
  license: "LicenseRef-private",
  tags_text: "",
  description: "",
  backstory: "",
  scenario: "",
  system_prompt: "",
  post_history: "",
  depth_prompt_text: "",
  depth_prompt_depth: 4,
  outputFormat: "avif" as MareBuildFormat,
  slim: false,
  allowErrors: false,
});

const facets = ref<Array<{ trait: string; detail: string }>>([]);
const rules = ref<string[]>([]);
const greetings = ref<string[]>([""]);
const avatarFile = ref<File | null>(null);
const extraImages = ref<File[]>([]);
const busy = ref(false);
const validationReport = ref<MareInspectionReport | null>(null);

function toPayload(): MareBuildRequest {
  const tags = form.tags_text
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  return {
    display_name: form.display_name.trim(),
    reference_token: form.reference_token.trim() || null,
    actor_kind: form.actor_kind,
    species: form.species.trim() || null,
    gender: form.gender.trim() || null,
    age: form.age.trim() || null,
    pronouns: form.pronoun_subject.trim()
      ? {
          subject: form.pronoun_subject.trim(),
          object: form.pronoun_object.trim() || null,
          possessive: form.pronoun_possessive.trim() || null,
        }
      : null,
    creator: form.creator.trim() || "unknown",
    license: form.license.trim() || "LicenseRef-private",
    tags,
    description: form.description,
    backstory: form.backstory.trim() || null,
    personality: facets.value.filter((f) => f.trait.trim()),
    behavior_rules: rules.value
      .map((r) => r.trim())
      .filter(Boolean)
      .map((rule) => ({ rule })),
    scenario: form.scenario.trim() || null,
    greetings: greetings.value.map((g) => g.trim()).filter(Boolean),
    system_prompt: form.system_prompt.trim() || null,
    post_history: form.post_history.trim() || null,
    depth_prompt_text: form.depth_prompt_text.trim() || null,
    depth_prompt_depth: form.depth_prompt_depth,
    depth_prompt_role: "system",
  };
}

function onAvatarChange(event: Event) {
  const input = event.target as HTMLInputElement;
  avatarFile.value = input.files?.[0] ?? null;
}

function onExtraImagesChange(event: Event) {
  const input = event.target as HTMLInputElement;
  extraImages.value = input.files ? [...input.files] : [];
}

async function handleValidate() {
  if (!form.display_name.trim()) {
    toastError(t("cardTools.builder.nameRequired"));
    return;
  }
  busy.value = true;
  try {
    validationReport.value = await validateDraft(toPayload());
  } catch (err) {
    toastError(t("cardTools.toast.validateFailed"), err instanceof Error ? err.message : undefined);
  } finally {
    busy.value = false;
  }
}

async function handleBuildDownload() {
  if (!form.display_name.trim()) {
    toastError(t("cardTools.builder.nameRequired"));
    return;
  }
  busy.value = true;
  try {
    const result = await buildArtifact(toPayload(), {
      outputFormat: form.outputFormat,
      avatar: avatarFile.value,
      images: extraImages.value,
      slim: form.slim,
      allowErrors: form.allowErrors,
    });
    downloadBlob(result.filename, result.blob);
    success(t("cardTools.toast.built"), result.filename);
  } catch (err) {
    toastError(t("cardTools.toast.buildFailed"), err instanceof Error ? err.message : undefined);
  } finally {
    busy.value = false;
  }
}

async function handleBuildImport() {
  if (!form.display_name.trim()) {
    toastError(t("cardTools.builder.nameRequired"));
    return;
  }
  busy.value = true;
  try {
    const result = await buildArtifact(toPayload(), {
      outputFormat: "avif",
      avatar: avatarFile.value,
      images: extraImages.value,
      slim: form.slim,
      allowErrors: form.allowErrors,
    });
    const avifFile = new File([result.blob], result.filename, { type: "image/avif" });
    const created = await importFile(avifFile);
    success(t("characters.imported"), t("characters.importSuccess", { name: created.name }));
  } catch (err) {
    toastError(t("cardTools.toast.buildFailed"), err instanceof Error ? err.message : undefined);
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="space-y-5">
    <section class="app-card space-y-4">
      <h2
        class="font-story text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground"
      >
        {{ $t("cardTools.builder.identity") }}
      </h2>
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label class="space-y-1 text-xs">
          <span class="text-muted-foreground">{{ $t("cardTools.builder.displayName") }} *</span>
          <input
            v-model="form.display_name"
            type="text"
            class="input-field h-10 w-full rounded-lg border bg-base-300/40 px-3 text-sm"
          />
        </label>
        <label class="space-y-1 text-xs">
          <span class="text-muted-foreground">{{ $t("cardTools.builder.referenceToken") }}</span>
          <input
            v-model="form.reference_token"
            type="text"
            class="input-field h-10 w-full rounded-lg border bg-base-300/40 px-3 text-sm"
          />
        </label>
        <label class="space-y-1 text-xs">
          <span class="text-muted-foreground">{{ $t("cardTools.builder.creator") }}</span>
          <input
            v-model="form.creator"
            type="text"
            class="input-field h-10 w-full rounded-lg border bg-base-300/40 px-3 text-sm"
          />
        </label>
        <label class="space-y-1 text-xs">
          <span class="text-muted-foreground">{{ $t("cardTools.builder.species") }}</span>
          <input
            v-model="form.species"
            type="text"
            class="input-field h-10 w-full rounded-lg border bg-base-300/40 px-3 text-sm"
          />
        </label>
        <label class="space-y-1 text-xs">
          <span class="text-muted-foreground">{{ $t("cardTools.builder.gender") }}</span>
          <input
            v-model="form.gender"
            type="text"
            placeholder="female / male / non-binary"
            class="input-field h-10 w-full rounded-lg border bg-base-300/40 px-3 text-sm"
          />
        </label>
        <label class="space-y-1 text-xs">
          <span class="text-muted-foreground">{{ $t("cardTools.builder.age") }}</span>
          <input
            v-model="form.age"
            type="text"
            class="input-field h-10 w-full rounded-lg border bg-base-300/40 px-3 text-sm"
          />
        </label>
        <label class="space-y-1 text-xs sm:col-span-2">
          <span class="text-muted-foreground">{{ $t("cardTools.builder.tags") }}</span>
          <input
            v-model="form.tags_text"
            type="text"
            placeholder="mystery, slice-of-life, fantasy"
            class="input-field h-10 w-full rounded-lg border bg-base-300/40 px-3 text-sm"
          />
        </label>
        <label class="space-y-1 text-xs">
          <span class="text-muted-foreground">{{ $t("cardTools.builder.pronouns") }}</span>
          <div class="grid grid-cols-3 gap-1.5">
            <input
              v-model="form.pronoun_subject"
              type="text"
              placeholder="she"
              class="h-10 rounded-lg border bg-base-300/40 px-2 text-xs"
            />
            <input
              v-model="form.pronoun_object"
              type="text"
              placeholder="her"
              class="h-10 rounded-lg border bg-base-300/40 px-2 text-xs"
            />
            <input
              v-model="form.pronoun_possessive"
              type="text"
              placeholder="her"
              class="h-10 rounded-lg border bg-base-300/40 px-2 text-xs"
            />
          </div>
        </label>
      </div>
    </section>

    <section class="app-card space-y-4">
      <h2
        class="font-story text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground"
      >
        {{ $t("cardTools.builder.profile") }}
      </h2>
      <label class="block space-y-1 text-xs">
        <span class="text-muted-foreground">{{ $t("characters.detail.description") }}</span>
        <textarea
          v-model="form.description"
          rows="4"
          class="w-full rounded-lg border bg-base-300/40 p-3 text-sm"
        />
      </label>

      <div class="space-y-2">
        <div class="flex items-center justify-between">
          <span class="text-xs text-muted-foreground">{{ $t("cardTools.inspect.facets") }}</span>
          <button
            type="button"
            class="btn btn-xs btn-ghost"
            @click="facets.push({ trait: '', detail: '' })"
          >
            <AppIcon name="i-lucide-plus" class="size-3.5" />
            {{ $t("cardTools.builder.addFacet") }}
          </button>
        </div>
        <div v-for="(facet, idx) in facets" :key="`f-${idx}`" class="flex gap-2">
          <input
            v-model="facet.trait"
            type="text"
            placeholder="Trait"
            class="h-9 w-1/3 rounded-lg border bg-base-300/40 px-3 text-xs"
          />
          <input
            v-model="facet.detail"
            type="text"
            placeholder="Detail"
            class="h-9 flex-1 rounded-lg border bg-base-300/40 px-3 text-xs"
          />
          <button
            type="button"
            class="btn btn-xs btn-ghost text-error"
            @click="facets.splice(idx, 1)"
          >
            <AppIcon name="i-lucide-trash-2" class="size-3.5" />
          </button>
        </div>
      </div>

      <div class="space-y-2">
        <div class="flex items-center justify-between">
          <span class="text-xs text-muted-foreground">{{ $t("cardTools.inspect.rules") }}</span>
          <button type="button" class="btn btn-xs btn-ghost" @click="rules.push('')">
            <AppIcon name="i-lucide-plus" class="size-3.5" />
            {{ $t("cardTools.builder.addRule") }}
          </button>
        </div>
        <div v-for="(_, idx) in rules" :key="`r-${idx}`" class="flex gap-2">
          <input
            v-model="rules[idx]"
            type="text"
            placeholder="Never break character."
            class="h-9 flex-1 rounded-lg border bg-base-300/40 px-3 text-xs"
          />
          <button
            type="button"
            class="btn btn-xs btn-ghost text-error"
            @click="rules.splice(idx, 1)"
          >
            <AppIcon name="i-lucide-trash-2" class="size-3.5" />
          </button>
        </div>
      </div>

      <label class="block space-y-1 text-xs">
        <span class="text-muted-foreground">{{ $t("characters.detail.scenario") }}</span>
        <textarea
          v-model="form.scenario"
          rows="2"
          class="w-full rounded-lg border bg-base-300/40 p-3 text-sm"
        />
      </label>

      <div class="space-y-2">
        <div class="flex items-center justify-between">
          <span class="text-xs text-muted-foreground">{{ $t("cardTools.inspect.greetings") }}</span>
          <button type="button" class="btn btn-xs btn-ghost" @click="greetings.push('')">
            <AppIcon name="i-lucide-plus" class="size-3.5" />
            {{ $t("cardTools.builder.addGreeting") }}
          </button>
        </div>
        <div v-for="(_, idx) in greetings" :key="`g-${idx}`" class="flex gap-2">
          <textarea
            v-model="greetings[idx]"
            rows="2"
            placeholder="Opening message using {char} and {user}"
            class="flex-1 rounded-lg border bg-base-300/40 p-2.5 text-xs"
          />
          <button
            v-if="greetings.length > 1"
            type="button"
            class="btn btn-xs btn-ghost text-error"
            @click="greetings.splice(idx, 1)"
          >
            <AppIcon name="i-lucide-trash-2" class="size-3.5" />
          </button>
        </div>
      </div>

      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label class="block space-y-1 text-xs">
          <span class="text-muted-foreground">{{ $t("cardTools.builder.systemPrompt") }}</span>
          <textarea
            v-model="form.system_prompt"
            rows="2"
            class="w-full rounded-lg border bg-base-300/40 p-2.5 text-xs"
          />
        </label>
        <label class="block space-y-1 text-xs">
          <span class="text-muted-foreground">{{ $t("cardTools.builder.depthPrompt") }}</span>
          <textarea
            v-model="form.depth_prompt_text"
            rows="2"
            class="w-full rounded-lg border bg-base-300/40 p-2.5 text-xs"
          />
        </label>
      </div>
    </section>

    <section class="app-card flex flex-wrap items-end justify-between gap-4">
      <div class="flex flex-wrap items-end gap-3">
        <label class="space-y-1 text-xs">
          <span class="block text-muted-foreground">{{ $t("cardTools.builder.avatar") }}</span>
          <input
            type="file"
            accept="image/*"
            class="file-input file-input-sm file-input-bordered"
            @change="onAvatarChange"
          />
        </label>
        <label class="space-y-1 text-xs">
          <span class="block text-muted-foreground">{{ $t("cardTools.builder.extraImages") }}</span>
          <input
            type="file"
            accept="image/*"
            multiple
            class="file-input file-input-sm file-input-bordered"
            @change="onExtraImagesChange"
          />
        </label>
        <label class="space-y-1 text-xs">
          <span class="block text-muted-foreground">{{ $t("cardTools.builder.format") }}</span>
          <select v-model="form.outputFormat" class="select select-sm select-bordered">
            <option value="avif">.avif (compiled)</option>
            <option value="zip">.zip (raw folder)</option>
            <option value="yaml">.mare.yaml</option>
            <option value="json">.mare.json</option>
          </select>
        </label>
        <label class="flex items-center gap-2 pb-1.5 text-xs">
          <AppToggle v-model="form.slim" />
          <span>{{ $t("cardTools.compile.slim") }}</span>
        </label>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          class="btn btn-sm btn-outline"
          :disabled="busy"
          @click="handleValidate"
        >
          <AppIcon name="i-lucide-search" class="size-4" />
          {{ $t("cardTools.builder.validate") }}
        </button>
        <button
          type="button"
          class="btn btn-sm btn-outline"
          :disabled="busy"
          @click="handleBuildDownload"
        >
          <AppIcon name="i-lucide-download" class="size-4" />
          {{ $t("cardTools.builder.buildDownload") }}
        </button>
        <button
          type="button"
          class="btn btn-sm btn-primary"
          :disabled="busy"
          @click="handleBuildImport"
        >
          <AppIcon name="i-lucide-plus" class="size-4" />
          {{ $t("cardTools.builder.buildImport") }}
        </button>
      </div>
    </section>

    <MareInspectionReportView v-if="validationReport" :report="validationReport" />
  </div>
</template>
