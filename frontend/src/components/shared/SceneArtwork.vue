<script setup lang="ts">
defineProps<{ src: string }>();
</script>

<template>
  <div
    aria-hidden="true"
    class="relative aspect-[4/1] min-h-24 max-h-64 overflow-hidden bg-linear-to-br from-primary/25 to-base-300"
  >
    <img
      :key="src"
      :src="src"
      alt=""
      class="absolute inset-0 size-full object-cover"
      @error="($event.currentTarget as HTMLImageElement).style.display = 'none'"
    />
  </div>
</template>
