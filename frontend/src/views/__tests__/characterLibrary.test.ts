import { afterEach, expect, it, vi } from "vite-plus/test";
import { DOMWrapper } from "@vue/test-utils";
import { http, HttpResponse } from "msw";
import CharactersView from "../CharactersView.vue";
import CharacterCard from "@/components/discover/CharacterCard.vue";
import CharacterListRow from "@/components/discover/CharacterListRow.vue";
import { installAppApi } from "@/test/appApi";
import { mountView, button, pickOption } from "@/test/views";
import { server } from "@/mocks/server";
import { useToastState } from "@/composables/useToast";
import i18n from "@/i18n";
const t = (k: string) => i18n.global.t(k);
afterEach(() => {
  vi.restoreAllMocks();
  useToastState().value = [];
});
it("filters, sorts, switches views, selects and bulk deletes characters", async () => {
  const { db, requests } = installAppApi();
  const { wrapper, router } = await mountView(CharactersView, "/characters");
  await vi.waitFor(() => expect(wrapper.text()).toContain(db.characters[0].name));
  const search = wrapper.get('input[aria-label="Search characters"]');
  await search.trigger("focus");
  await search.setValue("no-match");
  expect(wrapper.findAllComponents(CharacterCard)).toHaveLength(0);
  await search.setValue("");
  await search.trigger("blur");
  await pickOption(wrapper.get('[aria-haspopup="listbox"]'), t("characters.sort.nameAsc"));
  await vi.waitFor(() => expect(router.currentRoute.value.query.sort).toBe("name-asc"));
  await button(wrapper, "Fantasy").trigger("click");
  await button(wrapper, "All").trigger("click");
  await wrapper.get(`button[aria-label="${t("characters.view.list")}"]`).trigger("click");
  expect(wrapper.findAllComponents(CharacterListRow)).toHaveLength(db.characters.length);
  await button(wrapper, t("characters.view.select")).trigger("click");
  const rows = wrapper.findAllComponents(CharacterListRow);
  await rows[0]!.trigger("click");
  await rows[0]!.trigger("click");
  await rows[1]!.trigger("click");
  await button(wrapper, t("common.delete")).trigger("click");
  await vi.waitFor(() => expect(document.querySelector('[role="dialog"]')).not.toBeNull());
  const dialog = new DOMWrapper(document.querySelector<HTMLElement>('[role="dialog"]')!);
  await button(dialog, t("common.delete")).trigger("click");
  await vi.waitFor(() => expect(requests.some((r) => r.method === "DELETE")).toBe(true));
  await vi.waitFor(() => expect(wrapper.findAllComponents(CharacterListRow)).toHaveLength(19));
  await wrapper.get(`button[aria-label="${t("characters.view.grid")}"]`).trigger("click");
  await button(wrapper, t("characters.view.select")).trigger("click");
  await wrapper.findAllComponents(CharacterCard)[0]!.get("button").trigger("click");
  await wrapper.get(`button[aria-label="${t("characters.cancelSelection")}"]`).trigger("click");
});
it("imports cards with success/failure feedback and resets the file input", async () => {
  installAppApi();
  let fail = false;
  server.use(
    http.post("/api/characters/import", () =>
      fail
        ? HttpResponse.json({ detail: "Invalid card" }, { status: 400 })
        : HttpResponse.json({ id: "imported" }, { status: 201 }),
    ),
  );
  const { wrapper } = await mountView(CharactersView, "/characters");
  await vi.waitFor(() =>
    expect(wrapper.findAllComponents(CharacterCard).length).toBeGreaterThan(0),
  );
  const input = wrapper.get('input[type="file"]');
  Object.defineProperty(input.element, "files", {
    value: [new File(["{}"], "card.json", { type: "application/json" })],
    configurable: true,
  });
  await input.trigger("change");
  await vi.waitFor(() =>
    expect(useToastState().value.at(-1)?.title).toBe(t("characters.imported")),
  );
  fail = true;
  await input.trigger("change");
  await vi.waitFor(() =>
    expect(useToastState().value.at(-1)?.title).toBe(t("characters.importFailed")),
  );
  expect((input.element as HTMLInputElement).value).toBe("");
});
it("restores URL filters, renders an empty library, and navigates to creation", async () => {
  const { db } = installAppApi();
  db.characters.splice(0);
  const { wrapper, router } = await mountView(
    CharactersView,
    "/characters?sort=newest&view=list",
    "/characters",
  );
  await vi.waitFor(() => expect(wrapper.text()).toContain(t("characters.libraryAwaits")));
  await button(wrapper, t("characters.createNew")).trigger("click");
  await vi.waitFor(() => expect(router.currentRoute.value.path).toBe("/characters/create"));
});

