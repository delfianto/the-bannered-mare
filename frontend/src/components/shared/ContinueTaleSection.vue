<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import type { Chat } from "@/types/chat";
import SceneArtwork from "./SceneArtwork.vue";
import { useSceneArtwork } from "@/composables/useSceneArtwork";
import { timeAgo } from "@/utils/date";

const { t } = useI18n();
const props = defineProps<{ sessions: Chat[] }>();

const featured = computed(() => props.sessions[0]);
const { sceneSrc } = useSceneArtwork(() => featured.value?.id);
const recent = computed(() => props.sessions.slice(1, 5));
</script>

<template>
  <section v-if="featured" class="space-y-9">
    <article class="relative isolate overflow-hidden rounded-lg border bg-base-200">
      <div
        aria-hidden="true"
        class="pointer-events-none absolute inset-0 -z-10 bg-linear-to-br from-primary/15 via-transparent to-base-300"
      />
      <SceneArtwork v-if="sceneSrc" :src="sceneSrc" />
      <div class="flex items-center gap-5 px-5 py-7 sm:px-9 sm:py-10">
        <img
          v-if="!sceneSrc && (featured.character.avatar_large || featured.character.avatar)"
          :src="featured.character.avatar_large || featured.character.avatar || undefined"
          alt=""
          class="hidden aspect-3/4 w-24 shrink-0 rounded-sm object-cover sm:block"
          @error="($event.currentTarget as HTMLImageElement).style.display = 'none'"
        />
        <div class="min-w-0 max-w-2xl">
          <p class="mb-2 text-xs text-muted-foreground wrap-anywhere">
            {{ featured.character.name }} · {{ timeAgo(featured.updated_at, t) }}
          </p>
          <h1 class="mb-3 font-story text-4xl leading-tight wrap-anywhere sm:text-5xl">
            {{ featured.title || t("chat.untitled") }}
          </h1>
          <p
            v-if="featured.preview"
            class="mb-5 line-clamp-3 font-chat text-story leading-relaxed wrap-anywhere"
          >
            {{ featured.preview }}
          </p>
          <RouterLink
            :to="{ name: 'chat', params: { chatId: featured.id } }"
            class="btn btn-primary min-h-11 gap-2"
          >
            {{ t("home.continueTale") }}
            <AppIcon name="i-lucide-arrow-right" class="size-4" />
          </RouterLink>
        </div>
      </div>
    </article>

    <section v-if="recent.length">
      <div class="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 class="font-story text-2xl">{{ t("home.otherTales") }}</h2>
        <RouterLink to="/chats" class="btn btn-ghost min-h-11">{{
          t("home.browseAll")
        }}</RouterLink>
      </div>
      <div class="grid grid-cols-[repeat(auto-fit,minmax(min(100%,12rem),1fr))] gap-3">
        <RouterLink
          v-for="session in recent"
          :key="session.id"
          :to="{ name: 'chat', params: { chatId: session.id } }"
          class="flex min-h-28 min-w-0 items-stretch gap-3 rounded-sm border-s-4 border-s-primary/50 bg-base-200 p-3 transition-colors hover:bg-base-300"
        >
          <img
            v-if="session.character.avatar_thumbnail || session.character.avatar"
            :src="session.character.avatar_thumbnail || session.character.avatar || undefined"
            alt=""
            loading="lazy"
            class="aspect-3/4 w-12 self-center rounded-sm object-cover"
            @error="($event.currentTarget as HTMLImageElement).style.display = 'none'"
          />
          <div class="min-w-0">
            <h3 class="font-story text-lg leading-tight wrap-anywhere">
              {{ session.title || t("chat.untitled") }}
            </h3>
            <p class="mt-2 text-xs text-muted-foreground wrap-anywhere">
              {{ session.character.name }}
            </p>
          </div>
        </RouterLink>
      </div>
    </section>
  </section>
</template>
