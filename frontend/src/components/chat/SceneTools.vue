<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import Modal from "@/components/shared/Modal.vue";
import Tabs from "@/components/shared/Tabs.vue";
import ChatDrawerSettingsTab from "./ChatDrawerSettingsTab.vue";
import ChatDrawerSessionTab from "./ChatDrawerSessionTab.vue";
import ChatDrawerLogsTab from "./ChatDrawerLogsTab.vue";

defineProps<{
  show: boolean;
  modeless: boolean;
  top: number;
  characterId: string;
  chatId: string;
  sessionTitle: string;
  currentModelId: string | null;
  currentModelName: string | null;
  currentTaskModelId?: string | null;
  currentProfileName?: string | null;
  currentPersonaId?: string | null;
}>();

const emit = defineEmits<{
  close: [];
  changeModel: [modelId: string];
  changeTaskModel: [modelId: string | null];
  applyProfile: [profileId: string];
  changePersona: [personaId: string | null];
  rename: [title: string];
  delete: [];
}>();

const { t } = useI18n();
const section = defineModel<string>("section", { required: true });
const sections = computed(() => [
  { key: "story", label: t("chat.toolsStory") },
  { key: "setup", label: t("chat.toolsSetup") },
]);
const inspection = ref("session");
const inspectionTabs = computed(() => [
  { key: "session", label: t("chat.toolsPrompt") },
  { key: "logs", label: t("chat.drawer.tabs.logs") },
]);
const inspecting = ref(false);
</script>

<template>
  <Modal
    :show="show"
    :modeless="modeless"
    :top="top"
    :title="t('chat.sceneTools')"
    placement="end"
    @close="emit('close')"
  >
    <template #toolbar>
      <Tabs v-model="section" :tabs="sections" class="shrink-0" />
    </template>

    <template v-if="show && section === 'story'">
      <slot name="story" />
    </template>

    <template v-if="show && section === 'setup'">
      <button
        class="btn btn-ghost min-h-11 w-full justify-start rounded-none border-b px-4 text-start"
        :aria-expanded="inspecting"
        @click="inspecting = !inspecting"
      >
        {{ t(inspecting ? "chat.toolsBackToSetup" : "chat.toolsInspect") }}
      </button>

      <template v-if="inspecting">
        <Tabs v-model="inspection" :tabs="inspectionTabs" />
        <ChatDrawerSessionTab v-if="inspection === 'session'" :chat-id="chatId" />
        <ChatDrawerLogsTab v-else :chat-id="chatId" />
      </template>
      <template v-else>
        <slot name="setup" />
        <ChatDrawerSettingsTab
          :chat-id="chatId"
          :character-id="characterId"
          :session-title="sessionTitle"
          :current-model-id="currentModelId"
          :current-model-name="currentModelName"
          :current-task-model-id="currentTaskModelId"
          :current-profile-name="currentProfileName"
          :current-persona-id="currentPersonaId"
          @change-model="emit('changeModel', $event)"
          @change-task-model="emit('changeTaskModel', $event)"
          @apply-profile="emit('applyProfile', $event)"
          @change-persona="emit('changePersona', $event)"
          @rename="emit('rename', $event)"
          @delete="emit('delete')"
          @close="emit('close')"
        />
      </template>
    </template>
  </Modal>
</template>
