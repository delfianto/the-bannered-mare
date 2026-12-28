<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useProfiles } from "@/composables/useProfiles";
import { usePromptTemplates } from "@/composables/usePromptTemplates";
import { usePresets } from "@/composables/usePresets";
import { usePersonas } from "@/composables/usePersonas";
import { useModels } from "@/composables/useModels";
import { useAppToast } from "@/composables/useToast";
import ProfileForm from "@/components/profiles/ProfileForm.vue";
import ImportPresetModal from "@/components/connections/ImportPresetModal.vue";
import type { components } from "@/api/schema";

type STImportResult = components["schemas"]["STImportResult"];
type ProfileCreate = components["schemas"]["ProfileCreate"];

defineProps<{ visible: boolean }>();
const emit = defineEmits<{ complete: []; skip: [] }>();
const toast = useAppToast();
const { t } = useI18n();
const createPath = ref<"choose" | "manual" | "import">("choose");

const { profiles, createProfile, updateProfile } = useProfiles();
const { templates } = usePromptTemplates();
const { presets } = usePresets();
const { personas, createPersona } = usePersonas();
const { models } = useModels({ pageSize: 100 });

// Reka UI's Combobox forbids an item value of "" (it reserves the empty string
// for the cleared state), so the "None" option uses a sentinel that maps back
// to null on submit.
const NONE = "__none__";

function toOptions(list: { id: string; name: string }[], noneLabel: string) {
  return [{ label: noneLabel, value: NONE }, ...list.map((x) => ({ label: x.name, value: x.id }))];
}

// Stable reference so the large model list isn't re-patched on every render
// (an inline array crashes Reka UI's combobox popper — see ProfileForm).
// Models are registries labelled by display_name, not the generic `name`.
const modelOptions = computed(() => [
  { label: t("setup.selectModel"), value: NONE },
  ...models.value.map((m) => ({ label: m.display_name, value: m.id })),
]);

function labelFor(list: { id: string; name: string }[], id: string, noneLabel: string) {
  return list.find((x) => x.id === id)?.name ?? noneLabel;
}

function modelLabelFor(id: string) {
  return models.value.find((m) => m.id === id)?.display_name ?? t("setup.selectModel");
}

// ── Quick persona creation (shown inline when none exist yet) ───
const quickPersonaName = ref("");
const creatingPersona = ref(false);

async function quickCreatePersona() {
  if (!quickPersonaName.value.trim()) return;
  creatingPersona.value = true;
  try {
    const created = await createPersona(quickPersonaName.value.trim(), true);
    if (created) {
      followUpPersonaId.value = created.id;
      quickPersonaName.value = "";
      toast.success(t("setup.toast.personaCreated"));
    } else {
      toast.error(t("setup.toast.personaFailed"));
    }
  } finally {
    creatingPersona.value = false;
  }
}

// Profiles missing a model (e.g. an ST import that was never finished) can't
// actually start a chat — surface them so the user can resume instead of
// losing track of them the moment they navigate away.
const incompleteProfiles = computed(() => profiles.value.filter((p) => !p.model_id));

// ── Step 2: manual profile creation ──────────────────────
async function onManualSubmit(payload: ProfileCreate) {
  if (!payload.model_id) {
    toast.error(t("setup.toast.pickModel"));
    return;
  }
  const res = await createProfile({ ...payload, is_default: true });
  if (res) {
    toast.success(t("setup.toast.profileCreated"));
    emit("complete");
  } else {
    toast.error(t("setup.toast.profileFailed"));
  }
}

// ── Step 2: import ST preset ─────────────────────────────
const showImportModal = ref(false);

// General "finish this profile" state — covers both a just-imported profile
// and resuming a previously-abandoned incomplete one.
const profileToFinish = ref<{ id: string; name: string } | null>(null);
const followUpModelId = ref(NONE);
const followUpPersonaId = ref(NONE);
const finishingImport = ref(false);

function onImported(result: STImportResult) {
  if (!result.profile_id) return;
  profileToFinish.value = {
    id: result.profile_id,
    name: result.profile_name ?? t("setup.importedProfileFallback"),
  };
  showImportModal.value = false;
}

function resumeIncompleteProfile(profile: { id: string; name: string }) {
  profileToFinish.value = { id: profile.id, name: profile.name };
}

