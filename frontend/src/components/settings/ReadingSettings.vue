<script setup lang="ts">
import { ref, watch } from "vue";
import { useFontSize, MIN_FONT_SIZE, MAX_FONT_SIZE } from "@/composables/useFontSize";
import { useChatWidth, CHAT_WIDTH_ORDER, type ChatWidth } from "@/composables/useChatWidth";
import { CHAT_PRESENTATIONS, useChatPresentation } from "@/composables/useChatPresentation";
const { fontSize, setFontSize } = useFontSize();
const draftSize = ref(fontSize.value);
watch(fontSize, (v) => {
  draftSize.value = v;
});

// The whole UI is rem-based, so live-rescaling also rescales the slider's own
// track — letting the browser map pointer→value off that reflowing track made
// the drag chase a moving target and stick. Instead we capture the track rect
// at drag start and map against that frozen geometry, so the app rescales live
// under the cursor while the value stays stable. preventDefault suppresses the
// native (reflowing-track) handling; @input still covers keyboard.
let dragRect: DOMRect | null = null;
function valueAtX(clientX: number): number {
  if (!dragRect) return draftSize.value;
  const frac = Math.min(1, Math.max(0, (clientX - dragRect.left) / dragRect.width));
  return Math.round(MIN_FONT_SIZE + frac * (MAX_FONT_SIZE - MIN_FONT_SIZE));
}
function applySize(px: number) {
  draftSize.value = px;
  setFontSize(px);
}
function onSliderDown(e: PointerEvent) {
  const el = e.currentTarget as HTMLInputElement;
  dragRect = el.getBoundingClientRect();
  try {
    el.setPointerCapture(e.pointerId);
  } catch {
    /* no active pointer (synthetic event) — capture is best-effort */
  }
  applySize(valueAtX(e.clientX));
  e.preventDefault();
}
function onSliderMove(e: PointerEvent) {
  if (dragRect) applySize(valueAtX(e.clientX));
}
function onSliderUp() {
  dragRect = null;
}
const { chatWidth, setChatWidth } = useChatWidth();
const { presentation: chatPresentation, illustrated } = useChatPresentation();
const chatWidthLabels: Record<ChatWidth, string> = {
  cozy: "chatWidthCozy",
  wide: "chatWidthWide",
  full: "chatWidthFull",
};
</script>

<template>
  <section class="flex flex-col">
    <h3
      class="mb-3 font-story text-sm font-semibold tracking-widest text-muted-foreground uppercase"
    >
      {{ $t("settings.interface.reading") }}
    </h3>
    <div class="flex flex-1 flex-col gap-4 rounded-xl border bg-base-200/50 p-5">
      <div class="flex items-start gap-3">
        <AppIcon name="i-lucide-type" class="mt-0.5 size-5 text-primary" />
        <div class="min-w-0 flex-1">
          <p class="text-sm font-medium text-foreground">
            {{ $t("settings.interface.textSize") }}
          </p>
          <p class="text-xs text-muted-foreground">
            {{ $t("settings.interface.textSizeDescription") }}
          </p>
        </div>
      </div>

      <!-- Slider — dragging rescales the whole app live -->
      <div class="flex items-center gap-3">
        <span class="text-xs text-muted-foreground">A</span>
        <input
          type="range"
          :min="MIN_FONT_SIZE"
          :max="MAX_FONT_SIZE"
          step="1"
          :value="draftSize"
          class="h-1.5 flex-1 cursor-pointer touch-none appearance-none rounded-full bg-base-300 accent-primary"
          :aria-label="$t('settings.interface.textSize')"
          @pointerdown="onSliderDown"
          @pointermove="onSliderMove"
          @pointerup="onSliderUp"
          @pointercancel="onSliderUp"
          @input="applySize(Number(($event.target as HTMLInputElement).value))"
        />
        <span class="text-lg text-muted-foreground">A</span>
        <span class="w-11 shrink-0 text-right text-sm font-medium text-foreground tabular-nums"
          >{{ draftSize }}px</span
        >
      </div>

      <!-- Live sample — previews the draft size directly (px) so dragging shows
         the result without rescaling the whole app mid-drag. -->
      <div class="min-h-0 flex-1 overflow-y-auto rounded-lg border bg-base-100/50 p-4">
        <p class="leading-relaxed text-foreground" :style="{ fontSize: `${draftSize}px` }">
          {{ $t("settings.interface.textSizeSample") }}
        </p>
      </div>

      <div class="h-px bg-border" />

      <!-- Chat width -->
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-3">
          <AppIcon name="i-lucide-move-horizontal" class="size-5 text-primary" />
          <div>
            <p class="text-sm font-medium text-foreground">
              {{ $t("settings.interface.chatWidth") }}
            </p>
            <p class="text-xs text-muted-foreground">
              {{ $t("settings.interface.chatWidthDescription") }}
            </p>
          </div>
        </div>
        <div class="flex items-center gap-0.5 rounded-lg border bg-base-300/40 p-0.5">
          <button
            v-for="opt in CHAT_WIDTH_ORDER"
            :key="opt"
            type="button"
            class="rounded-md px-3 py-1.5 text-xs font-medium transition-colors"
            :class="
              chatWidth === opt
                ? 'bg-primary text-primary-content'
                : 'text-muted-foreground hover:text-foreground'
            "
            :aria-pressed="chatWidth === opt"
            @click="setChatWidth(opt)"
          >
            {{ $t(`settings.interface.${chatWidthLabels[opt]}`) }}
          </button>
        </div>
      </div>
      <div class="h-px bg-border" />

      <fieldset class="min-w-0">
        <legend class="mb-3 text-sm font-medium text-foreground">
          {{ $t("settings.interface.chatStyle") }}
        </legend>
        <div class="space-y-1">
          <label
            v-for="style in CHAT_PRESENTATIONS"
            :key="style"
            class="flex cursor-pointer items-start gap-3 rounded-lg px-3 py-2.5 transition-colors hover:bg-base-300/50"
            :class="{ 'bg-primary/10': chatPresentation === style }"
          >
            <input
              v-model="chatPresentation"
              type="radio"
              name="chat-style"
              :value="style"
              :aria-label="$t(`chat.${style}`)"
              :aria-describedby="`chat-style-${style}`"
              class="radio radio-sm radio-primary mt-0.5 shrink-0"
            />
            <span class="min-w-0">
              <span class="block text-sm font-medium text-foreground">{{
                $t(`chat.${style}`)
              }}</span>
              <span :id="`chat-style-${style}`" class="block text-xs text-muted-foreground">
                {{ $t(`settings.interface.chatStyleDescription.${style}`) }}
              </span>
            </span>
          </label>
        </div>
      </fieldset>
      <label class="flex cursor-pointer items-center justify-between gap-3">
        <span>
          <span class="block text-sm font-medium text-foreground">{{
            $t("chat.sceneArtToggle")
          }}</span>
          <span class="block text-xs text-muted-foreground">{{
            $t("settings.interface.sceneArtDescription")
          }}</span>
        </span>
        <AppToggle v-model="illustrated" class="shrink-0" :aria-label="$t('chat.sceneArtToggle')" />
      </label>
    </div>
  </section>
</template>
