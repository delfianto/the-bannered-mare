<script setup lang="ts">
defineProps<{
  originalIdentifier?: string | null;
  familyItems: { label: string; value: string }[];
  familyName: string;
}>();

const displayName = defineModel<string>("displayName", { required: true });
const familyId = defineModel<string>("familyId", { required: true });
</script>

<template>
  <!-- Identity card -->
  <div class="rounded-xl border bg-base-200/50 p-5">
    <h2
      class="mb-4 font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
    >
      {{ $t("connections.model.identity") }}
    </h2>
    <div class="space-y-4">
      <!-- Display name -->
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

      <!-- Original identifier (provider-independent identity, derived) -->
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

      <!-- Model Family -->
      <label class="block">
        <span
          class="mb-1.5 block font-story text-xs font-semibold tracking-[0.15em] text-muted-foreground uppercase"
        >
          {{ $t("connections.model.family") }}
        </span>
        <SelectMenu v-model="familyId" :items="familyItems" value-key="value" class="w-full">
          <button
            class="flex h-11 w-full items-center rounded-lg border bg-base-300/40 px-4 text-sm text-foreground transition-all outline-none hover:border-muted-foreground/30"
          >
            {{ familyName }}
          </button>
        </SelectMenu>
      </label>
    </div>
  </div>
</template>
