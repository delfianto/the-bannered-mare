<script setup lang="ts">
defineProps<{
  originalIdentifier?: string | null;
  archetypeName?: string | null;
  metadataSource?: string | null;
}>();

const displayName = defineModel<string>("displayName", { required: true });
</script>

<template>
  <div class="rounded-xl border bg-base-200/50 p-5">
    <h2
      class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
    >
      {{ $t("connections.model.identity") }}
    </h2>
    <div class="space-y-4">
      <label class="block">
        <span
          class="mb-1.5 block font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
        >
          {{ $t("connections.model.name") }}
        </span>
        <input
          v-model="displayName"
          type="text"
          :placeholder="$t('connections.model.namePlaceholder')"
          class="input-field"
        />
      </label>

      <label class="block">
        <span
          class="mb-1.5 block font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
        >
          {{ $t("connections.model.originalIdentifier") }}
        </span>
        <input
          :value="originalIdentifier"
          type="text"
          readonly
          class="h-11 w-full cursor-not-allowed rounded-lg border bg-base-300/20 px-4 font-mono text-sm text-muted-foreground outline-none"
        />
        <p class="mt-1.5 text-xs text-muted-foreground/70">
          {{ $t("connections.model.originalIdentifierHint") }}
        </p>
      </label>

      <div v-if="archetypeName" class="flex items-center justify-between text-xs">
        <span class="font-story font-semibold tracking-[0.15em] text-muted-foreground uppercase">
          Contract Profile
        </span>
        <span class="inline-flex items-center gap-1.5">
          <span class="rounded-md border bg-base-300/40 px-2 py-0.5 text-foreground">
            {{ archetypeName }}
          </span>
          <span
            v-if="metadataSource"
            class="rounded-md bg-base-300/60 px-1.5 py-0.5 font-mono text-3xs text-muted-foreground"
          >
            {{ metadataSource }}
          </span>
        </span>
      </div>
    </div>
  </div>
</template>
