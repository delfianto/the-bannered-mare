<script setup lang="ts">
import ReadingSettings from "./ReadingSettings.vue";
import InterfaceBehaviorSettings from "./InterfaceBehaviorSettings.vue";
import TypographySettings from "./TypographySettings.vue";
import ColorSchemeSettings from "./ColorSchemeSettings.vue";
</script>

<template>
  <div class="mx-auto max-w-5xl animate-fade-in-up space-y-8">
    <div class="grid gap-8 lg:grid-cols-2">
      <ReadingSettings />
      <InterfaceBehaviorSettings />
    </div>
    <TypographySettings />
    <ColorSchemeSettings />
  </div>
</template>
