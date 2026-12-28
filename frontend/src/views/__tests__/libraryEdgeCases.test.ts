import { expect, it, vi } from "vite-plus/test";
import { flushPromises, DOMWrapper } from "@vue/test-utils";
import { http, HttpResponse } from "msw";
import HomeView from "../HomeView.vue";
import CharactersView from "../CharactersView.vue";
import CharacterDetailView from "../CharacterDetailView.vue";
import CharacterCard from "@/components/discover/CharacterCard.vue";
import CharacterContextMenu from "@/components/discover/CharacterContextMenu.vue";
import { installAppApi } from "@/test/appApi";
import { mountView, button } from "@/test/views";
import { server } from "@/mocks/server";
import { useToastState } from "@/composables/useToast";
import i18n from "@/i18n";
const t = (k: string) => i18n.global.t(k);
it("offers setup for an unconfigured library and remembers dismissal", async () => {
  const { db } = installAppApi();
  db.profiles.splice(0);
  localStorage.removeItem("bannered-mare:setup-dismissed");
  const { wrapper, router } = await mountView(HomeView, "/");
  await flushPromises();
  await button(wrapper, "I'll do it manually").trigger("click");
  expect(localStorage.getItem("bannered-mare:setup-dismissed")).toBe("true");
  localStorage.removeItem("bannered-mare:setup-dismissed");
  const second = await mountView(HomeView, "/");
  await flushPromises();
  await button(second.wrapper, "Get Started").trigger("click");
  await vi.waitFor(() => expect(second.router.currentRoute.value.path).toBe("/setup"));
  expect(router.currentRoute.value.path).toBe("/");
  localStorage.removeItem("bannered-mare:setup-dismissed");
});
it("handles context actions and preserves characters when deletion fails", async () => {
  const { db } = installAppApi();
  server.use(
    http.delete("/api/characters/:id", () =>
      HttpResponse.json({ detail: "In use" }, { status: 409 }),
    ),
  );
  const { wrapper, router } = await mountView(CharactersView, "/characters");
  await flushPromises();
  const log = vi.spyOn(console, "log").mockImplementation(() => {});
  const card = wrapper.findAllComponents(CharacterCard)[0]!;
  const menu = card.findComponent(CharacterContextMenu);
  for (const label of ["Duplicate", "Export JSON"]) {
    await menu.get("button").trigger("click");
    await button(menu, label).trigger("click");
  }
  expect(log).toHaveBeenCalledTimes(2);
  log.mockRestore();
  await menu.get("button").trigger("click");
  await button(menu, "Delete").trigger("click");
  const dialog = new DOMWrapper(document.querySelector<HTMLElement>('[role="dialog"]')!);
  await button(dialog, t("common.delete")).trigger("click");
  await flushPromises();
  expect(useToastState().value.at(-1)?.title).toBe(t("characters.deleteFailed"));
  expect(wrapper.text()).toContain(db.characters[0].name);
  await menu.get("button").trigger("click");
  await button(menu, "Edit").trigger("click");
  await vi.waitFor(() =>
    expect(router.currentRoute.value.path).toBe(`/characters/${db.characters[0].id}/edit`),
  );
  useToastState().value = [];
});
it.each(["others", null])(
  "renders sparse character metadata with gender %s and safe avatar fallback",
  async (gender) => {
    const { db } = installAppApi();
    const char = db.characters[0];
    Object.assign(char, {
      gender,
      custom_gender: "Nonbinary",
      avatar_large: null,
      avatar: null,
      scenario: "A distant island",
      tags: [],
      description: null,
      personality: null,
      first_message: null,
      example_messages: [],
      creator_notes: null,
    });
    const { wrapper } = await mountView(
      CharacterDetailView,
      `/characters/${char.id}`,
      "/characters/:id",
    );
    await flushPromises();
    expect(wrapper.text()).toContain(char.name);
    if (gender) expect(wrapper.text()).toContain("Nonbinary");
    expect(wrapper.find("img").exists()).toBe(false);
    expect(wrapper.getComponent({ name: "CharacterAvatar" }).text()).toMatch(/^[\p{L}]{1,2}$/u);
  },
);

it("lets the reader preview alternate greetings and reopen a prior tale", async () => {
  const { db } = installAppApi();
  const character = db.characters[0];
  character.first_message = "The study door is ajar.";
  character.alternate_greetings = ["The library is still open."];
  db.chats[0].character.id = character.id;
  const { wrapper } = await mountView(
    CharacterDetailView,
    `/characters/${character.id}`,
    "/characters/:id",
  );
  await vi.waitFor(() => expect(wrapper.text()).toContain("The study door is ajar."));
  await wrapper.get("select").setValue("1");
  expect(wrapper.text()).toContain("The library is still open.");
  const tale = db.chats[0];
  await vi.waitFor(() =>
    expect(wrapper.get(`a[href="/chats/${tale.id}"]`).text()).toBe(tale.title),
  );
});

