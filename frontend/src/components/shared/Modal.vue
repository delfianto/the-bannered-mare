<script lang="ts">
// Shared across all Modal instances so only the top-most open dialog traps keys
// (Escape/Tab). Without this, a modal stacked over another (e.g. a confirm over
// an editor) means both keydown handlers fire and fight over focus.
const modalStack: symbol[] = [];
</script>

<script setup lang="ts">
import { nextTick, onUnmounted, ref, useId, watch } from "vue";

const props = withDefaults(
  defineProps<{
    show: boolean;
    title?: string;
    maxWidth?: "sm" | "md" | "lg" | "xl" | "2xl" | "3xl" | "4xl";
    closeOnBackdrop?: boolean;
    placement?: "center" | "end";
    modeless?: boolean;
    top?: number;
  }>(),
  {
    maxWidth: "md",
    closeOnBackdrop: true,
    placement: "center",
  },
);

const emit = defineEmits<{
  close: [];
}>();

const titleId = useId();
const panelRef = ref<HTMLElement | null>(null);
// The element focused before the dialog opened, so focus can return to it on close.
let previouslyFocused: HTMLElement | null = null;
// Identity for this instance in the shared modal stack (top-most traps keys).
const instanceId = Symbol("modal");
function removeFromStack() {
  const i = modalStack.indexOf(instanceId);
  if (i !== -1) modalStack.splice(i, 1);
}
const isTopModal = () => modalStack[modalStack.length - 1] === instanceId;

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), summary, [tabindex]:not([tabindex="-1"])';

function focusableEls(): HTMLElement[] {
  if (!panelRef.value) return [];
  return Array.from(panelRef.value.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (el) => el.offsetParent !== null,
  );
}

// Removal is driven by a plain timer, not a Vue <Transition> leave callback.
// Nested transitions + teleports can drop the leave hook (the modal opens but
// never unmounts); a setTimeout always fires. `visible` gates mounting;
// `entered` drives the enter/leave CSS so the animation still plays.
const DURATION = 200;
const visible = ref(props.show);
const entered = ref(visible.value);
let closeTimer: ReturnType<typeof setTimeout> | undefined;

const handleKeyDown = (e: KeyboardEvent) => {
  if (!props.show) return;
  if (e.defaultPrevented) return;
  if (props.modeless) {
    const target = e.target;
    if (modalStack.length || !(target instanceof Node) || !panelRef.value?.contains(target)) return;
  } else if (!isTopModal()) return;
  if (e.key === "Escape") {
    emit("close");
    return;
  }
  // Trap Tab within the panel so focus can't escape to the obscured page behind
  // the backdrop; wrap around at both ends.
  if (!props.modeless && e.key === "Tab") {
    const els = focusableEls();
    const active = document.activeElement as HTMLElement | null;
    if (els.length === 0) {
      e.preventDefault();
      panelRef.value?.focus();
      return;
    }
    const first = els[0];
    const last = els[els.length - 1];
    // Recapture to the far end whenever focus is on a boundary element, on the
    // bare panel container, or has escaped the panel entirely — so Tab/Shift+Tab
    // wrap inside the dialog instead of leaking to the page behind the backdrop.
    const onTabbable = !!active && els.includes(active);
    if (e.shiftKey && (active === first || !onTabbable)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && (active === last || !onTabbable)) {
      e.preventDefault();
      first.focus();
    }
  }
};

watch(
  () => props.show && !props.modeless,
  (modal) => {
    if (modal) modalStack.push(instanceId);
    else removeFromStack();
    document.body.style.overflow = modalStack.length ? "hidden" : "";

    if (modal) {
      void nextTick(() => {
        if (props.show && !panelRef.value?.contains(document.activeElement)) focusPanel();
      });
    }
  },
  { immediate: true },
);

function focusPanel() {
  (focusableEls()[0] ?? panelRef.value)?.focus({ preventScroll: true });
}

