<script setup lang="ts">
import { fallbackAvatarUrl } from "@/utils/avatar";
import { formatDate as fmtDate } from "@/utils/date";
import { routeParam } from "@/utils/route";
import { ref, watch, computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useI18n } from "vue-i18n";
import { previewText } from "@/utils/characterPreview";
import { useCharacterOverview } from "@/composables/useCharacterOverview";
import NarrativeText from "@/components/chat/NarrativeText.vue";
import CollapsibleField from "@/components/discover/CollapsibleField.vue";
import ProfilePickerModal from "@/components/profiles/ProfilePickerModal.vue";
import { useCreateChat } from "@/composables/useCreateChat";

const route = useRoute();
const router = useRouter();
const { t } = useI18n();
const {
  creating,
  profileChoices,
  startTale: createTale,
  chooseProfile,
  cancelProfilePick,
} = useCreateChat();

const characterId = computed(() => routeParam(route.params.id));
const { character, loading, failed, tales } = useCharacterOverview(() => characterId.value);
const { chatSessions, loading: loadingTales, hasMore, loadMore } = tales;
const previousTales = computed(() =>
  chatSessions.value.filter((tale) => tale.character.id === characterId.value),
);
const greetings = computed(() =>
  [character.value?.first_message, ...(character.value?.alternate_greetings ?? [])].filter(
    (greeting): greeting is string => !!greeting?.trim(),
  ),
);
const greetingIndex = ref(0);
const greeting = computed(() => greetings.value[greetingIndex.value]);
watch(characterId, () => (greetingIndex.value = 0));

function portraitSrc(): string {
  if (!character.value) return "";
  // Large tier: the contained portrait card renders at a few hundred px, so the
  // <=512px large avatar is sharp while staying far lighter than the original.
  return (
    character.value.avatar_large ||
    character.value.avatar ||
    fallbackAvatarUrl(character.value.name, 600)
  );
}

function goBack() {
  // Retrace to wherever the user came from; fall back to the library on a cold
  // load (deep link / refresh) where there is no in-app history entry to pop.
  if (window.history.state?.back != null) {
    router.back();
  } else {
    router.push("/characters");
  }
}

function formatDate(dateStr: string): string {
  return fmtDate(dateStr, { year: "numeric", month: "long", day: "numeric" }, "en-US");
}

function genderLabel(
  gender: string | null | undefined,
  customGender: string | null | undefined,
): string {
  if (!gender) return t("characters.detail.notSpecified");
  if (gender === "others" && customGender) return customGender;
  return gender.charAt(0).toUpperCase() + gender.slice(1);
}

async function startTale() {
  try {
    await createTale(characterId.value);
  } catch {
    // toast already surfaced by useCreateChat
  }
}
</script>

