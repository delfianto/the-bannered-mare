<script setup lang="ts">
import { useChatSessions } from "@/composables/useChatSessions";
import { useCharacters } from "@/composables/useCharacters";
import SearchBar from "@/components/shared/SearchBar.vue";
import ContinueTaleSection from "@/components/shared/ContinueTaleSection.vue";
import DiscoverSection from "@/components/shared/DiscoverSection.vue";
import SetupPromptBanner from "@/components/shared/SetupPromptBanner.vue";
import PageContainer from "@/components/layout/PageContainer.vue";

const {
  chatSessions,
  loading: chatsLoading,
  error: chatsError,
  refresh: refreshChats,
} = useChatSessions({ pageSize: 8 });
const {
  characters,
  loading: charsLoading,
  error: charactersError,
  refresh: refreshCharacters,
} = useCharacters({ pageSize: 12 });

function retry() {
  if (chatsError.value) refreshChats();
  if (charactersError.value) refreshCharacters();
}
</script>

<template>
  <PageContainer spacing-class="space-y-5">
    <template #header>
      <div
        class="mx-auto flex w-full max-w-7xl flex-col gap-3 sm:flex-row sm:items-start sm:justify-between"
      >
        <span class="font-medieval text-xl">The Bannered Mare</span>
        <SearchBar
          v-if="characters.length || chatSessions.length"
          :sessions="chatSessions"
          :characters="characters"
          class="w-full sm:max-w-80"
        />
      </div>
    </template>

    <div class="mx-auto flex w-full max-w-7xl flex-col space-y-9">
      <SetupPromptBanner />

      <div
        v-if="chatsError || charactersError"
        role="alert"
        class="flex flex-wrap items-center gap-3 rounded-lg border border-error/30 p-3"
      >
        <p>{{ $t("common.error") }}</p>
        <button class="btn btn-ghost" @click="retry">{{ $t("chat.error.retry") }}</button>
      </div>
      <div
        v-if="chatsLoading || charsLoading"
        class="flex items-center justify-center py-6"
        role="status"
      >
        <AppIcon name="i-lucide-loader-circle" class="size-6 animate-spin text-muted-foreground" />
        <span class="sr-only">{{ $t("home.loadingLibrary") }}</span>
      </div>

      <ContinueTaleSection v-if="chatSessions.length" :sessions="chatSessions" />
      <div
        v-else-if="!chatsLoading && !charsLoading && !chatsError && !charactersError"
        class="rounded-lg bg-base-200 p-6 sm:p-10"
      >
        <h1 class="mb-2 font-story text-4xl">{{ $t("home.firstTale") }}</h1>
        <p class="mb-5 text-muted-foreground">{{ $t("home.tagline") }}</p>
        <div class="flex flex-wrap gap-2">
          <RouterLink v-if="characters.length" to="/characters" class="btn btn-primary">{{
            $t("home.discoverCharacters")
          }}</RouterLink>
          <RouterLink v-else to="/characters/create" class="btn btn-primary">{{
            $t("characters.createNew")
          }}</RouterLink>
          <RouterLink v-if="!characters.length" to="/characters" class="btn btn-ghost">{{
            $t("characters.importBtn")
          }}</RouterLink>
        </div>
      </div>

      <DiscoverSection v-if="characters.length" :characters="characters" />
    </div>
  </PageContainer>
</template>
