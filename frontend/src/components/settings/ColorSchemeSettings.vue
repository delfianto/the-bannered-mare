<script setup lang="ts">
import { useTheme } from "@/composables/useTheme";
import { useCustomTheme } from "@/composables/useCustomTheme";
import { COLOR_PRESETS } from "@/constants/colorPresets";
import ThemeEditor from "./ThemeEditor.vue";

const { isDark, toggleTheme, colorScheme, setColorScheme } = useTheme();
const { custom } = useCustomTheme();

function previewBg(preset: (typeof COLOR_PRESETS)[number]) {
  return isDark.value ? preset.preview.backgroundDark : preset.preview.background;
}
</script>

<template>
  <!-- Color Scheme — full width below, room for many themes -->
  <section>
    <h3
      class="mb-3 font-story text-sm font-semibold tracking-widest text-muted-foreground uppercase"
    >
      {{ $t("settings.interface.colorScheme") }}
    </h3>
    <div class="space-y-5 rounded-xl border bg-base-200/50 p-5">
      <!-- Dark mode toggle -->
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-3">
          <AppIcon :name="isDark ? 'i-lucide-moon' : 'i-lucide-sun'" class="size-5 text-primary" />
          <div>
            <p class="text-sm font-medium text-foreground">
              {{ $t("settings.interface.darkMode") }}
            </p>
            <p class="text-xs text-muted-foreground">
              {{ $t("settings.interface.darkModeDescription") }}
            </p>
          </div>
        </div>
        <AppToggle :model-value="isDark" aria-label="Dark mode" @change="toggleTheme" />
      </div>

      <!-- Divider -->
      <div class="h-px bg-border" />

      <!-- Preset grid -->
      <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6">
        <button
          v-for="preset in COLOR_PRESETS"
          :key="preset.id"
          class="group relative flex flex-col items-center gap-2 rounded-xl p-2.5 transition-all"
          :class="
            colorScheme === preset.id
              ? 'ring-2 ring-primary bg-base-300/30'
              : 'hover:bg-base-300/20'
          "
          :aria-label="`Select ${preset.name} color scheme`"
          @click="setColorScheme(preset.id)"
        >
          <!-- Mini UI mockup -->
          <div
            class="aspect-4/3 w-full overflow-hidden rounded-lg border transition-transform group-hover:scale-1.02"
          >
            <div class="flex h-full">
              <!-- Sidebar strip -->
              <div class="w-2.5 shrink-0" :style="{ backgroundColor: previewBg(preset) }">
                <div
                  class="mx-auto mt-2 size-1.5 rounded-full"
                  :style="{ backgroundColor: preset.preview.primary }"
                />
              </div>
              <!-- Main content area -->
              <div class="flex flex-1 flex-col" :style="{ backgroundColor: previewBg(preset) }">
                <!-- Header bar -->
                <div class="h-1.5 w-full" :style="{ backgroundColor: preset.preview.primary }" />
                <!-- Content placeholder -->
                <div class="flex-1 p-1.5">
                  <div
                    class="mb-1 h-1 w-3/4 rounded-full opacity-40"
                    :style="{ backgroundColor: preset.preview.primary }"
                  />
                  <div class="flex gap-1">
                    <div
                      class="size-3 rounded opacity-20"
                      :style="{ backgroundColor: preset.preview.primary }"
                    />
                    <div
                      class="size-3 rounded opacity-20"
                      :style="{ backgroundColor: preset.preview.primary }"
                    />
                    <div
                      class="size-3 rounded opacity-20"
                      :style="{ backgroundColor: preset.preview.primary }"
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Active checkmark -->
          <div
            v-if="colorScheme === preset.id"
            class="absolute top-1.5 right-1.5 flex size-5 items-center justify-center rounded-full bg-primary text-primary-content"
          >
            <AppIcon name="i-lucide-check" class="size-3" />
          </div>

          <!-- Label -->
          <div class="text-center">
            <p class="font-story text-2xs font-semibold tracking-wide text-foreground">
              {{ preset.name }}
            </p>
            <p class="text-4xs text-muted-foreground">{{ preset.description }}</p>
          </div>
        </button>

        <!-- Custom theme card -->
        <button
          class="group relative flex flex-col items-center gap-2 rounded-xl p-2.5 transition-all"
          :class="
            colorScheme === 'custom' ? 'bg-base-300/30 ring-2 ring-primary' : 'hover:bg-base-300/20'
          "
          aria-label="Custom theme"
          @click="setColorScheme('custom')"
        >
          <div
            class="aspect-4/3 w-full overflow-hidden rounded-lg border transition-transform group-hover:scale-1.02"
          >
            <div class="flex h-full" :style="{ backgroundColor: custom.base100 }">
              <div class="w-2.5 shrink-0" :style="{ backgroundColor: custom.base200 }">
                <div
                  class="mx-auto mt-2 size-1.5 rounded-full"
                  :style="{ backgroundColor: custom.primary }"
                />
              </div>
              <div class="flex flex-1 flex-col">
                <div class="h-1.5 w-full" :style="{ backgroundColor: custom.primary }" />
                <div class="flex flex-1 items-center justify-center">
                  <AppIcon
                    name="i-lucide-palette"
                    class="size-4"
                    :style="{ color: custom.primary }"
                  />
                </div>
              </div>
            </div>
          </div>

          <!-- Active checkmark -->
          <div
            v-if="colorScheme === 'custom'"
            class="absolute top-1.5 right-1.5 flex size-5 items-center justify-center rounded-full bg-primary text-primary-content"
          >
            <AppIcon name="i-lucide-check" class="size-3" />
          </div>

          <!-- Label -->
          <div class="text-center">
            <p class="font-story text-2xs font-semibold tracking-wide text-foreground">Custom</p>
            <p class="text-4xs text-muted-foreground">Your own palette</p>
          </div>
        </button>
      </div>

      <ThemeEditor v-if="colorScheme === 'custom'" />
    </div>
  </section>
</template>
