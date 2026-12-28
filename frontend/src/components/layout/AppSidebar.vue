<script setup lang="ts">
import { computed } from "vue";
import { useTheme } from "@/composables/useTheme";
import { useSidebar } from "@/composables/useSidebar";
import { APP_INFO } from "@/constants/appInfo";
import { useRoute } from "vue-router";
import { useI18n } from "vue-i18n";
import { useBookmarks } from "@/composables/useBookmarks";
import AppTooltip from "@/components/shared/AppTooltip.vue";

const { t } = useI18n();
const route = useRoute();
const { isDark, toggleTheme } = useTheme();
const props = defineProps<{ drawer?: boolean }>();
const emit = defineEmits<{ navigate: [] }>();
const { collapsed: preference, toggle: toggleSidebar } = useSidebar();
const collapsed = computed(() => !props.drawer && preference.value);
const { sessions } = useBookmarks();

const groups = [
  {
    label: "nav.play",
    links: [
      { to: "/", label: "nav.home", icon: "i-lucide-home" },
      { to: "/chats", label: "nav.myTales", icon: "i-lucide-scroll-text" },
      { to: "/characters", label: "characters.library", icon: "i-lucide-compass" },
      { to: "/bookmarks", label: "nav.bookmarks", icon: "i-lucide-bookmark" },
    ],
  },
  {
    label: "nav.worldBuilding",
    links: [
      { to: "/lorebooks", label: "nav.lorebooks", icon: "i-lucide-book-open" },
      { to: "/memory", label: "nav.memories", icon: "i-lucide-database" },
      {
        to: "/loadouts?tab=personas",
        label: "profiles.tabs.personas",
        icon: "i-lucide-user-circle",
      },
    ],
  },
  {
    label: "nav.workshop",
    links: [
      { to: "/loadouts", label: "nav.profiles", icon: "i-lucide-layers" },
      {
        to: "/loadouts?tab=templates",
        label: "connections.tabs.templates",
        icon: "i-lucide-file-text",
      },
      {
        to: "/loadouts?tab=fragments",
        label: "connections.tabs.fragments",
        icon: "i-lucide-puzzle",
      },
      {
        to: "/loadouts?tab=presets",
        label: "connections.tabs.presets",
        icon: "i-lucide-sliders-horizontal",
      },
      { to: "/connections", label: "nav.connections", icon: "i-lucide-cable" },
    ],
  },
];

function isActive(to: string) {
  if (to === "/") return route.path === "/";
  const tab = route.query.tab;
  if (to === "/loadouts?tab=personas") return route.path === "/loadouts" && tab === "personas";
  if (to === "/loadouts?tab=templates") {
    return (
      (route.path === "/loadouts" && tab === "templates") ||
      route.path.startsWith("/settings/templates/")
    );
  }
  if (to === "/loadouts?tab=fragments") {
    return (
      (route.path === "/loadouts" && tab === "fragments") ||
      route.path.startsWith("/settings/fragments/")
    );
  }
  if (to === "/loadouts?tab=presets") {
    return (
      (route.path === "/loadouts" && tab === "presets") ||
      route.path.startsWith("/settings/presets/")
    );
  }
  if (to === "/loadouts") {
    return (
      route.path === to &&
      tab !== "personas" &&
      tab !== "presets" &&
      tab !== "templates" &&
      tab !== "fragments"
    );
  }
  if (to === "/connections") {
    return route.path === to || /^\/settings\/(providers|models|model-families)\//.test(route.path);
  }
  return route.path === to || route.path.startsWith(to + "/");
}

const favorites = computed(() => {
  return sessions.value.slice(0, 4).map((session) => ({
    id: session.id,
    name: session.character?.name || "Unknown",
    avatar: session.character?.avatar_thumbnail || session.character?.avatar || "",
    chatPath: `/chats/${session.id}`,
  }));
});
</script>

