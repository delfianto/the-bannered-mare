<script setup lang="ts">
import { computed } from "vue";
import { useQueryState } from "@/composables/useQueryState";
import SettingsTabs from "@/components/settings/SettingsTabs.vue";
import InterfaceTab from "@/components/settings/InterfaceTab.vue";
import LogsTab from "@/components/settings/LogsTab.vue";
import AboutTab from "@/components/settings/AboutTab.vue";
import TabbedPageContainer from "@/components/layout/TabbedPageContainer.vue";

const { readQuery, patchQuery } = useQueryState();
const activeTab = computed({
  get() {
    const tab = readQuery("tab");
    return tab === "logs" || tab === "about" ? tab : "interface";
  },
  set(tab: string) {
    patchQuery({ tab: tab === "interface" ? undefined : tab });
  },
});
</script>

<template>
  <TabbedPageContainer :title="$t('settings.title')" :subtitle="$t('settings.subtitle')">
    <template #tabs>
      <SettingsTabs :active-tab="activeTab" @change="activeTab = $event" />
    </template>

    <InterfaceTab v-if="activeTab === 'interface'" />
    <LogsTab v-if="activeTab === 'logs'" />
    <AboutTab v-if="activeTab === 'about'" />
  </TabbedPageContainer>
</template>
