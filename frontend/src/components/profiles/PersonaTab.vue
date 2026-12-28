<script setup lang="ts">
import { ref } from "vue";
import type { components } from "@/api/schema";
import { usePersonas } from "@/composables/usePersonas";
import { useKeyedConfirmAction } from "@/composables/useConfirmAction";
import { DEFAULT_PERSONA_PORTRAIT, recoverPersonaPortrait } from "@/utils/avatar";
import Modal from "@/components/shared/Modal.vue";

type PersonaResponse = components["schemas"]["PersonaResponse"];

const { personas, loading, error, savePersona, deletePersona, setDefaultPersona } = usePersonas();

// ── Form state ──────────────────────────────────────────
const showForm = ref(false);
const editingId = ref<string | null>(null);
const formName = ref("");
const formDescription = ref("");
const formIsDefault = ref(false);
const formAvatarFile = ref<File | null>(null);
const formSaving = ref(false);

// ── Delete state ────────────────────────────────────────

// ── Create / Edit form ──────────────────────────────────
function openCreateForm() {
  editingId.value = null;
  formName.value = "";
  formDescription.value = "";
  formIsDefault.value = false;
  formAvatarFile.value = null;
  showForm.value = true;
}

function openEditForm(persona: PersonaResponse) {
  editingId.value = persona.id;
  formName.value = persona.name;
  formDescription.value = persona.description || "";
  formIsDefault.value = persona.is_default;
  formAvatarFile.value = null;
  showForm.value = true;
}

function cancelForm() {
  showForm.value = false;
  editingId.value = null;
}

function onAvatarChange(event: Event) {
  const target = event.target as HTMLInputElement;
  formAvatarFile.value = target.files?.[0] || null;
}

async function saveForm() {
  if (!formName.value.trim()) return;
  formSaving.value = true;

  try {
    const formData = new FormData();
    formData.append("name", formName.value);
    formData.append("description", formDescription.value);
    formData.append("is_default", String(formIsDefault.value));
    if (formAvatarFile.value) {
      formData.append("avatar", formAvatarFile.value);
    }

    // usePersonas owns the HTTP + local-list reconciliation (single-default
    // invariant, replace-or-prepend); it returns null and surfaces `error` on
    // failure. Only close the form on success.
    const saved = await savePersona(formData, editingId.value);
    if (saved) {
      showForm.value = false;
      editingId.value = null;
    }
  } finally {
    formSaving.value = false;
  }
}

// ── Delete (two-step confirm, auto-disarms) ─────────────
const {
  isArmed: isDeleteArmed,
  trigger: onDeleteClick,
  reset: cancelDelete,
} = useKeyedConfirmAction();

// ── Set Default ─────────────────────────────────────────
async function setDefault(personaId: string) {
  await setDefaultPersona(personaId);
}
</script>

