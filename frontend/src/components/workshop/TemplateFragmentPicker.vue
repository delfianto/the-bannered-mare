<script setup lang="ts">
import { computed, ref, watch } from "vue";
import Modal from "@/components/shared/Modal.vue";
import { usePromptFragments } from "@/composables/usePromptFragments";
import type { components } from "@/api/schema";

type Attachment = components["schemas"]["TemplateFragmentResponse"];
const props = defineProps<{
  show: boolean;
  attachments: Attachment[];
  attach: (fragmentId: string, position: string, ordinal: number) => Promise<void>;
}>();

const emit = defineEmits<{ close: [] }>();
const { fragments, loading, error, page, hasMore, loadPage } = usePromptFragments({
  autoLoad: false,
});
const positions = ["after_system", "pre_history", "post_history"] as const;
const fragmentId = ref("");
let requestedPage = 1;
const position = ref<(typeof positions)[number]>(positions[0]);
const saving = ref(false);
const saveError = ref("");
const available = computed(() =>
  fragments.value.filter(
    (fragment) => !props.attachments.some((a) => a.fragment_id === fragment.id),
  ),
);

watch(
  () => props.show,
  (show) => {
    if (!show) return;
    position.value = positions[0];
    saveError.value = "";
    moveTo(1);
  },
  { immediate: true },
);

function moveTo(next: number) {
  requestedPage = next;
  fragmentId.value = "";
  void loadPage(next);
}

function close() {
  if (!saving.value) emit("close");
}

async function submit() {
  if (!fragmentId.value || saving.value) return;
  saving.value = true;
  saveError.value = "";
  const ordinal =
    Math.max(
      -1,
      ...props.attachments.filter((a) => a.position === position.value).map((a) => a.ordinal),
    ) + 1;
  try {
    await props.attach(fragmentId.value, position.value, ordinal);
    emit("close");
  } catch (failure) {
    saveError.value = failure instanceof Error ? failure.message : String(failure);
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <Modal :show="show" :title="$t('connections.template.attachFragment')" @close="close">
    <form class="space-y-4" @submit.prevent="submit">
      <p v-if="error" role="alert" class="text-sm text-error">{{ error.message }}</p>
      <p v-else-if="loading" role="status" class="text-sm">{{ $t("common.loading") }}</p>
      <p v-else-if="!available.length" class="text-sm">
        {{ $t("connections.template.noAvailableFragments") }}
      </p>
      <label v-else class="block">
        <span class="mb-1 block text-sm">{{ $t("connections.template.fragmentChoice") }}</span>
        <select v-model="fragmentId" class="select w-full" :disabled="saving" required>
          <option disabled value="">{{ $t("connections.template.fragmentChoice") }}</option>
          <option v-for="fragment in available" :key="fragment.id" :value="fragment.id">
            {{ fragment.name }}
          </option>
        </select>
      </label>
      <div v-if="page > 1 || hasMore || error" class="flex gap-2">
        <button
          v-if="page > 1"
          type="button"
          class="btn btn-ghost min-h-11"
          :disabled="loading || saving"
          @click="moveTo(page - 1)"
        >
          {{ $t("common.back") }}
        </button>
        <button
          v-if="hasMore"
          type="button"
          class="btn btn-ghost min-h-11"
          :disabled="loading || saving"
          @click="moveTo(page + 1)"
        >
          {{ $t("setup.next") }}
        </button>
        <button
          v-if="error"
          type="button"
          class="btn btn-ghost min-h-11"
          @click="moveTo(requestedPage)"
        >
          {{ $t("common.retry") }}
        </button>
      </div>
      <label class="block">
        <span class="mb-1 block text-sm">{{ $t("connections.template.fragmentPosition") }}</span>
        <select v-model="position" class="select w-full" :disabled="saving">
          <option v-for="item in positions" :key="item" :value="item">
            {{ $t(`connections.template.positions.${item}`) }}
          </option>
        </select>
      </label>
      <p v-if="saveError" role="alert" class="text-sm text-error">{{ saveError }}</p>
      <div class="flex justify-end gap-2">
        <button type="button" class="btn btn-ghost min-h-11" :disabled="saving" @click="close">
          {{ $t("common.cancel") }}
        </button>
        <button
          type="submit"
          class="btn btn-primary min-h-11"
          :disabled="!fragmentId || saving || loading"
        >
          {{ $t(saving ? "common.saving" : "connections.template.attachFragment") }}
        </button>
      </div>
    </form>
  </Modal>
</template>
