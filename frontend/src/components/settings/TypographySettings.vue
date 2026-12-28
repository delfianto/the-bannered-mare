<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import {
  useTypography,
  TYPOGRAPHY_PRESETS,
  CHAT_FONTS,
  type TypographyPreset,
  type ChatFont,
} from "@/composables/useTypography";

const { typographyPreset, chatFont, narrativeItalics, setNarrativeItalics } = useTypography();
const { t } = useI18n();
const typographyPresetLabels: Record<TypographyPreset, string> = {
  storybook: "typographyStorybook",
  literary: "typographyLiterary",
  modern: "typographyModern",
  system: "typographySystem",
};

const chatFontLabels: Record<ChatFont, string> = {
  match: "chatFontMatch",
  newsreader: "chatFontNewsreader",
  literata: "chatFontLiterata",
  inter: "chatFontInter",
  georgia: "chatFontGeorgia",
};

const typographyOptions = computed(() =>
  TYPOGRAPHY_PRESETS.map((value) => ({
    value,
    label: t(`settings.interface.${typographyPresetLabels[value]}`),
  })),
);

const chatFontOptions = computed(() =>
  CHAT_FONTS.map((value) => ({
    value,
    label: t(`settings.interface.${chatFontLabels[value]}`),
  })),
);
</script>

<template>
  <!-- Typography — global pairing, chat override, and narrative treatment -->
  <section>
    <h3
      class="mb-3 font-story text-sm font-semibold tracking-widest text-muted-foreground uppercase"
    >
      {{ $t("settings.interface.typography") }}
    </h3>
    <div class="rounded-xl border bg-base-200/50 p-5">
      <div class="grid gap-5 lg:grid-cols-3">
        <div class="flex items-center justify-between gap-4 lg:block">
          <div class="mb-0 flex items-center gap-3 lg:mb-3">
            <AppIcon name="i-lucide-type" class="size-5 shrink-0 text-primary" />
            <div>
              <p class="text-sm font-medium text-foreground">
                {{ $t("settings.interface.globalTypography") }}
              </p>
              <p class="text-xs text-muted-foreground">
                {{ $t("settings.interface.globalTypographyDescription") }}
              </p>
            </div>
          </div>
          <SelectMenu
            :model-value="typographyPreset"
            @update:model-value="
              (value) => {
                const selected = typographyOptions.find((item) => item.value === value);
                if (selected) typographyPreset = selected.value;
              }
            "
            :items="typographyOptions"
            value-key="value"
            :search-input="false"
          >
            <button
              class="flex h-10 min-w-44 items-center justify-between gap-2 rounded-lg border bg-base-300/40 px-3 text-sm text-foreground transition-all outline-none hover:border-muted-foreground/30 lg:w-full"
            >
              {{ typographyOptions.find((option) => option.value === typographyPreset)?.label }}
              <AppIcon name="i-lucide-chevron-down" class="size-3.5 text-muted-foreground" />
            </button>
          </SelectMenu>
        </div>

        <div class="flex items-center justify-between gap-4 lg:block">
          <div class="mb-0 flex items-center gap-3 lg:mb-3">
            <AppIcon name="i-lucide-book-open" class="size-5 shrink-0 text-primary" />
            <div>
              <p class="text-sm font-medium text-foreground">
                {{ $t("settings.interface.chatTypeface") }}
              </p>
              <p class="text-xs text-muted-foreground">
                {{ $t("settings.interface.chatTypefaceDescription") }}
              </p>
            </div>
          </div>
          <SelectMenu
            :model-value="chatFont"
            @update:model-value="
              (value) => {
                const selected = chatFontOptions.find((item) => item.value === value);
                if (selected) chatFont = selected.value;
              }
            "
            :items="chatFontOptions"
            value-key="value"
            :search-input="false"
          >
            <button
              class="flex h-10 min-w-44 items-center justify-between gap-2 rounded-lg border bg-base-300/40 px-3 text-sm text-foreground transition-all outline-none hover:border-muted-foreground/30 lg:w-full"
            >
              {{ chatFontOptions.find((option) => option.value === chatFont)?.label }}
              <AppIcon name="i-lucide-chevron-down" class="size-3.5 text-muted-foreground" />
            </button>
          </SelectMenu>
        </div>

        <div class="flex items-center justify-between gap-4 lg:block">
          <div class="mb-0 flex items-center gap-3 lg:mb-3">
            <AppIcon name="i-lucide-drama" class="size-5 shrink-0 text-primary" />
            <div>
              <p class="text-sm font-medium text-foreground">
                {{ $t("settings.interface.narrativeItalics") }}
              </p>
              <p class="text-xs text-muted-foreground">
                {{ $t("settings.interface.narrativeItalicsDescription") }}
              </p>
            </div>
          </div>
          <AppToggle
            :model-value="narrativeItalics"
            :aria-label="$t('settings.interface.narrativeItalics')"
            @change="setNarrativeItalics"
          />
        </div>
      </div>

      <div class="mt-5 border-t pt-5">
        <div class="rounded-lg border bg-base-100/60 px-5 py-4">
          <p class="font-sans text-3xs font-semibold tracking-[0.16em] text-primary uppercase">
            {{ $t("settings.interface.typographyPreview") }}
          </p>
          <p class="mt-1 font-story text-xl font-semibold text-foreground">
            {{ $t("settings.interface.typographyPreviewTitle") }}
          </p>
          <p
            class="mt-2 font-chat text-story leading-[1.75em] text-muted-foreground"
            :class="{ italic: narrativeItalics }"
          >
            {{ $t("settings.interface.typographyPreviewNarration") }}
          </p>
          <p class="font-chat text-story leading-[1.75em] font-medium text-dialogue">
            {{ $t("settings.interface.typographyPreviewDialogue") }}
          </p>
        </div>
      </div>
    </div>
  </section>
</template>
