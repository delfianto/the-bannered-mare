<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { useModel } from "@/composables/useModel";
import { useProviders } from "@/composables/useProviders";
import { useAppToast } from "@/composables/useToast";
import Modal from "@/components/shared/Modal.vue";
import ModelForm from "./ModelForm.vue";
import type { components } from "@/api/schema";

defineProps<{
  show: boolean;
  prefill?: {
    provider_id?: string;
    model_identifier?: string;
    name?: string;
    metadata?: {
      max_context_length?: number | null;
      max_output_tokens?: number | null;
      supports_vision?: boolean | null;
      supports_reasoning?: boolean | null;
      supports_tools?: boolean | null;
      metadata_source?: string | null;
    };
  };
}>();

const emit = defineEmits<{
  close: [];
  created: [];
}>();

const { createModel, saving } = useModel();
const { providers } = useProviders();
const toast = useAppToast();
const { t } = useI18n();

async function onSubmit(payload: components["schemas"]["ModelCreate"]) {
  try {
    await createModel(payload);
    toast.success(t("connections.model.toast.created"));
    emit("created");
    emit("close");
  } catch {
    toast.error(t("connections.model.toast.createFailed"));
  }
}
</script>

<template>
  <Modal :show="show" :title="$t('connections.newModel')" max-width="2xl" @close="emit('close')">
    <ModelForm
      :providers="providers"
      :prefill="prefill"
      :saving="saving"
      @submit="onSubmit"
      @cancel="emit('close')"
    />
  </Modal>
</template>