it("recovers when a linked character changes during an outstanding request", async () => {
  const { db } = installAppApi();
  let finishFirst: (() => void) | undefined;
  server.use(
    http.get("/api/characters/:id", async ({ params }) => {
      if (params.id === db.characters[0].id) {
        if (!finishFirst) await new Promise<void>((resolve) => (finishFirst = resolve));
        return HttpResponse.json(db.characters[0]);
      }
      return HttpResponse.json(db.characters[1]);
    }),
  );
  const { wrapper, router } = await mountView(
    CharacterDetailView,
    `/characters/${db.characters[0].id}`,
    "/characters/:id",
    "overview",
  );
  await vi.waitFor(() => expect(finishFirst).toBeDefined());
  await router.push({ name: "overview", params: { id: db.characters[1].id } });
  await vi.waitFor(() => expect(wrapper.get("h1").text()).toBe(db.characters[1].name));
  finishFirst?.();
  await flushPromises();
  expect(wrapper.get("h1").text()).toBe(db.characters[1].name);
  window.history.replaceState({ back: "/characters" }, "");
  await button(wrapper, t("common.back")).trigger("click");
  await vi.waitFor(() => expect(router.currentRoute.value.params.id).toBe(db.characters[0].id));
  window.history.replaceState(null, "");
});

it("shows available card details and a scoped history failure", async () => {
  const { db } = installAppApi();
  const character = db.characters[0];
  Object.assign(character, {
    creator: "Archivist",
    creator_notes: "Creator notes",
    system_prompt: "Stay in the fictional scene.",
    post_history_instructions: "Continue the scene.",
    example_dialogues: ["What do you see?"],
    avatar_large: null,
    avatar: "/portrait.png",
  });
  server.use(
    http.get("/api/chats", () => HttpResponse.json({ detail: "Unavailable" }, { status: 503 })),
  );
  const { wrapper } = await mountView(
    CharacterDetailView,
    `/characters/${character.id}`,
    "/characters/:id",
  );
  await vi.waitFor(() => expect(wrapper.get("[role=alert]").text()).toBe(t("common.error")));
  expect(wrapper.get("img").attributes("src")).toBe("/portrait.png");
  expect(wrapper.text()).toContain(t("characters.detail.exampleDialogues"));
  expect(wrapper.text()).toContain(t("characters.form.systemPrompt"));
});

it("falls back to the library on cold back navigation and loads more previous tales", async () => {
  const { db } = installAppApi();
  const character = db.characters[0];
  const firstTale = { ...db.chats[0], id: "tale-1", title: "Tale One" };
  firstTale.character.id = character.id;
  const secondTale = { ...db.chats[0], id: "tale-2", title: "Tale Two" };
  secondTale.character.id = character.id;
  server.use(
    http.get("/api/chats", ({ request }) => {
      const cursor = new URL(request.url).searchParams.get("cursor");
      return HttpResponse.json({
        items: [cursor ? secondTale : firstTale],
        meta: { has_more: !cursor, cursor: cursor ? null : "page-2" },
      });
    }),
  );
  window.history.replaceState(null, "");
  const { wrapper, router } = await mountView(
    CharacterDetailView,
    `/characters/${character.id}`,
    "/characters/:id",
  );
  await vi.waitFor(() => expect(wrapper.text()).toContain("Tale One"));
  await button(wrapper, t("chat.loadEarlier")).trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Tale Two"));

  await button(wrapper, t("common.back")).trigger("click");
  await vi.waitFor(() => expect(router.currentRoute.value.path).toBe("/characters"));
});

it("shows a missing-character fallback when loading fails and navigates back to the library", async () => {
  installAppApi();
  server.use(
    http.get("/api/characters/:id", () =>
      HttpResponse.json({ detail: "Not found" }, { status: 404 }),
    ),
  );
  const { wrapper, router } = await mountView(
    CharacterDetailView,
    "/characters/missing",
    "/characters/:id",
  );
  await vi.waitFor(() => expect(wrapper.text()).toContain(t("characters.notFound")));
  await button(wrapper, t("characters.detail.backToLibrary")).trigger("click");
  await vi.waitFor(() => expect(router.currentRoute.value.path).toBe("/characters"));

  server.use(
    http.get("/api/characters/:id", () =>
      HttpResponse.json({ detail: "Server error" }, { status: 500 }),
    ),
  );
  const failed = await mountView(CharacterDetailView, "/characters/broken", "/characters/:id");
  await vi.waitFor(() => expect(failed.wrapper.text()).toContain(t("characters.failedLoad")));
});