it("restores gallery position and saves it when entering a character", async () => {
  const { db } = installAppApi();
  const panel = document.createElement("div");
  panel.dataset.workspaceScroll = "";
  document.body.append(panel);
  Object.defineProperties(panel, { scrollHeight: { value: 1800 }, clientHeight: { value: 800 } });
  const originalState = window.history.state;
  window.history.replaceState({ characterGalleryScroll: 300 }, "");
  try {
    const { wrapper, root, router } = await mountView(CharactersView, "/characters");
    panel.append(root.element);
    await vi.waitFor(() => expect(panel.scrollTop).toBe(300));
    const card = wrapper.findComponent(CharacterCard);
    await card.get("img").trigger("error");
    expect(card.find("img").exists()).toBe(false);
    expect(card.getComponent({ name: "CharacterAvatar" }).text()).toMatch(/^[\p{L}]{1,2}$/u);
    panel.scrollTop = 420;
    await card.get("button").trigger("click");
    await vi.waitFor(() => expect(router.currentRoute.value.params.id).toBe(db.characters[0].id));
    expect(window.history.state.characterGalleryScroll).toBe(420);
    root.unmount();
  } finally {
    window.history.replaceState(originalState, "");
    panel.remove();
  }
});

it("loads remaining pages when filtering activates, handles partial bulk delete failures, and clicks import", async () => {
  const { db } = installAppApi();
  const page1 = db.characters.slice(0, 2);
  const page2 = db.characters.slice(2, 4);
  const pages: number[] = [];
  server.use(
    http.get("/api/characters", ({ request }) => {
      const page = Number(new URL(request.url).searchParams.get("page") ?? "1");
      pages.push(page);
      return HttpResponse.json({
        items: page === 1 ? page1 : page2,
        meta: { page, limit: 24, total: 4, has_more: page === 1 },
      });
    }),
    http.delete("/api/characters/:id", ({ params }) =>
      params.id === page2[0].id
        ? HttpResponse.json({ detail: "In use" }, { status: 409 })
        : new HttpResponse(null, { status: 204 }),
    ),
  );
  const { wrapper } = await mountView(CharactersView, "/characters");
  await vi.waitFor(() => expect(wrapper.findAllComponents(CharacterCard)).toHaveLength(2));

  const importInput = wrapper.get<HTMLInputElement>('input[type="file"]');
  const clickSpy = vi.spyOn(importInput.element, "click").mockImplementation(() => {});
  await button(wrapper, t("characters.importBtn")).trigger("click");
  expect(clickSpy).toHaveBeenCalledOnce();

  await wrapper.get('input[aria-label="Search characters"]').setValue(page2[0].name);
  await vi.waitFor(() => expect(pages).toEqual([1, 2]));
  await vi.waitFor(() => expect(wrapper.text()).toContain(page2[0].name));
  await wrapper.get('input[aria-label="Search characters"]').setValue("");

  await button(wrapper, t("characters.view.select")).trigger("click");
  const cards = wrapper.findAllComponents(CharacterCard);
  await cards[0]!.get("button").trigger("click");
  await cards[2]!.get("button").trigger("click");
  await button(wrapper, t("common.delete")).trigger("click");
  const dialog = new DOMWrapper(document.querySelector<HTMLElement>('[role="dialog"]')!);
  await button(dialog, t("common.delete")).trigger("click");
  await vi.waitFor(() =>
    expect(useToastState().value.at(-1)?.title).toBe(t("characters.deleteFailed")),
  );
});

it("starts a tale from the context menu and renders relative ages in list view", async () => {
  const { db } = installAppApi();
  db.profiles.splice(1);
  const now = Date.now();
  db.characters[0].updated_at = new Date(now - 10_000).toISOString();
  db.characters[1].updated_at = new Date(now - 5 * 60_000).toISOString();
  db.characters[2].updated_at = new Date(now - 3 * 3_600_000).toISOString();
  db.characters[3].updated_at = new Date(now - 2 * 86_400_000).toISOString();
  server.use(
    http.post("/api/chats", () => HttpResponse.json({ ...db.chats[0], id: "started-tale" })),
  );
  const { wrapper, router } = await mountView(
    CharactersView,
    "/characters?view=list",
    "/characters",
  );
  await vi.waitFor(() =>
    expect(wrapper.findAllComponents(CharacterListRow).length).toBeGreaterThan(3),
  );
  expect(wrapper.text()).toContain("just now");
  expect(wrapper.text()).toContain("5m ago");
  expect(wrapper.text()).toContain("3h ago");
  expect(wrapper.text()).toContain("2d ago");

  const row = wrapper.findAllComponents(CharacterListRow)[0]!;
  await row.get('button[aria-haspopup="true"]').trigger("click");
  await button(row, "Start Tale").trigger("click");
  await vi.waitFor(() => expect(router.currentRoute.value.path).toBe("/chats/started-tale"));
});
