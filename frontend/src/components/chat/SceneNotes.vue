<script setup lang="ts">
import { onMounted, reactive } from "vue";
import { useDataBank } from "@/composables/useDataBank";
import { useLorebooks, type LoreEntryResponse } from "@/composables/useLorebooks";
import type { Message } from "@/types/chat";
import NarrativeText from "./NarrativeText.vue";

const props = defineProps<{
  chatId: string;
  characterId: string;
  characterName: string;
  personaName?: string;
  bookmarks: Message[];
}>();
const emit = defineEmits<{ jump: [id: string]; navigate: [] }>();

const {
  entries,
  loading: memoriesLoading,
  error: memoriesError,
  fetchEntries,
} = useDataBank({ autoLoad: false });
const { lorebooks, loading: loreLoading, error: loreError, fetchForChat } = useLorebooks();
const { fetchLorebook } = useLorebooks();
const loreEntries = reactive(new Map<string, LoreEntryResponse[]>());
const loadingEntries = reactive(new Set<string>());
const failedEntries = reactive(new Set<string>());

async function loadLoreEntries(id: string, event: Event) {
  if (!(event.target as HTMLDetailsElement).open || loreEntries.has(id) || loadingEntries.has(id))
    return;
  loadingEntries.add(id);
  failedEntries.delete(id);
  const book = await fetchLorebook(id);
  if (book) loreEntries.set(id, book.entries);
  else failedEntries.add(id);
  loadingEntries.delete(id);
}

onMounted(() => {
  void fetchEntries("chat", props.chatId);
  void fetchForChat(props.characterId);
});
</script>

<template>
  <div class="space-y-5 p-4">
    <div>
      <h3 class="font-story text-2xl">{{ characterName }}</h3>
      <p v-if="personaName" class="text-sm text-muted-foreground">
        {{ $t("chat.writingAs", { name: personaName }) }}
      </p>
    </div>

    <slot name="chapters" />

    <section v-if="bookmarks.length" class="space-y-2">
      <h3 class="font-story text-xl">{{ $t("bookmarks.pinnedFragments") }}</h3>
      <button
        v-for="message in bookmarks"
        :key="message.id"
        class="block min-h-11 w-full rounded border p-2 text-start hover:bg-base-200"
        @click="emit('jump', message.id)"
      >
        <span class="line-clamp-3 wrap-anywhere">{{ message.content }}</span>
      </button>
    </section>

    <slot name="ambience" />
    <slot name="character" />

    <section class="space-y-2">
      <h3 class="font-story text-xl">{{ $t("nav.memories") }}</h3>
      <p v-if="memoriesLoading" class="text-sm">{{ $t("home.loadingLibrary") }}</p>
      <p v-else-if="memoriesError" role="alert">{{ $t("common.error") }}</p>
      <details
        v-for="entry in entries.filter((item) => item.chat_id === chatId)"
        :key="entry.id"
        class="border-b pb-2"
      >
        <summary class="min-h-11">{{ entry.name }}</summary>
        <NarrativeText :content="entry.content" />
      </details>
      <RouterLink to="/memory" class="btn btn-ghost" @click="emit('navigate')">{{
        $t("nav.dataBank")
      }}</RouterLink>
    </section>

    <section class="space-y-2">
      <h3 class="font-story text-xl">{{ $t("nav.lorebooks") }}</h3>
      <p v-if="loreLoading" class="text-sm">{{ $t("home.loadingLibrary") }}</p>
      <p v-else-if="loreError" role="alert">{{ $t("common.error") }}</p>
      <details
        v-for="book in lorebooks"
        :key="book.id"
        class="border-b pb-2"
        @toggle="loadLoreEntries(book.id, $event)"
      >
        <summary class="min-h-11">{{ book.name }}</summary>
        <p v-if="book.description" class="text-sm wrap-anywhere">{{ book.description }}</p>
        <p v-if="loadingEntries.has(book.id)" class="text-sm">{{ $t("home.loadingLibrary") }}</p>
        <p v-else-if="failedEntries.has(book.id)" role="alert">{{ $t("common.error") }}</p>
        <ul v-else-if="loreEntries.get(book.id)?.length" class="mt-2 space-y-2 text-sm">
          <li v-for="entry in loreEntries.get(book.id)" :key="entry.id">
            <p class="wrap-anywhere">{{ entry.name }}</p>
            <p v-if="entry.keys?.length" class="text-xs text-muted-foreground wrap-anywhere">
              {{ $t("chat.drawer.lorebookTriggers") }} · {{ entry.keys.join(", ") }}
            </p>
          </li>
        </ul>
        <p v-else-if="loreEntries.has(book.id)" class="text-sm text-muted-foreground">
          {{ $t("chat.drawer.lorebookEntriesEmpty") }}
        </p>
      </details>
      <RouterLink to="/lorebooks" class="btn btn-ghost" @click="emit('navigate')">{{
        $t("nav.lorebooks")
      }}</RouterLink>
    </section>
  </div>
</template>