<template>
  <div class="mx-auto w-full max-w-7xl animate-fade-in-up">
    <Teleport defer to="#loadout-tab-action">
      <button class="btn btn-primary min-h-11 gap-2" @click="openCreateForm">
        <AppIcon name="i-lucide-plus" class="size-4" />
        {{ $t("settings.persona.createPersona") }}
      </button>
    </Teleport>

    <!-- Create/Edit form (modal — keeps the list in view behind it) -->
    <Modal
      :show="showForm"
      :title="editingId ? $t('settings.persona.editPersona') : $t('settings.persona.newPersona')"
      max-width="xl"
      @close="cancelForm"
    >
      <div class="space-y-4">
        <label class="block">
          <span class="mb-1 block text-xs font-medium text-muted-foreground">{{
            $t("settings.persona.name")
          }}</span>
          <input
            v-model="formName"
            type="text"
            :placeholder="$t('settings.persona.namePlaceholder')"
            class="w-full rounded-lg border bg-base-100 px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground/50 focus:ring-1 focus:ring-primary focus:outline-none"
          />
        </label>
        <label class="block">
          <span class="mb-1 block text-xs font-medium text-muted-foreground">{{
            $t("settings.persona.description")
          }}</span>
          <textarea
            v-model="formDescription"
            rows="3"
            :placeholder="$t('settings.persona.descriptionPlaceholder')"
            class="w-full resize-y rounded-lg border bg-base-100 px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground/50 focus:ring-1 focus:ring-primary focus:outline-none"
          />
        </label>
        <div class="flex items-center gap-3">
          <label class="flex items-center gap-2 text-sm text-foreground">
            <input
              v-model="formIsDefault"
              type="checkbox"
              class="rounded text-primary focus:ring-primary"
            />
            {{ $t("settings.persona.setAsDefault") }}
          </label>
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted-foreground">{{
            $t("settings.persona.avatar")
          }}</label>
          <input
            type="file"
            accept="image/*"
            class="w-full text-sm text-muted-foreground file:mr-3 file:rounded-lg file:border file:border-border file:bg-base-100 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-foreground hover:file:bg-base-300"
            @change="onAvatarChange"
          />
        </div>
        <div class="flex items-center gap-3">
          <button
            class="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-content transition-colors hover:bg-primary/90 disabled:opacity-50"
            :disabled="formSaving || !formName.trim()"
            @click="saveForm"
          >
            <span v-if="formSaving" class="flex items-center gap-2">
              <AppIcon name="i-lucide-loader-2" class="size-3.5 animate-spin" />
              {{ $t("common.saving") }}
            </span>
            <span v-else>
              {{
                editingId
                  ? $t("settings.persona.saveChanges")
                  : $t("settings.persona.createPersona")
              }}
            </span>
          </button>
          <button
            class="rounded-lg border px-4 py-2 text-sm text-muted-foreground transition-colors hover:bg-base-300 hover:text-foreground"
            @click="cancelForm"
          >
            {{ $t("common.cancel") }}
          </button>
        </div>
      </div>
    </Modal>

    <!-- Loading State -->
    <div v-if="loading" class="flex items-center justify-center py-16">
      <AppIcon name="i-lucide-loader-2" class="size-6 animate-spin text-muted-foreground" />
    </div>

    <!-- Error State -->
    <div v-else-if="error" class="rounded-xl border bg-base-200/50 p-8 text-center">
      <AppIcon name="i-lucide-alert-circle" class="mx-auto mb-2 size-8 text-muted-foreground" />
      <p class="text-sm text-muted-foreground">{{ error.message }}</p>
    </div>

    <!-- Empty State -->
    <div v-else-if="personas.length === 0" class="rounded-xl border bg-base-200/50 p-8 text-center">
      <AppIcon name="i-lucide-user-circle" class="mx-auto mb-2 size-8 text-muted-foreground" />
      <p class="text-sm text-muted-foreground">{{ $t("settings.persona.noPersonas") }}</p>
    </div>

    <ul v-else class="grid grid-cols-[repeat(auto-fit,minmax(min(100%,24rem),1fr))] gap-4">
      <li v-for="persona in personas" :key="persona.id" class="rounded-xl border bg-base-200/60">
        <div role="group" :aria-label="persona.name" class="flex h-full min-w-0 flex-col">
          <button
            type="button"
            class="group flex w-full min-w-0 flex-1 items-start gap-3 rounded-t-xl p-4 text-start wrap-anywhere hover:bg-base-300/60 sm:gap-4 sm:p-5"
            :aria-label="$t('settings.persona.editPersona')"
            :title="$t('settings.persona.editPersona')"
            @click="openEditForm(persona)"
          >
            <span
              class="relative grid size-14 shrink-0 sm:size-18 place-items-center overflow-hidden rounded-lg bg-base-300/60 ring-1 ring-border"
            >
              <AppIcon
                name="i-lucide-user-circle"
                class="size-7 text-muted-foreground"
                aria-hidden="true"
              />
              <img
                :key="persona.avatar_thumbnail || persona.avatar || DEFAULT_PERSONA_PORTRAIT"
                :src="persona.avatar_thumbnail || persona.avatar || DEFAULT_PERSONA_PORTRAIT"
                alt=""
                loading="lazy"
                class="absolute inset-0 size-full object-cover"
                @error="recoverPersonaPortrait($event.currentTarget as HTMLImageElement)"
              />
            </span>
            <span class="min-w-0 flex-1">
              <span class="flex items-start justify-between gap-2">
                <span
                  class="line-clamp-2 font-story text-xl leading-tight font-semibold group-hover:underline"
                >
                  {{ persona.name }}
                </span>
                <AppIcon
                  name="i-lucide-pencil"
                  class="mt-1 size-4 shrink-0 text-muted-foreground group-hover:text-primary"
                  aria-hidden="true"
                />
              </span>
              <span
                v-if="persona.description"
                class="mt-1 line-clamp-3 text-sm leading-relaxed text-muted-foreground"
              >
                {{ persona.description }}
              </span>
            </span>
          </button>

          <div
            class="flex min-w-0 flex-wrap items-center justify-end gap-1 border-t px-2 py-1 sm:px-4"
          >
            <span
              v-if="persona.is_default"
              class="me-auto rounded-full bg-primary/10 px-2 py-1 text-xs font-medium text-foreground"
            >
              {{ $t("settings.persona.default") }}
            </span>
            <button
              v-if="!persona.is_default"
              type="button"
              class="btn btn-ghost btn-square min-h-11 min-w-11 sm:min-h-9 sm:min-w-9"
              :aria-label="$t('settings.persona.setAsDefault')"
              :title="$t('settings.persona.setAsDefault')"
              @click="setDefault(persona.id)"
            >
              <AppIcon name="i-lucide-star" class="size-4" />
            </button>
            <button
              type="button"
              class="btn btn-ghost min-h-11 min-w-11 gap-1 px-2 sm:min-h-9 sm:min-w-9"
              :class="
                isDeleteArmed(persona.id) ? 'bg-error/10 text-error' : 'text-muted-foreground'
              "
              :aria-label="$t(isDeleteArmed(persona.id) ? 'common.confirm' : 'common.delete')"
              :title="$t(isDeleteArmed(persona.id) ? 'common.confirm' : 'common.delete')"
              @click.stop="onDeleteClick(persona.id, () => deletePersona(persona.id))"
              @mouseleave="cancelDelete"
              @blur="cancelDelete"
              @keydown.esc="cancelDelete"
            >
              <AppIcon
                :name="isDeleteArmed(persona.id) ? 'i-lucide-alert-triangle' : 'i-lucide-trash-2'"
                class="size-4"
              />
              <span v-if="isDeleteArmed(persona.id)" class="text-xs">{{
                $t("common.confirm")
              }}</span>
            </button>
          </div>
        </div>
      </li>
    </ul>
  </div>
</template>
