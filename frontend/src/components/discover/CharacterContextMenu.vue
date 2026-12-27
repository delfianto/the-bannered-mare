<script setup lang="ts">
import { ref } from "vue";

defineProps<{ downward?: boolean }>();

defineEmits<{
  action: [name: string];
}>();

const open = ref(false);

const actions = [
  { name: "start-tale", label: "Start Tale", icon: "i-lucide-book-open" },
  { name: "edit", label: "Edit", icon: "i-lucide-pencil" },
  { name: "duplicate", label: "Duplicate", icon: "i-lucide-copy" },
  { name: "export-json", label: "Export JSON", icon: "i-lucide-file-json" },
  { name: "delete", label: "Delete", icon: "i-lucide-trash-2", destructive: true },
];
</script>

<template>
  <div class="relative">
    <button
      aria-haspopup="true"
      :aria-expanded="open"
      :aria-label="$t('characters.manageCard')"
      class="flex size-9 items-center justify-center rounded-md transition-colors hover:bg-base-content/10"
      @click.stop="open = !open"
    >
      <AppIcon name="i-lucide-ellipsis-vertical" class="size-4" />
    </button>

    <Transition
      enter-active-class="transition duration-150 ease-out"
      enter-from-class="scale-95 opacity-0"
      enter-to-class="scale-100 opacity-100"
      leave-active-class="transition duration-100 ease-in"
      leave-from-class="scale-100 opacity-100"
      leave-to-class="scale-95 opacity-0"
    >
      <div
        v-if="open"
        ref="menuRef"
        class="absolute right-0 z-50 w-44 rounded-lg border bg-base-200 py-1 shadow-lg"
        :class="
          downward ? 'top-full mt-1 origin-top-right' : 'bottom-full mb-1 origin-bottom-right'
        "
        tabindex="-1"
        @blur.capture="open = false"
      >
        <div class="fixed inset-0 -z-1" @click.stop="open = false" />
        <button
          v-for="item in actions"
          :key="item.name"
          class="flex w-full items-center gap-2 px-3 py-1.5 text-sm transition-colors"
          :class="
            item.destructive
              ? 'text-error hover:bg-error/10'
              : 'text-base-content hover:bg-base-300/60'
          "
          @click.stop="
            $emit('action', item.name);
            open = false;
          "
        >
          <AppIcon :name="item.icon" class="size-3.5" />
          {{ item.label }}
        </button>
      </div>
    </Transition>
  </div>
</template>
