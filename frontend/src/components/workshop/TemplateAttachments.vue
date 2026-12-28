<script setup lang="ts">
import { ref } from "vue";
import type { components } from "@/api/schema";
import TemplateFragmentPicker from "./TemplateFragmentPicker.vue";

defineProps<{
  attachments: components["schemas"]["TemplateFragmentResponse"][];
  attach: (id: string, position: string, ordinal: number) => Promise<void>;
}>();
const emit = defineEmits<{ detach: [id: string] }>();
const fragmentPickerOpen = ref(false);
const positionColors: Record<string, string> = {
  after_system: "bg-blue-500/15 text-blue-400",
  pre_history: "bg-amber-500/15 text-amber-400",
  post_history: "bg-emerald-500/15 text-emerald-400",
};

function typeBadgeClass(type: string): string {
  switch (type) {
    case "nsfw":
      return "bg-red-500/15 text-red-400";
    case "instruction":
      return "bg-blue-500/15 text-blue-400";
    case "system":
      return "bg-purple-500/15 text-purple-400";
    case "jailbreak":
      return "bg-orange-500/15 text-orange-400";
    case "context":
      return "bg-teal-500/15 text-teal-400";
    default:
      return "bg-base-300 text-foreground";
  }
}
</script>
<template>
  <!-- Attached Fragments card -->
  <div class="rounded-xl border bg-base-200/50 p-5">
    <h2
      class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
    >
      {{ $t("connections.template.fragments") }}
    </h2>
    <div v-if="attachments.length > 0" class="space-y-2">
      <div
        v-for="tf in attachments"
        :key="tf.id"
        class="flex items-center justify-between rounded-lg border border-border/50 bg-base-300/20 px-4 py-3"
      >
        <div class="flex items-center gap-3">
          <div class="min-w-0">
            <p class="text-sm font-medium text-foreground">{{ tf.fragment.name }}</p>
            <div class="mt-1 flex items-center gap-2">
              <span
                class="rounded-full px-2 py-0.5 text-4xs font-medium tracking-wide uppercase"
                :class="typeBadgeClass(tf.fragment.fragment_type)"
              >
                {{ tf.fragment.fragment_type }}
              </span>
              <span
                class="rounded-full px-2 py-0.5 text-4xs font-medium tracking-wide uppercase"
                :class="positionColors[tf.position] || 'bg-base-300 text-foreground'"
              >
                {{
                  $te(`connections.template.positions.${tf.position}`)
                    ? $t(`connections.template.positions.${tf.position}`)
                    : tf.position
                }}
              </span>
              <span class="text-3xs text-muted-foreground/60"> #{{ tf.ordinal }} </span>
            </div>
          </div>
        </div>
        <button
          class="flex size-7 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-error/10 hover:text-error"
          :aria-label="$t('connections.template.detachFragment')"
          @click="emit('detach', tf.fragment_id)"
        >
          <AppIcon name="i-lucide-x" class="size-4" />
        </button>
      </div>
    </div>
    <p v-else class="mb-3 text-sm text-muted-foreground">
      {{ $t("connections.template.noFragments") }}
    </p>
    <button
      class="mt-3 flex items-center gap-2 rounded-lg border border-dashed px-4 py-2 text-sm text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground"
      @click="fragmentPickerOpen = true"
    >
      <AppIcon name="i-lucide-plus" class="size-4" />
      {{ $t("connections.template.attachFragment") }}
    </button>
  </div>
  <TemplateFragmentPicker
    :show="fragmentPickerOpen"
    :attachments="attachments"
    :attach="attach"
    @close="fragmentPickerOpen = false"
  />
</template>