async function finishImportSetup() {
  if (!profileToFinish.value) return;
  if (followUpModelId.value === NONE) {
    toast.error(t("setup.toast.pickModel"));
    return;
  }
  finishingImport.value = true;
  try {
    const res = await updateProfile(profileToFinish.value.id, {
      model_id: followUpModelId.value === NONE ? null : followUpModelId.value,
      persona_id: followUpPersonaId.value === NONE ? null : followUpPersonaId.value,
      is_default: true,
    });
    if (res) {
      toast.success(t("setup.toast.profileReady"));
      emit("complete");
    } else {
      toast.error(t("setup.toast.finishFailed"));
    }
  } finally {
    finishingImport.value = false;
  }
}
</script>

<template>
  <div v-if="visible" class="space-y-4">
    <div v-if="createPath === 'choose' && !profileToFinish">
      <!-- Unfinished profiles: resume instead of losing track of them -->
      <div
        v-if="incompleteProfiles.length > 0"
        class="mb-4 rounded-xl border border-warning/30 bg-warning/5 p-4"
      >
        <p class="mb-2 text-xs font-medium text-warning">
          {{
            incompleteProfiles.length === 1
              ? $t("setup.unfinishedProfile")
              : $t("setup.unfinishedProfiles", { count: incompleteProfiles.length })
          }}
        </p>
        <div class="space-y-2">
          <div
            v-for="p in incompleteProfiles"
            :key="p.id"
            class="flex items-center justify-between rounded-lg bg-base-300/40 px-3 py-2"
          >
            <span class="text-sm text-foreground">{{ p.name }}</span>
            <button
              type="button"
              class="rounded-lg border px-3 py-1.5 text-xs font-medium text-foreground transition-colors hover:bg-base-300"
              @click="resumeIncompleteProfile(p)"
            >
              {{ $t("setup.finishSetup") }}
            </button>
          </div>
        </div>
      </div>

      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <button
          class="flex flex-col items-center gap-3 rounded-xl border bg-base-200/50 p-6 text-center transition-colors hover:border-primary/40 hover:bg-base-300"
          @click="createPath = 'manual'"
        >
          <AppIcon name="i-lucide-sliders-horizontal" class="size-8 text-primary" />
          <span class="font-story text-sm font-semibold text-foreground">{{
            $t("setup.createManually")
          }}</span>
          <span class="text-xs text-muted-foreground">{{ $t("setup.createManuallyHint") }}</span>
        </button>
        <button
          class="flex flex-col items-center gap-3 rounded-xl border bg-base-200/50 p-6 text-center transition-colors hover:border-primary/40 hover:bg-base-300"
          @click="showImportModal = true"
        >
          <AppIcon name="i-lucide-upload" class="size-8 text-primary" />
          <span class="font-story text-sm font-semibold text-foreground">{{
            $t("setup.importPreset")
          }}</span>
          <span class="text-xs text-muted-foreground">{{ $t("setup.importPresetHint") }}</span>
        </button>
      </div>
    </div>

    <div v-else-if="createPath === 'manual'" class="space-y-4">
      <!-- No personas yet: offer to create one before the form's persona dropdown is reached -->
      <div v-if="personas.length === 0" class="rounded-xl border bg-base-200/50 p-5">
        <span class="mb-1.5 block text-xs font-medium text-muted-foreground">{{
          $t("setup.noPersonaYet")
        }}</span>
        <div class="flex items-center gap-2">
          <input
            v-model="quickPersonaName"
            type="text"
            :placeholder="$t('setup.personaNamePlaceholder')"
            class="h-11 w-full rounded-lg border bg-base-100 px-3 text-sm text-foreground placeholder:text-muted-foreground/50 focus:ring-1 focus:ring-primary focus:outline-none"
            @keydown.enter="quickCreatePersona"
          />
          <button
            type="button"
            class="flex h-11 shrink-0 items-center gap-1.5 rounded-lg border px-3 text-sm text-foreground transition-colors hover:bg-base-300 disabled:opacity-50"
            :disabled="creatingPersona || !quickPersonaName.trim()"
            @click="quickCreatePersona"
          >
            <AppIcon
              :name="creatingPersona ? 'i-lucide-loader-2' : 'i-lucide-plus'"
              class="size-4"
              :class="{ 'animate-spin': creatingPersona }"
            />
            {{ $t("setup.create") }}
          </button>
        </div>
      </div>

      <ProfileForm
        :templates="templates"
        :presets="presets"
        :personas="personas"
        :models="models"
        @submit="onManualSubmit"
        @cancel="createPath = 'choose'"
      />
    </div>

    <!-- Attach a model to finish a just-imported or previously-abandoned profile -->
    <div v-if="profileToFinish" class="rounded-xl border bg-base-200/50 p-6">
      <h2 class="mb-4 font-story text-sm font-semibold tracking-wide text-foreground">
        {{ $t("setup.attachModel") }}
      </h2>
      <p class="mb-4 text-xs text-muted-foreground">
        {{ $t("setup.attachModelHint", { name: profileToFinish.name }) }}
      </p>
      <div class="space-y-4">
        <div>
          <span class="mb-1 block text-xs font-medium text-muted-foreground">{{
            $t("setup.model")
          }}</span>
          <SelectMenu
            v-model="followUpModelId"
            :items="modelOptions"
            value-key="value"
            :search-input="true"
          >
            <button
              type="button"
              class="flex h-11 w-full items-center justify-between gap-1.5 rounded-lg border bg-base-300/40 px-3 text-sm text-foreground outline-none"
            >
              <span class="flex min-w-0 items-center gap-2">
                <AppIcon name="i-lucide-cpu" class="size-4 shrink-0 text-muted-foreground" />
                <span class="truncate">{{ modelLabelFor(followUpModelId) }}</span>
              </span>
              <AppIcon name="i-lucide-chevron-down" class="size-4 shrink-0 text-muted-foreground" />
            </button>
          </SelectMenu>
        </div>

        <div>
          <span class="mb-1 block text-xs font-medium text-muted-foreground">{{
            $t("setup.persona")
          }}</span>

          <!-- No personas yet: guide the user to create one first -->
          <div v-if="personas.length === 0" class="flex items-center gap-2">
            <input
              v-model="quickPersonaName"
              type="text"
              :placeholder="$t('setup.personaNamePlaceholder')"
              class="h-11 w-full rounded-lg border bg-base-300/40 px-3 text-sm text-foreground placeholder:text-muted-foreground/50 focus:ring-1 focus:ring-primary focus:outline-none"
              @keydown.enter="quickCreatePersona"
            />
            <button
              type="button"
              class="flex h-11 shrink-0 items-center gap-1.5 rounded-lg border px-3 text-sm text-foreground transition-colors hover:bg-base-300 disabled:opacity-50"
              :disabled="creatingPersona || !quickPersonaName.trim()"
              @click="quickCreatePersona"
            >
              <AppIcon
                :name="creatingPersona ? 'i-lucide-loader-2' : 'i-lucide-plus'"
                class="size-4"
                :class="{ 'animate-spin': creatingPersona }"
              />
              {{ $t("setup.create") }}
            </button>
          </div>

          <SelectMenu
            v-else
            v-model="followUpPersonaId"
            :items="toOptions(personas, $t('setup.noPersona'))"
            value-key="value"
            :search-input="false"
          >
            <button
              type="button"
              class="flex h-11 w-full items-center justify-between gap-1.5 rounded-lg border bg-base-300/40 px-3 text-sm text-foreground outline-none"
            >
              <span class="flex min-w-0 items-center gap-2">
                <AppIcon name="i-lucide-user" class="size-4 shrink-0 text-muted-foreground" />
                <span class="truncate">{{
                  labelFor(personas, followUpPersonaId, $t("setup.noPersona"))
                }}</span>
              </span>
              <AppIcon name="i-lucide-chevron-down" class="size-4 shrink-0 text-muted-foreground" />
            </button>
          </SelectMenu>
        </div>

        <div class="flex items-center gap-3">
          <button
            class="flex h-9 items-center gap-2 rounded-lg bg-primary px-5 text-sm font-medium text-primary-content disabled:opacity-50"
            :disabled="finishingImport"
            @click="finishImportSetup"
          >
            <AppIcon
              :name="finishingImport ? 'i-lucide-loader-2' : 'i-lucide-check'"
              class="size-4"
              :class="{ 'animate-spin': finishingImport }"
            />
            {{ $t("setup.finish") }}
          </button>
          <button
            class="rounded-lg border px-4 py-2 text-sm text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground"
            @click="profileToFinish = null"
          >
            {{ $t("common.back") }}
          </button>
        </div>
      </div>
    </div>

    <div class="flex items-center justify-between">
      <button
        class="text-xs text-muted-foreground underline-offset-2 hover:text-foreground hover:underline"
        @click="emit('skip')"
      >
        {{ $t("setup.doManually") }}
      </button>
    </div>
  </div>

  <ImportPresetModal
    v-if="showImportModal"
    @close="showImportModal = false"
    @imported="onImported"
  />
</template>