<template>
  <aside
    class="relative z-20 flex-col"
    :class="
      drawer
        ? 'flex'
        : [
            'my-3 ml-3 hidden h-[calc(100vh-1.5rem)] overflow-hidden rounded-2xl border border-base-content/10 bg-base-100/65 shadow-[0_20px_60px_-24px_var(--color-base-content)/0.35] ring-1 ring-inset ring-base-content/5 backdrop-blur-2xl transition-[width,min-width] duration-300 ease-in-out lg:flex',
            collapsed ? 'w-18 min-w-18' : 'w-72 min-w-72',
          ]
    "
  >
    <!-- Brand Mark -->
    <div class="pt-7 pb-5" :class="collapsed ? 'px-3' : 'px-8'">
      <div
        class="flex items-center"
        :class="collapsed ? 'justify-center' : 'justify-between gap-3'"
      >
        <button
          v-if="!drawer"
          class="flex size-10 shrink-0 items-center justify-center rounded-full bg-primary transition-all hover:scale-105 hover:opacity-90"
          :title="$t(collapsed ? 'nav.expandSidebar' : 'nav.collapseSidebar')"
          :aria-label="$t(collapsed ? 'nav.expandSidebar' : 'nav.collapseSidebar')"
          @click="toggleSidebar"
        >
          <AppIcon name="i-lucide-flame" class="size-5 text-primary-content" />
        </button>
        <h1
          v-if="!collapsed"
          class="overflow-hidden font-medieval text-xl whitespace-nowrap text-foreground"
        >
          {{ APP_INFO.name }}
        </h1>
      </div>
    </div>

    <nav class="min-h-0 overflow-y-auto" :class="collapsed ? 'px-2' : 'px-5'">
      <div v-for="group in groups" :key="group.links[0].to" class="mb-3">
        <p
          v-if="group.label && !collapsed"
          class="px-3 py-1 text-xs font-medium text-muted-foreground"
        >
          {{ t(group.label) }}
        </p>
        <AppTooltip
          v-for="item in group.links"
          :key="item.to"
          :text="t(item.label)"
          :disabled="!collapsed"
          side="right"
          class="block"
        >
          <RouterLink
            :to="item.to"
            :aria-label="t(item.label)"
            :aria-current="isActive(item.to) ? 'page' : 'false'"
            class="flex min-h-11 items-center gap-3 rounded-lg px-3 text-sm transition-colors hover:bg-base-300/70"
            :class="[
              collapsed ? 'justify-center' : '',
              drawer ? '' : 'lg:min-h-9',
              isActive(item.to) ? 'bg-primary/10 text-primary' : 'text-foreground',
            ]"
            @click="emit('navigate')"
          >
            <AppIcon :name="item.icon" class="size-4 shrink-0" />
            <span v-if="!collapsed">{{ t(item.label) }}</span>
          </RouterLink>
        </AppTooltip>
      </div>
    </nav>

    <!-- Divider -->
    <div v-if="favorites.length > 0 && collapsed" class="m-3 h-px bg-border" />

    <!-- Favorites -->
    <div
      v-if="favorites.length > 0"
      class="min-h-12 flex-1 overflow-y-auto"
      :class="collapsed ? 'px-2' : 'px-3'"
    >
      <div v-if="!collapsed" class="mb-4 flex items-center gap-3 border-b pb-3">
        <p
          class="font-story text-2xs font-semibold tracking-[0.2em] text-muted-foreground uppercase"
        >
          {{ $t("nav.favorites") }}
        </p>
        <span class="h-px flex-1 bg-border" />
      </div>

      <div class="space-y-0.5">
        <!-- Expanded: list style with avatar + name -->
        <template v-if="!collapsed">
          <div class="flex flex-wrap gap-3 px-1">
            <AppTooltip v-for="char in favorites" :key="char.id" :text="char.name" side="top">
              <RouterLink
                @click="emit('navigate')"
                :to="char.chatPath"
                class="group relative block"
              >
                <img
                  :src="char.avatar"
                  :alt="char.name"
                  class="size-9 rounded-full object-cover ring-1 transition-all"
                  :class="
                    route.path === char.chatPath
                      ? 'ring-primary'
                      : 'ring-border group-hover:ring-primary/50'
                  "
                />
                <span
                  class="absolute right-0 bottom-0 size-2 rounded-full border border-base-100 bg-success"
                />
              </RouterLink>
            </AppTooltip>
          </div>
        </template>

        <!-- Collapsed: stacked avatars -->
        <template v-else>
          <AppTooltip
            v-for="char in favorites"
            :key="char.id"
            :text="char.name"
            side="right"
            class="block"
          >
            <RouterLink
              @click="emit('navigate')"
              :to="char.chatPath"
              class="group relative flex w-full items-center justify-center py-1"
            >
              <img
                :src="char.avatar"
                :alt="char.name"
                class="size-9 rounded-full object-cover ring-2 transition-all duration-200"
                :class="
                  route.path === char.chatPath
                    ? 'ring-primary shadow-[0_0_8px_var(--color-primary)/0.3]'
                    : 'ring-transparent hover:ring-primary/40'
                "
              />
              <span
                class="absolute right-2.5 bottom-1 size-2 rounded-full border-[1.5px] border-base-200 bg-success"
              />
            </RouterLink>
          </AppTooltip>
        </template>
      </div>
    </div>

    <!-- Footer: Settings + Theme Toggle -->
    <div class="mt-auto shrink-0 space-y-0.5 border-t px-2 py-2">
      <AppTooltip :text="$t('nav.settings')" side="right" :disabled="!collapsed" class="block">
        <RouterLink
          @click="emit('navigate')"
          to="/settings"
          :aria-label="$t('nav.settings')"
          :aria-current="isActive('/settings') ? 'page' : 'false'"
          class="flex w-full items-center rounded-lg py-2.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-base-300/50 hover:text-foreground"
          :class="[
            collapsed ? 'justify-center px-0' : 'gap-3 px-3',
            isActive('/settings') ? 'bg-base-300 text-foreground' : '',
          ]"
        >
          <AppIcon name="i-lucide-settings" class="size-5 shrink-0" />
          <span v-if="!collapsed" style="letter-spacing: 0.04em">{{ $t("nav.settings") }}</span>
        </RouterLink>
      </AppTooltip>

      <AppTooltip
        :text="$t('settings.interface.darkMode')"
        side="right"
        :disabled="!collapsed"
        class="block"
      >
        <button
          v-if="collapsed"
          class="flex w-full items-center justify-center rounded-lg py-2.5 transition-colors hover:bg-base-300/50"
          aria-label="Toggle theme"
          @click="toggleTheme"
        >
          <AppIcon
            :name="isDark ? 'i-lucide-moon' : 'i-lucide-sun'"
            class="size-5 shrink-0 text-primary"
          />
        </button>
        <label
          v-else
          class="flex w-full cursor-pointer items-center justify-between rounded-lg px-3 py-2.5 transition-colors hover:bg-base-300/50"
        >
          <span class="flex items-center gap-2.5">
            <AppIcon
              :name="isDark ? 'i-lucide-moon' : 'i-lucide-sun'"
              class="size-5 shrink-0 text-primary"
            />
            <span class="text-sm font-medium text-foreground">
              {{ $t("settings.interface.darkMode") }}
            </span>
          </span>
          <AppToggle :model-value="isDark" aria-label="Toggle theme" @change="toggleTheme" />
        </label>
      </AppTooltip>
    </div>
  </aside>
</template>
