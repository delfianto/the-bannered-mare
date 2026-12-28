<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import SetupProviderStep from "@/components/setup/SetupProviderStep.vue";
import SetupProfileStep from "@/components/setup/SetupProfileStep.vue";

const router = useRouter();
const step = ref<1 | 2 | 3>(1);

function startProfile() {
  step.value = 2;
}

function completeSetup() {
  step.value = 3;
}

function skip() {
  return router.push("/loadouts");
}

function finish() {
  return router.push("/");
}
</script>

<template>
  <div class="mx-auto max-w-2xl space-y-6 px-6 py-10">
    <!-- Header -->
    <div class="text-center">
      <h1 class="mb-1 font-story text-2xl font-bold tracking-wide text-foreground">
        {{ $t("setup.title") }}
      </h1>
      <p class="text-sm text-muted-foreground">
        {{ $t("setup.subtitle") }}
      </p>
    </div>

    <!-- Step indicator -->
    <div class="flex items-center justify-center gap-2 text-xs text-muted-foreground">
      <span class="text-primary">{{ $t("setup.steps.providers") }}</span>
      <AppIcon name="i-lucide-chevron-right" class="size-3" />
      <span :class="step >= 2 ? 'text-primary' : ''">{{ $t("setup.steps.profile") }}</span>
      <AppIcon name="i-lucide-chevron-right" class="size-3" />
      <span :class="step >= 3 ? 'text-primary' : ''">{{ $t("setup.steps.done") }}</span>
    </div>

    <SetupProviderStep v-if="step === 1" @next="startProfile" @skip="skip" />
    <SetupProfileStep
      v-if="step !== 3"
      :visible="step === 2"
      @complete="completeSetup"
      @skip="skip"
    />

    <!-- Step 3: done -->
    <div
      v-if="step === 3"
      class="flex flex-col items-center gap-4 rounded-xl border bg-base-200/50 p-10 text-center"
    >
      <AppIcon name="i-lucide-circle-check" class="size-10 text-success" />
      <h2 class="font-story text-lg font-semibold text-foreground">{{ $t("setup.allSet") }}</h2>
      <p class="text-sm text-muted-foreground">
        {{ $t("setup.allSetHint") }}
      </p>
      <button
        class="flex h-9 items-center gap-2 rounded-lg bg-primary px-5 text-sm font-medium text-primary-content shadow-sm"
        @click="finish"
      >
        {{ $t("common.done") }}
      </button>
    </div>
  </div>
</template>