watch(
  () => props.show,
  (show) => {
    if (closeTimer) clearTimeout(closeTimer);
    if (show) {
      previouslyFocused = document.activeElement as HTMLElement | null;
      visible.value = true;
      window.addEventListener("keydown", handleKeyDown);
      entered.value = false;
      requestAnimationFrame(() => requestAnimationFrame(() => (entered.value = props.show)));
      void nextTick(() => {
        if (props.show) focusPanel();
      });
    } else if (visible.value) {
      entered.value = false;
      window.removeEventListener("keydown", handleKeyDown);
      closeTimer = setTimeout(() => (visible.value = false), DURATION);
      if (!props.modeless || panelRef.value?.contains(document.activeElement)) {
        previouslyFocused?.focus({ preventScroll: true });
      }
      previouslyFocused = null;
    }
  },
  { immediate: true },
);

onUnmounted(() => {
  if (closeTimer) clearTimeout(closeTimer);
  removeFromStack();
  document.body.style.overflow = modalStack.length > 0 ? "hidden" : "";
  window.removeEventListener("keydown", handleKeyDown);
});

const maxWidthClass = {
  sm: "max-w-sm",
  md: "max-w-md",
  lg: "max-w-lg",
  xl: "max-w-xl",
  "2xl": "max-w-2xl",
  "3xl": "max-w-3xl",
  "4xl": "max-w-4xl",
}[props.maxWidth];
</script>

<template>
  <Teleport to="body">
    <div
      v-if="visible"
      class="fixed inset-0 z-50 flex"
      :class="[
        (!show || modeless) && 'pointer-events-none',
        placement === 'end' ? 'justify-end' : 'items-center justify-center p-4',
      ]"
      :style="modeless ? { top: `${top ?? 0}px` } : undefined"
      :role="modeless ? 'complementary' : 'dialog'"
      :aria-modal="modeless ? undefined : true"
      :aria-hidden="!show || undefined"
      :inert="!show"
      :aria-labelledby="title ? titleId : undefined"
    >
      <div
        v-if="!modeless"
        class="fixed inset-0 transition-opacity duration-200 motion-reduce:transition-none"
        :class="[
          placement === 'end' ? 'bg-black/25' : 'bg-black/60 backdrop-blur-xs',
          entered ? 'opacity-100' : 'opacity-0',
        ]"
        @click="closeOnBackdrop && emit('close')"
      />

      <div
        ref="panelRef"
        tabindex="-1"
        :class="[
          'relative z-10 outline-none',
          placement === 'end'
            ? [
                'flex min-h-0 w-88 max-w-full flex-col border-s bg-base-100 shadow-2xl transition-transform duration-200 ease-out motion-reduce:transition-none',
                modeless && show && 'pointer-events-auto',
                entered ? 'translate-x-0' : 'ltr:translate-x-full rtl:-translate-x-full',
              ]
            : [
                'max-h-[90vh] w-full overflow-y-auto rounded-2xl border border-base-content/10 bg-base-200/95 p-6 shadow-2xl backdrop-blur-md transition-all duration-200 ease-out',
                entered ? 'scale-100 opacity-100' : 'scale-95 opacity-0',
                maxWidthClass,
              ],
        ]"
      >
        <div
          :class="
            placement === 'end'
              ? 'flex shrink-0 items-center justify-between gap-4 border-b px-4 py-1.5'
              : 'mb-4 flex items-start justify-between gap-4'
          "
        >
          <slot name="header">
            <h2
              v-if="title"
              :id="titleId"
              class="font-story text-lg font-bold tracking-wide text-foreground"
            >
              {{ title }}
            </h2>
          </slot>
          <button
            class="flex shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-all hover:bg-base-content/10 hover:text-foreground active:scale-95"
            :class="placement === 'end' ? 'size-11' : 'size-8'"
            :aria-label="$t('common.close')"
            @click="emit('close')"
          >
            <AppIcon name="i-lucide-x" class="size-4" />
          </button>
        </div>

        <slot name="toolbar" />
        <div
          :class="
            placement === 'end'
              ? 'min-h-0 flex-1 overflow-y-auto overscroll-contain'
              : 'text-sm text-muted-foreground'
          "
        >
          <slot />
        </div>

        <div v-if="$slots.footer" class="mt-6 flex items-center justify-end gap-3">
          <slot name="footer" />
        </div>
      </div>
    </div>
  </Teleport>
</template>
