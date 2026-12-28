<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useSuggestionSettings } from "@/composables/useSuggestionSettings";
import { SUPPORTED_LOCALES, setLocale } from "@/i18n";

const { replySuggestionsEnabled, autoGenerateTones } = useSuggestionSettings();
const { locale } = useI18n();
const currentLocale = computed({
  get: () => locale.value,
  set: (val: string) => setLocale(val),
});
</script>

<template>
  <!-- Behavior Section -->
  <section class="flex flex-col">
    <h3
      class="mb-3 font-story text-sm font-semibold tracking-widest text-muted-foreground uppercase"
    >
      {{ $t("settings.interface.behavior") }}
    </h3>
    <div class="flex-1 space-y-5 rounded-xl border bg-base-200/50 p-5">
      <!-- Reply suggestions (master switch for the whole suggestions bar) -->
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-3">
          <AppIcon name="i-lucide-sparkles" class="size-5 text-primary" />
          <div>
            <p class="text-sm font-medium text-foreground">
              {{ $t("settings.interface.replySuggestions") }}
            </p>
            <p class="text-xs text-muted-foreground">
              {{ $t("settings.interface.replySuggestionsDescription") }}
            </p>
          </div>
        </div>
        <AppToggle
          :model-value="replySuggestionsEnabled"
          aria-label="Enable reply suggestions"
          @change="replySuggestionsEnabled = !replySuggestionsEnabled"
        />
      </div>

      <!-- Divider -->
      <div class="h-px bg-border" />

      <!-- Auto-generate tone (only meaningful while the master is on) -->
      <div
        class="flex items-center justify-between transition-opacity"
        :class="replySuggestionsEnabled ? '' : 'opacity-50'"
      >
        <div class="flex items-center gap-3">
          <AppIcon name="i-lucide-drama" class="size-5 text-primary" />
          <div>
            <p class="text-sm font-medium text-foreground">
              {{ $t("settings.interface.autoTones") }}
            </p>
            <p class="text-xs text-muted-foreground">
              {{ $t("settings.interface.autoTonesDescription") }}
            </p>
          </div>
        </div>
        <AppToggle
          :model-value="autoGenerateTones"
          :disabled="!replySuggestionsEnabled"
          aria-label="Auto-generate tone"
          @change="autoGenerateTones = !autoGenerateTones"
        />
      </div>

      <!-- Divider -->
      <div class="h-px bg-border" />

      <!-- Language -->
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-3">
          <AppIcon name="i-lucide-languages" class="size-5 text-primary" />
          <div>
            <p class="text-sm font-medium text-foreground">
              {{ $t("settings.interface.language") }}
            </p>
            <p class="text-xs text-muted-foreground">
              {{ $t("settings.interface.languageDescription") }}
            </p>
          </div>
        </div>
        <SelectMenu
          v-model="currentLocale"
          :items="SUPPORTED_LOCALES.map((l) => ({ label: l.name, value: l.code }))"
          value-key="value"
          :search-input="false"
        >
          <button
            class="flex h-9 min-w-35 items-center gap-1.5 rounded-lg border bg-base-300/40 px-3 text-sm text-foreground transition-all outline-none hover:border-muted-foreground/30"
          >
            {{ SUPPORTED_LOCALES.find((l) => l.code === currentLocale)?.name }}
            <AppIcon name="i-lucide-chevron-down" class="size-3.5 text-muted-foreground" />
          </button>
        </SelectMenu>
      </div>
    </div>
  </section>
</template>
