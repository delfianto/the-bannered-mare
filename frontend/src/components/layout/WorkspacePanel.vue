<script setup lang="ts">
defineProps<{ reading?: boolean }>();
</script>

<template>
  <section
    class="flex min-h-0 min-w-0 flex-1 overflow-hidden"
    :class="
      reading
        ? ''
        : 'm-1.5 rounded-2xl lg:m-3 lg:ml-2 border border-base-content/10 bg-base-100/50 shadow-[0_20px_60px_-28px_var(--color-base-content)/0.3] ring-1 ring-inset ring-base-content/5 backdrop-blur-xl'
    "
  >
    <slot />
  </section>
</template>
