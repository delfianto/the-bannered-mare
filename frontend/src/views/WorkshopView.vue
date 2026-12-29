<script setup lang="ts">
import PageContainer from "@/components/layout/PageContainer.vue";

const sections = [
  {
    label: "nav.connections",
    links: [
      { label: "connections.tabs.providers", to: "/connections?tab=providers" },
      { label: "connections.tabs.models", to: "/connections?tab=models" },
    ],
  },
  {
    label: "nav.profiles",
    links: [
      { label: "profiles.tabs.profiles", to: "/loadouts?tab=profiles" },
      { label: "connections.tabs.presets", to: "/loadouts?tab=presets" },
      { label: "connections.tabs.templates", to: "/loadouts?tab=templates" },
      { label: "connections.tabs.fragments", to: "/loadouts?tab=fragments" },
    ],
  },
  {
    label: "cardTools.sectionTitle",
    links: [{ label: "cardTools.title", to: "/workshop/cards" }],
  },
  {
    label: "settings.tabs.logs",
    links: [{ label: "settings.tabs.logs", to: "/settings?tab=logs" }],
  },
];
</script>

<template>
  <PageContainer :title="$t('nav.workshop')">
    <div class="grid grid-cols-[repeat(auto-fit,minmax(min(100%,14rem),1fr))] gap-5">
      <section v-for="section in sections" :key="section.label" class="min-w-0 border-t pt-4">
        <h2 class="mb-2 font-story text-xl">{{ $t(section.label) }}</h2>
        <ul>
          <li v-for="link in section.links" :key="link.to">
            <RouterLink :to="link.to" class="flex min-h-11 items-center gap-2 py-2 hover:underline">
              {{ $t(link.label) }} <AppIcon name="i-lucide-arrow-right" class="size-4 shrink-0" />
            </RouterLink>
          </li>
        </ul>
      </section>
    </div>
  </PageContainer>
</template>
