<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import PromptsTabs from "@/components/connections/PromptsTabs.vue";
import ProfilesTab from "@/components/profiles/ProfilesTab.vue";
import PersonaTab from "@/components/profiles/PersonaTab.vue";
import PresetsTab from "@/components/connections/PresetsTab.vue";
import TemplatesTab from "@/components/connections/TemplatesTab.vue";
import FragmentsTab from "@/components/connections/FragmentsTab.vue";
import TabbedPageContainer from "@/components/layout/TabbedPageContainer.vue";

const route = useRoute();
const router = useRouter();

const validTabs = ["profiles", "personas", "presets", "templates", "fragments"];

const activeTab = computed({
  get: () => {
    const tab = route.query.tab as string;
    return validTabs.includes(tab) ? tab : "profiles";
  },
  set: (tab: string) => {
    router.replace({ query: { tab } });
  },
});
const isPrompts = computed(
  () => activeTab.value === "templates" || activeTab.value === "fragments",
);

const titleKeys: Record<string, string> = {
  profiles: "profiles.title",
  templates: "nav.prompts",
  fragments: "nav.prompts",
  personas: "profiles.tabs.personas",
  presets: "connections.tabs.presets",
};
</script>

<template>
  <TabbedPageContainer
    :title="$t(titleKeys[activeTab])"
    :subtitle="$t(`profiles.sectionDescription.${activeTab}`)"
  >
    <template #headerActions>
      <div id="loadout-tab-action" class="flex flex-wrap items-center gap-2" />
    </template>
    <template v-if="isPrompts" #tabs>
      <PromptsTabs :active-tab="activeTab" @change="activeTab = $event" />
    </template>

    <ProfilesTab v-if="activeTab === 'profiles'" />
    <PersonaTab v-else-if="activeTab === 'personas'" />
    <PresetsTab v-else-if="activeTab === 'presets'" />
    <TemplatesTab v-else-if="activeTab === 'templates'" />
    <FragmentsTab v-else-if="activeTab === 'fragments'" />
  </TabbedPageContainer>
</template>