<template>
  <div v-if="loading" class="flex flex-1 items-center justify-center py-20">
    <AppIcon name="i-lucide-loader-2" class="size-8 animate-spin text-primary" />
  </div>
  <div v-else-if="!character" class="flex flex-1 flex-col items-center justify-center gap-4 p-5">
    <p>{{ $t(failed ? "characters.failedLoad" : "characters.notFound") }}</p>
    <button class="btn btn-ghost" @click="router.push('/characters')">
      {{ $t("characters.detail.backToLibrary") }}
    </button>
  </div>

  <div v-else class="mx-auto w-full max-w-6xl space-y-8 p-4 sm:p-8">
    <nav class="flex flex-wrap items-center justify-between gap-2">
      <button class="btn btn-ghost" @click="goBack">
        <AppIcon name="i-lucide-arrow-left" class="size-4" />{{ $t("common.back") }}
      </button>
      <details class="relative">
        <summary class="btn btn-ghost list-none">{{ $t("characters.manageCard") }}</summary>
        <div class="absolute end-0 z-10 min-w-40 rounded-lg border bg-base-100 p-2 shadow-lg">
          <RouterLink :to="`/characters/${characterId}/edit`" class="btn btn-ghost w-full">
            {{ $t("common.edit") }}
          </RouterLink>
        </div>
      </details>
    </nav>

    <article class="grid gap-5 sm:grid-cols-[minmax(9rem,1fr)_2fr] sm:items-center">
      <img
        :src="portraitSrc()"
        alt=""
        class="aspect-3/4 w-full max-w-56 rounded-sm bg-base-200 object-cover object-top"
      />
      <div class="min-w-0">
        <h1 class="font-story text-4xl wrap-anywhere sm:text-5xl">{{ character.name }}</h1>
        <p
          v-if="previewText(character)"
          class="mt-3 line-clamp-4 font-chat text-story leading-relaxed"
        >
          {{ previewText(character) }}
        </p>
        <button class="btn btn-primary mt-5 min-h-11" :disabled="creating" @click="startTale">
          {{ $t("characters.detail.startTale") }}
        </button>
      </div>
    </article>

    <section v-if="character.scenario">
      <h2 class="mb-2 font-story text-2xl">{{ $t("characters.detail.scenario") }}</h2>
      <NarrativeText :content="character.scenario" />
    </section>

    <section v-if="greeting" class="border-y py-5">
      <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 class="font-story text-2xl">{{ $t("characters.detail.firstMessage") }}</h2>
        <select
          v-if="greetings.length > 1"
          v-model="greetingIndex"
          class="select w-auto"
          :aria-label="$t('characters.previewGreeting')"
        >
          <option v-for="(_, index) in greetings" :key="index" :value="index">
            {{ $t("characters.greetingNumber", { number: index + 1 }) }}
          </option>
        </select>
      </div>
      <NarrativeText :content="greeting" />
    </section>

    <section v-if="previousTales.length || loadingTales || tales.error.value">
      <h2 class="mb-2 font-story text-2xl">{{ $t("characters.previousTales") }}</h2>
      <p v-if="tales.error.value" role="alert">{{ $t("common.error") }}</p>
      <ul>
        <li v-for="tale in previousTales" :key="tale.id" class="border-b">
          <RouterLink
            :to="{ name: 'chat', params: { chatId: tale.id } }"
            class="flex min-h-11 items-center gap-2 py-2 hover:underline"
          >
            {{ tale.title || $t("chat.untitled") }}
            <AppIcon name="i-lucide-arrow-right" class="size-4 shrink-0" />
          </RouterLink>
        </li>
      </ul>
      <button
        v-if="hasMore && previousTales.length"
        class="btn btn-ghost"
        :disabled="loadingTales"
        @click="loadMore"
      >
        {{ $t("chat.loadEarlier") }}
      </button>
    </section>

    <details class="border-t pt-3">
      <summary class="btn btn-ghost list-none">{{ $t("characters.detail.details") }}</summary>
      <div class="mt-3 space-y-4">
        <p class="text-sm">
          {{ genderLabel(character.gender, character.custom_gender) }} ·
          {{ character.creator || $t("characters.detail.notSpecified") }} · v{{ character.version }}
          · {{ formatDate(character.updated_at) }}
        </p>
        <ul v-if="character.tags?.length" class="flex flex-wrap gap-2">
          <li v-for="tag in character.tags" :key="tag" class="badge badge-outline">{{ tag }}</li>
        </ul>
        <CollapsibleField
          v-if="character.description"
          :label="$t('characters.detail.description')"
          :content="character.description"
        />
        <CollapsibleField
          v-if="character.personality"
          :label="$t('characters.detail.personality')"
          :content="character.personality"
        />
        <CollapsibleField
          v-if="character.creator_notes"
          :label="$t('characters.form.creatorNotes')"
          :content="character.creator_notes"
        />
        <CollapsibleField
          v-if="character.system_prompt"
          :label="$t('characters.form.systemPrompt')"
          :content="character.system_prompt"
          mono
        />
        <CollapsibleField
          v-if="character.post_history_instructions"
          :label="$t('characters.detail.postHistory')"
          :content="character.post_history_instructions"
        />
        <CollapsibleField
          v-if="character.example_dialogues?.length"
          :label="$t('characters.detail.exampleDialogues')"
          :content="character.example_dialogues.join('\n\n')"
        />
      </div>
    </details>
  </div>

  <ProfilePickerModal
    v-if="profileChoices"
    :profiles="profileChoices"
    @choose="chooseProfile"
    @cancel="cancelProfilePick"
  />
</template>
