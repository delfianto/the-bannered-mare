import { afterEach, beforeEach, expect, it, vi } from "vite-plus/test";
import { DOMWrapper } from "@vue/test-utils";
import { http, HttpResponse } from "msw";
import ChatView from "../chat/ChatView.vue";
import { installAppApi } from "@/test/appApi";
import { mountView, button, pickOption } from "@/test/views";
import { server } from "@/mocks/server";
import { useSuggestionSettings } from "@/composables/useSuggestionSettings";
import { useToastState } from "@/composables/useToast";
import i18n from "@/i18n";
import { deferred } from "@/test/helpers";
const t = (k: string) => i18n.global.t(k);
const dialog = () => new DOMWrapper(document.querySelector<HTMLElement>('[role="dialog"]')!);
beforeEach(() => {
  const s = useSuggestionSettings();
  s.replySuggestionsEnabled.value = true;
  s.autoGenerateTones.value = false;
});
afterEach(() => {
  vi.restoreAllMocks();
  useToastState().value = [];
});
function chatApi() {
  const api = installAppApi();
  const suggestions: { mode: string; tone?: string }[] = [];
  let fail = false;
  let sent = false;
  server.use(
    http.get("/api/chats/:id/messages", ({ params }) =>
      HttpResponse.json({
        items: sent
          ? [
              {
                id: "user",
                chat_id: params.id,
                role: "user",
                content: "Hello",
                active_index: 0,
                created_at: new Date().toISOString(),
              },
            ]
          : [
              {
                id: "assistant",
                chat_id: params.id,
                role: "assistant",
                content: "Welcome, traveler.",
                active_index: 0,
                created_at: new Date().toISOString(),
              },
            ],
        meta: { has_more: false, cursor: null },
      }),
    ),
    http.post("/api/chats/:id/messages/suggestions", async ({ request }) => {
      const body = (await request.json()) as { mode: string; tone?: string };
      suggestions.push(body);
      return HttpResponse.json({
        suggestions: fail
          ? []
          : body.mode === "tones"
            ? ["Curious", "Bold"]
            : body.mode === "impersonate"
              ? ["I seek the archive."]
              : ["Tell me more.", "Who are you?"],
      });
    }),
    http.post("/api/chats/:id/messages", () => {
      sent = true;
      return fail
        ? HttpResponse.json({ detail: "Provider unavailable" }, { status: 503 })
        : new HttpResponse(
            'data: {"type":"text","content":"The archive opens."}\n\ndata: [DONE]\n\n',
            { headers: { "Content-Type": "text/event-stream" } },
          );
    }),
    http.post("/api/chats/:id/profile", async ({ params, request }) => {
      const body = (await request.json()) as { profile_id: string };
      const row = api.db.chats.find((c) => c.id === params.id)!;
      row.last_profile_name = api.db.profiles.find((p) => p.id === body.profile_id)?.name;
      return HttpResponse.json(row);
    }),
  );
  return { ...api, suggestions, setFail: (v: boolean) => (fail = v) };
}
it("drafts a toned reply, loads candidates, sends a stream and changes sessions", async () => {
  const { db, suggestions } = chatApi();
  const { wrapper, router } = await mountView(
    ChatView,
    `/chats/${db.chats[0].id}`,
    "/chats/:chatId",
    "chat",
  );
  await vi.waitFor(() => expect(wrapper.text()).toContain("Welcome, traveler."));
  await button(wrapper, t("chat.suggest.button")).trigger("click");
  await button(wrapper, t("chat.suggest.tones")).trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Curious"));
  await button(wrapper, "Curious").trigger("click");
  await vi.waitFor(() =>
    expect((wrapper.get("textarea").element as HTMLTextAreaElement).value).toBe(
      "I seek the archive.",
    ),
  );
  expect(suggestions.at(-1)).toMatchObject({ mode: "impersonate", tone: "Curious" });
  await button(wrapper, t("chat.suggest.button")).trigger("click");
  await button(wrapper, t("chat.getSuggestions")).trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Tell me more."));
  await button(wrapper, "Tell me more.").trigger("click");
  expect(wrapper.get("textarea").element.value).toBe("I seek the archive.");
  await button(wrapper, t("common.cancel")).trigger("click");
  await button(wrapper, "Tell me more.").trigger("click");
  await button(wrapper, t("chat.insertSuggestion")).trigger("click");
  expect(wrapper.get("textarea").element.value).toBe("I seek the archive.\n\nTell me more.");
  expect(wrapper.text()).not.toContain("The archive opens.");
  await wrapper.get("textarea").trigger("keydown", { key: "Enter", isComposing: true });
  expect(wrapper.get("textarea").element.value).toContain("Tell me more.");

  await wrapper.get("textarea").trigger("focus");
  await wrapper.get("textarea").trigger("keydown", { key: "Enter", shiftKey: true });
  await wrapper.get("textarea").trigger("keydown", { key: "Enter" });
  await vi.waitFor(() => expect(wrapper.text()).toContain("The archive opens."));
  expect((wrapper.get("textarea").element as HTMLTextAreaElement).value).toBe("");
  const tales = new DOMWrapper(document.querySelector<HTMLDialogElement>("dialog")!);
  const session = tales
    .findAll("button")
    .find((b) => b.text().includes(db.chats[1].character.name));
  expect(session).toBeDefined();
  await session!.trigger("click");
  await vi.waitFor(() => expect(router.currentRoute.value.params.chatId).toBe(db.chats[1].id));
});
it("shows failed suggestions and generation, supports retry and dismissal", async () => {
  const { db, setFail } = chatApi();
  const { wrapper } = await mountView(
    ChatView,
    `/chats/${db.chats[0].id}`,
    "/chats/:chatId",
    "chat",
  );
  await vi.waitFor(() => expect(wrapper.text()).toContain("Welcome, traveler."));
  setFail(true);
  await button(wrapper, t("chat.suggest.button")).trigger("click");
  for (const key of ["chat.suggest.tones", "chat.getSuggestions", "chat.moods.boldly"]) {
    await button(wrapper, t(key)).trigger("click");
    await vi.waitFor(() =>
      expect(useToastState().value.at(-1)?.title).toBe(t("chat.suggest.error")),
    );
  }
  await wrapper.get("textarea").setValue("Hello");
  await wrapper.get(`button[aria-label="${t("chat.sendMessage")}"]`).trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Provider unavailable"));
  await button(wrapper, t("chat.error.retry")).trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Provider unavailable"));
  await button(wrapper, t("chat.error.dismiss")).trigger("click");
  expect(wrapper.text()).not.toContain("Provider unavailable");
});
it("opens every drawer tab, changes settings, renames and deletes the active session", async () => {
  const { db, requests } = chatApi();
  const chat = db.chats[0];
  chat.last_profile_name = db.profiles[0].name;
  const { wrapper, router } = await mountView(
    ChatView,
    `/chats/${chat.id}`,
    "/chats/:chatId",
    "chat",
  );
  await vi.waitFor(() => expect(wrapper.text()).toContain("Welcome, traveler."));
  await wrapper.get(`button[aria-label="${t("chat.sceneTools")}"]`).trigger("click");
  await vi.waitFor(() => expect(dialog().text()).toContain(chat.character.name));
  const details = dialog().get("details");
  (details.element as HTMLDetailsElement).open = true;
  await details.trigger("toggle");
  await vi.waitFor(() =>
    expect(dialog().text()).toContain(db.characters[0].description!.slice(0, 50)),
  );
  await button(dialog(), t("chat.toolsSetup")).trigger("click");
  await button(dialog(), t("chat.toolsInspect")).trigger("click");
  await vi.waitFor(() => expect(dialog().text()).toContain("Test model"));
  await button(dialog(), t("chat.drawer.tabs.logs")).trigger("click");
  await vi.waitFor(() => expect(dialog().text()).toContain(db.logs[0].model));
  const logButton = dialog()
    .findAll("button")
    .find((b) => b.text().includes(db.logs[0].model))!;
  await logButton.trigger("click");
  expect(dialog().text()).toContain(t("chat.drawer.logsRequest"));
  await dialog()
    .get(`button[aria-label="${t("chat.drawer.logsRefresh")}"]`)
    .trigger("click");
  await button(dialog(), t("chat.toolsBackToSetup")).trigger("click");
  await vi.waitFor(() =>
    expect(dialog().findAll('input[type="radio"]').length).toBe(db.profiles.length),
  );
  const menus = dialog().findAll('[aria-haspopup="listbox"]');
  const model = db.models.find((m) => m.enabled && m.id !== chat.model.id)!;
  await vi.waitFor(async () => {
    await menus[0]!.trigger("click");
    const options = Array.from(document.querySelectorAll<HTMLElement>('[role="option"]'));
    const option = options.find((item) => item.textContent?.trim() === model.display_name);
    if (!option) await menus[0]!.trigger("click");
    expect(option).toBeDefined();
    option?.click();
  });
  await vi.waitFor(() =>
    expect(
      requests.some(
        (r) => r.method === "PUT" && (r.body as { model_id?: string })?.model_id === model.id,
      ),
    ).toBe(true),
  );
  await pickOption(menus[1]!, model.display_name);
  await vi.waitFor(() =>
    expect(
      requests.some((r) => (r.body as { task_model_id?: string })?.task_model_id === model.id),
    ).toBe(true),
  );
  await pickOption(menus[1]!, t("chat.model.sameAsChat"));
  await button(dialog(), t("chat.profile.reapply")).trigger("click");
  await dialog().findAll('input[type="radio"]')[1]!.setValue(true);
  await button(dialog(), t("chat.persona.title")).trigger("click");
  await vi.waitFor(() => expect(dialog().text()).toContain(db.personas[0].name));
  const persona = dialog()
    .findAll("button")
    .find((b) => b.text().startsWith(db.personas[0].name))!;
  await persona.trigger("click");
  await button(dialog(), t("chat.persona.none")).trigger("click");
  await button(dialog(), t("chat.toolsStory")).trigger("click");
  await vi.waitFor(() =>
    expect(dialog().text()).toContain(db.memories.find((item) => item.chat_id === chat.id)!.name),
  );
  await vi.waitFor(() => expect(dialog().text()).toContain(db.lorebooks[0].name));
  const book = dialog()
    .findAll("details")
    .find((item) => item.text().includes(db.lorebooks[0].name))!;
  (book.element as HTMLDetailsElement).open = true;
  await book.trigger("toggle");
  await vi.waitFor(() => expect(book.text()).toContain(db.lorebooks[0].entries[0].name));
  await button(dialog(), t("chat.toolsSetup")).trigger("click");
  const rename = dialog().get("input.input-field");
  await rename.setValue("  Renamed adventure  ");
  await rename.trigger("blur");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Renamed adventure"));
  await button(dialog(), t("common.delete")).trigger("click");
  await button(dialog(), t("common.deleteConfirm")).trigger("click");
  await vi.waitFor(() => expect(router.currentRoute.value.params.chatId).toBe(db.chats[0].id));
  document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
});
it("provides an actionable empty chat library", async () => {
  const { db } = chatApi();
  db.chats.splice(0);
  const { wrapper, router } = await mountView(ChatView, "/chats", "/chats", "chats");
  await vi.waitFor(() => expect(wrapper.text()).toContain("No Tales Begun"));
  await button(wrapper, "Browse Characters").trigger("click");
  await vi.waitFor(() => expect(router.currentRoute.value.path).toBe("/characters"));
});

it("preserves a passage and draft across reading views and offers honest passage actions", async () => {
  const { db } = chatApi();
  server.use(
    http.get("/api/chats/:id/messages/:messageId/alternatives", () => HttpResponse.json([])),
  );
  const copy = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue(undefined);
  const { wrapper } = await mountView(
    ChatView,
    `/chats/${db.chats[0].id}`,
    "/chats/:chatId",
    "chat",
  );
  await vi.waitFor(() => expect(wrapper.text()).toContain("Welcome, traveler."));
  const passage = wrapper.get("[data-message-id]");
  const draft = wrapper.get("textarea");
  await draft.setValue("My draft");
  await button(passage, t("chat.actions.copy")).trigger("click");
  await vi.waitFor(() => expect(copy).toHaveBeenCalledWith("Welcome, traveler."));
  copy.mockRejectedValueOnce(new Error("Clipboard unavailable"));
  await button(passage, t("chat.actions.copy")).trigger("click");
  await vi.waitFor(() =>
    expect(useToastState().value.some((toast) => toast.title === t("chat.copyFailed"))).toBe(true),
  );
  await button(passage, t("chat.alternatives")).trigger("click");
  await vi.waitFor(() =>
    expect(useToastState().value.some((toast) => toast.title === t("chat.noAlternatives"))).toBe(
      true,
    ),
  );
  expect(passage.find("button[title='Bookmark']").exists()).toBe(false);

  const select = wrapper.get('select[aria-label="Reading view"]');
  await select.setValue("dialogue");
  expect(wrapper.get("[data-message-id]").element).toBe(passage.element);
  expect(draft.element.value).toBe("My draft");
  await select.setValue("chronicle");
});

it("loads a direct link outside the first page and keeps the existing session selectable", async () => {
  const { db } = chatApi();
  const target = db.chats[1];
  server.use(
    http.get("/api/chats", () =>
      HttpResponse.json({ items: [db.chats[0]], meta: { has_more: false, cursor: null } }),
    ),
    http.get("/api/chats/:id", () => HttpResponse.json(target)),
  );
  const { wrapper } = await mountView(ChatView, `/chats/${target.id}`, "/chats/:chatId", "chat");
  await vi.waitFor(() => expect(wrapper.text()).toContain(target.title));
  expect(wrapper.text()).toContain("Welcome, traveler.");
});

it("persists bookmark changes and opens a saved passage from scene notes", async () => {
  const { db } = chatApi();
  const chat = db.chats[0];
  let saved = false;
  let fail = false;
  const passage = {
    id: "assistant",
    role: "assistant",
    chat_id: chat.id,
    content: "Welcome, traveler.",
    created_at: new Date().toISOString(),
  };
  server.use(
    http.put("/api/bookmarks/messages/assistant", async ({ request }) => {
      if (fail) return HttpResponse.json({ detail: "Unavailable" }, { status: 503 });
      saved = ((await request.json()) as { is_bookmarked: boolean }).is_bookmarked;
      return HttpResponse.json({ ...passage, is_bookmarked: saved });
    }),
    http.get("/api/bookmarks/messages", () => HttpResponse.json({ items: saved ? [passage] : [] })),
  );
  const { wrapper } = await mountView(ChatView, `/chats/${chat.id}`, "/chats/:chatId", "chat");
  await vi.waitFor(() => expect(wrapper.text()).toContain(passage.content));
  await button(wrapper, t("chat.actions.bookmark")).trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).toContain(t("bookmarks.removeBookmark")));
  expect(saved).toBe(true);
  await wrapper.get(`button[aria-label="${t("chat.sceneTools")}"]`).trigger("click");
  const notes = dialog();
  await vi.waitFor(() => expect(notes.text()).toContain(passage.content));
  await button(wrapper, t("bookmarks.removeBookmark")).trigger("click");
  await vi.waitFor(() => expect(notes.text()).not.toContain(passage.content));
  await button(wrapper, t("chat.actions.bookmark")).trigger("click");
  await vi.waitFor(() => expect(notes.text()).toContain(passage.content));
  await button(notes, passage.content).trigger("click");
  await vi.waitFor(() => expect(notes.attributes("aria-hidden")).toBe("true"));
  fail = true;
  await button(wrapper, t("bookmarks.removeBookmark")).trigger("click");
  await vi.waitFor(() =>
    expect(useToastState().value.some((toast) => toast.title === t("chat.bookmarkFailed"))).toBe(
      true,
    ),
  );
  expect(saved).toBe(true);
});

it("opens an older bookmark while another control is loading history", async () => {
  const { db } = chatApi();
  const chat = db.chats[0];
  const gate = deferred<void>();
  const cursors: string[] = [];
  const passage = (id: string, content: string) => ({
    id,
    role: "assistant",
    chat_id: chat.id,
    content,
    created_at: "2026-07-01T00:00:00Z",
  });
  const saved = passage("saved", "The journal is beneath the stairs.");
  server.use(
    http.get("/api/bookmarks/messages", () => HttpResponse.json({ items: [saved] })),
    http.get("/api/chats/:id/messages", async ({ request }) => {
      const cursor = new URL(request.url).searchParams.get("cursor");
      if (!cursor) {
        return HttpResponse.json({
          items: [passage("recent", "A recent turn")],
          meta: { has_more: true, cursor: "middle" },
        });
      }
      cursors.push(cursor);
      if (cursor === "middle") {
        await gate.promise;
        return HttpResponse.json({
          items: [passage("middle", "A middle turn")],
          meta: { has_more: true, cursor: "older" },
        });
      }
      return HttpResponse.json({ items: [saved], meta: { has_more: false, cursor: null } });
    }),
  );
  const { wrapper } = await mountView(ChatView, `/chats/${chat.id}`, "/chats/:chatId", "chat");
  await vi.waitFor(() => expect(wrapper.text()).toContain("A recent turn"));
  await wrapper.get("textarea").setValue("Current draft");
  await button(wrapper, t("chat.loadEarlier")).trigger("click");
  await vi.waitFor(() => expect(cursors).toEqual(["middle"]));
  await wrapper.get(`button[aria-label="${t("chat.sceneTools")}"]`).trigger("click");
  const notes = dialog();
  await vi.waitFor(() => expect(notes.text()).toContain(saved.content));
  await button(notes, saved.content).trigger("click");

  gate.resolve();
  await vi.waitFor(() =>
    expect(document.activeElement).toBe(wrapper.get('[data-message-id="saved"]').element),
  );
  expect(cursors).toEqual(["middle", "older"]);
  expect(useToastState().value.some((toast) => toast.title === t("chat.passageMissing"))).toBe(
    false,
  );
  expect(wrapper.get("textarea").element.value).toBe("Current draft");
});

it("reports an unavailable saved passage without changing the draft", async () => {
  const { db } = chatApi();
  const { wrapper, router } = await mountView(
    ChatView,
    `/chats/${db.chats[0].id}`,
    "/chats/:chatId",
    "chat",
  );
  await vi.waitFor(() => expect(wrapper.text()).toContain("Welcome, traveler."));
  await wrapper.get("textarea").setValue("My unfinished thought");
  await router.replace({ query: { passage: "absent" } });
  await vi.waitFor(() =>
    expect(useToastState().value.some((toast) => toast.title === t("chat.passageMissing"))).toBe(
      true,
    ),
  );
  expect(wrapper.get("textarea").element.value).toBe("My unfinished thought");
});

it("adds, edits and removes an anchored chapter without changing its passage", async () => {
  const { db } = chatApi();
  const chat = db.chats[0];
  const chapter = { id: "assistant", created_at: new Date().toISOString(), chapter_title: "First" };
  let reject = false;
  server.use(
    http.get("/api/chats/:id/chapters", () => HttpResponse.json([chapter])),
    http.put("/api/chats/:id/messages/:messageId/chapter", async ({ request }) =>
      reject
        ? HttpResponse.json({ detail: "Unavailable" }, { status: 503 })
        : HttpResponse.json({ ...chapter, ...((await request.json()) as object) }),
    ),
    http.get("/api/bookmarks/messages", () => HttpResponse.json({ items: [] })),
  );
  localStorage.setItem("tale-last-read", JSON.stringify({ [chat.id]: Date.now() - 90_000_000 }));
  const { wrapper } = await mountView(ChatView, `/chats/${chat.id}`, "/chats/:chatId", "chat");
  await vi.waitFor(() => expect(wrapper.text()).toContain(chapter.chapter_title));
  expect(wrapper.text()).toContain(t("chat.previously"));
  await button(wrapper, t("chat.skipRecap")).trigger("click");
  expect(wrapper.text()).not.toContain(t("chat.previously"));

  const editor = new DOMWrapper(
    document.querySelector<HTMLDialogElement>(`dialog[aria-label="${t("chat.chapters")}"]`)!,
  );
  await button(wrapper, t("chat.editChapter")).trigger("click");
  await editor.get("input[required]").setValue("Second");
  await editor.findAll("input")[1].setValue("Library");
  await editor.findAll("input")[2].setValue("Midnight");
  reject = true;
  await editor.get("form").trigger("submit");
  await vi.waitFor(() =>
    expect(useToastState().value.some((item) => item.title === t("chat.chapterFailed"))).toBe(true),
  );
  expect((editor.get("input[required]").element as HTMLInputElement).value).toBe("Second");
  reject = false;
  await editor.get("form").trigger("submit");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Library · Midnight"));
  await wrapper.get(`button[aria-label="${t("chat.sceneTools")}"]`).trigger("click");
  const notes = dialog();
  await button(notes, "Second").trigger("click");
  await button(wrapper, t("chat.editChapter")).trigger("click");
  await button(editor, t("chat.removeChapter")).trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).not.toContain("Library · Midnight"));
  expect(wrapper.text()).toContain("Welcome, traveler.");
  await button(wrapper, t("chat.addChapter")).trigger("click");
  expect((editor.get("input[required]").element as HTMLInputElement).value).toBe("");
  await editor.get("form").trigger("submit");
  expect(wrapper.text()).not.toContain(chapter.chapter_title);
  localStorage.removeItem("tale-last-read");
});

it("exposes a chapter list failure without hiding the story", async () => {
  const { db } = chatApi();
  server.use(
    http.get("/api/chats/:id/chapters", () =>
      HttpResponse.json({ detail: "Offline" }, { status: 503 }),
    ),
  );
  const root = await mountView(ChatView, `/chats/${db.chats[0].id}`, "/chats/:chatId", "chat");
  await vi.waitFor(() => expect(root.wrapper.text()).toContain("Welcome, traveler."));
  await root.wrapper.get(`button[aria-label="${t("chat.sceneTools")}"]`).trigger("click");
  await vi.waitFor(() => expect(dialog().text()).toContain(t("chat.chapterFailed")));
});

it("migrates Cinematic and keeps art and history independent when images fail", async () => {
  const { db } = chatApi();
  const chat = db.chats[0];
  const rows = [1, 2, 3]
    .map((i) => ({
      id: `cinematic-${i}`,
      chat_id: chat.id,
      role: "assistant",
      content: `Cinematic passage ${i}`,
      created_at: new Date().toISOString(),
    }))
    .reverse();
  server.use(
    http.get("/api/chats/:id/messages", () =>
      HttpResponse.json({ items: rows, meta: { has_more: false } }),
    ),
  );
  localStorage.setItem("scene-artwork", JSON.stringify({ [chat.id]: "archive" }));
  localStorage.setItem("chat-presentation", "cinematic");
  const { wrapper } = await mountView(ChatView, `/chats/${chat.id}`, "/chats/:chatId", "chat");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Cinematic passage 3"));
  expect(localStorage.getItem("chat-presentation")).toBe("chronicle");
  const art = wrapper.get('button[aria-label="Scene art"]');
  expect(art.attributes("aria-pressed")).toBe("true");
  expect(wrapper.text()).not.toContain("Cinematic passage 1");

  const stage = wrapper.get('section[aria-label="Scene art"]');
  expect(stage.findAll("img").length).toBeGreaterThan(0);
  for (const img of stage.findAll("img")) {
    await img.trigger("error");
    expect(img.element.style.visibility).toBe("hidden");
  }

  await art.trigger("click");
  expect(wrapper.find('section[aria-label="Scene art"]').exists()).toBe(false);
  expect(wrapper.text()).not.toContain("Cinematic passage 1");
  const showHistory = wrapper.get(`button[aria-label="${t("chat.showHistory")}"]`);
  await showHistory.trigger("click");
  expect(wrapper.text()).toContain("Cinematic passage 1");
  await wrapper.get(`button[aria-label="${t("chat.focusExchange")}"]`).trigger("click");
  expect(wrapper.text()).not.toContain("Cinematic passage 1");
  await wrapper.get(`button[aria-label="${t("chat.showHistory")}"]`).trigger("click");
  localStorage.removeItem("scene-artwork");
  localStorage.removeItem("chat-presentation");
  localStorage.removeItem("chat-scene-art");
  localStorage.removeItem("chat-focus-exchange");
});

it("illustrates Dialogue history without reattributing earlier player turns", async () => {
  const { db } = chatApi();
  const chat = db.chats[0];
  const persona = db.personas[0];
  chat.persona_id = persona.id;
  persona.avatar = "/persona.webp";
  server.use(
    http.get("/api/chats/:id/messages", () =>
      HttpResponse.json({
        items: [
          { id: "reply", role: "assistant", content: "A new reply." },
          { id: "current-player", role: "user", content: "A new turn." },
          { id: "past-player", role: "user", content: "An earlier turn." },
        ].map((row) => ({ chat_id: chat.id, created_at: new Date().toISOString(), ...row })),
        meta: { has_more: false },
      }),
    ),
  );
  localStorage.setItem("chat-presentation", "dialogue");
  localStorage.setItem("chat-scene-art", "true");
  const { wrapper } = await mountView(ChatView, `/chats/${chat.id}`, "/chats/:chatId", "chat");

  const current = () => wrapper.get('[data-message-id="current-player"]');
  await vi.waitFor(() => expect(current().get("img").attributes("src")).toBe("/persona.webp"));
  expect(current().text()).toContain("Writing as " + persona.name);
  const earlier = wrapper.get('[data-message-id="past-player"]');
  expect(earlier.text()).toContain(t("chat.you"));
  expect(earlier.get("img").attributes("src")).toBe("/persona.webp");
  expect(earlier.text()).not.toContain("Writing as " + persona.name);
  expect(wrapper.get('[data-message-id="reply"]').findAll("img")).toHaveLength(1);

  await wrapper.get('button[aria-label="Scene art"]').trigger("click");
  expect(current().find("img").exists()).toBe(false);
  localStorage.removeItem("chat-presentation");
  localStorage.removeItem("chat-scene-art");
});

it("keeps the branch form after failure and submits a selected alternate without editing the source", async () => {
  const { db } = chatApi();
  const source = db.chats[0];
  const branch = {
    ...source,
    id: "new-branch",
    title: "At the crossroads",
    parent_chat_id: source.id,
    branch_from_message_id: "assistant",
  };
  let reject = true;
  const requests: unknown[] = [];
  server.use(
    http.get("/api/chats/:id/messages/:messageId/alternatives", () =>
      HttpResponse.json([
        { id: "one", ordinal: 0, content: "Welcome, traveler." },
        { id: "two", ordinal: 1, content: "A different welcome." },
      ]),
    ),
    http.post("/api/chats/:id/branches", async ({ request }) => {
      requests.push(await request.json());
      return reject
        ? HttpResponse.json({ detail: "Unavailable" }, { status: 503 })
        : HttpResponse.json(branch, { status: 201 });
    }),
  );
  const { wrapper, router } = await mountView(
    ChatView,
    `/chats/${source.id}`,
    "/chats/:chatId",
    "chat",
  );
  await vi.waitFor(() => expect(wrapper.text()).toContain("Welcome, traveler."));
  const drawer = new DOMWrapper(
    document.querySelector<HTMLDialogElement>(`dialog[aria-label="${t("chat.branchFromHere")}"]`)!,
  );
  await button(wrapper, t("chat.branchFromHere")).trigger("click");
  await vi.waitFor(() => expect(drawer.find("select").exists()).toBe(true));
  await drawer.get("select").setValue("two");
  expect(drawer.text()).toContain("A different welcome.");
  const title = drawer.get("input");
  await title.setValue("At the crossroads");
  await drawer.get("form").trigger("submit");
  await vi.waitFor(() =>
    expect(useToastState().value.some((toast) => toast.title === t("chat.branchFailed"))).toBe(
      true,
    ),
  );
  expect(title.element.value).toBe("At the crossroads");
  reject = false;
  await drawer.get("form").trigger("submit");
  await vi.waitFor(() => expect(router.currentRoute.value.params.chatId).toBe(branch.id));
  expect(requests.at(-1)).toMatchObject({ message_id: "assistant", alternative_id: "two" });
  expect(wrapper.text()).toContain(t("chat.branchTimeline"));
});

it("plays ambience from scene notes and exposes mute and stop while reading", async () => {
  const { db } = chatApi();
  const play = vi.fn().mockResolvedValue(undefined);
  const stop = vi.fn();
  vi.stubGlobal(
    "Audio",
    class extends EventTarget {
      play = play;
      pause = stop;
      removeAttribute() {}
      load() {}
    },
  );
  const { wrapper } = await mountView(
    ChatView,
    `/chats/${db.chats[0].id}`,
    "/chats/:chatId",
    "chat",
  );
  await vi.waitFor(() => expect(wrapper.text()).toContain("Welcome, traveler."));
  await wrapper.get(`button[aria-label="${t("chat.sceneTools")}"]`).trigger("click");
  const notes = dialog();
  try {
    expect(play).not.toHaveBeenCalled();
    await notes.get("select").setValue("hearth");
    await notes.get('input[type="range"]').setValue("22");
    await button(notes, t("chat.ambience.play")).trigger("click");
    await vi.waitFor(() => expect(play).toHaveBeenCalledOnce());
    await button(notes, t("chat.ambience.mute")).trigger("click");
    await notes.get('button[aria-label="Close"]').trigger("click");
    await vi.waitFor(() => expect(wrapper.text()).toContain(t("chat.ambience.unmute")));
    await button(wrapper, t("chat.ambience.unmute")).trigger("click");
    await button(wrapper, t("chat.ambience.stop")).trigger("click");
    expect(stop).toHaveBeenCalledOnce();
    expect(wrapper.text()).not.toContain(t("chat.ambience.stop"));
    await wrapper.get(`button[aria-label="${t("chat.sceneTools")}"]`).trigger("click");
    play.mockRejectedValueOnce(new Error("Audio blocked"));
    await button(notes, t("chat.ambience.play")).trigger("click");
    await vi.waitFor(() => expect(notes.text()).toContain(t("chat.ambience.failed")));
  } finally {
    vi.unstubAllGlobals();
  }
});

it("auto-selects the first tale from /chats, supports zen mode, auto-title, and Enter rename", async () => {
  const { db } = chatApi();
  db.chats[0].title = "";
  let titled = 0;
  server.use(
    http.post("/api/chats/:id/messages/title", () => {
      titled++;
      return HttpResponse.json({ title: "Auto Named Tale" });
    }),
  );
  const { wrapper, router } = await mountView(ChatView, "/chats", "/chats/:chatId?", "chat");
  await vi.waitFor(() => expect(router.currentRoute.value.params.chatId).toBe(db.chats[0].id));
  await vi.waitFor(() => expect(wrapper.text()).toContain("Welcome, traveler."));

  await wrapper.get("textarea").setValue("Hello");
  await wrapper.get(`button[aria-label="${t("chat.sendMessage")}"]`).trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Auto Named Tale"));
  expect(titled).toBe(1);

  await button(wrapper, t("chat.zen")).trigger("click");
  expect(wrapper.text()).toContain(t("chat.exitZen"));
  await button(wrapper, t("chat.exitZen")).trigger("click");

  await wrapper.get(`button[aria-label="${t("chat.sceneTools")}"]`).trigger("click");
  await button(dialog(), t("chat.toolsSetup")).trigger("click");
  const rename = dialog().get("input.input-field");
  await rename.setValue("Key Renamed Tale");
  await rename.trigger("keydown", { key: "Enter" });
  await rename.trigger("blur");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Key Renamed Tale"));

  // Closing suggestions panel with Back and replacing draft from a candidate card
  await dialog().get('button[aria-label="Close"]').trigger("click");
  await button(wrapper, t("chat.suggest.button")).trigger("click");
  await button(wrapper, t("chat.getSuggestions")).trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Tell me more."));
  await button(wrapper, t("chat.suggest.back")).trigger("click");
  expect(wrapper.text()).toContain(t("chat.getSuggestions"));
  await wrapper.get("textarea").setValue("Old draft");
  await button(wrapper, t("chat.getSuggestions")).trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Tell me more."));
  await button(wrapper, "Tell me more.").trigger("click");
  await button(wrapper, t("chat.replaceDraft")).trigger("click");
  expect(wrapper.get("textarea").element.value).toBe("Tell me more.");
});

it("handles scene-note bookmark fetch failures and missing deep-linked sessions gracefully", async () => {
  const { db } = chatApi();
  server.use(
    http.get("/api/bookmarks/messages", () =>
      HttpResponse.json({ detail: "Unavailable" }, { status: 503 }),
    ),
    http.get("/api/chats/:id", () => HttpResponse.json({ detail: "Not found" }, { status: 404 })),
  );
  const { wrapper } = await mountView(ChatView, "/chats/missing-id", "/chats/:chatId", "chat");
  await vi.waitFor(() => expect(wrapper.text()).toContain(t("chat.selectTale")));
  await button(wrapper, t("chat.selectTale")).trigger("click");
  const tales = new DOMWrapper(document.querySelector<HTMLDialogElement>("dialog")!);
  expect(tales.text()).toContain(db.chats[0].character.name);

  const sessionBtn = tales
    .findAll("button")
    .find((b) => b.text().includes(db.chats[0].character.name))!;
  await sessionBtn.trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).toContain("Welcome, traveler."));
  await wrapper.get(`button[aria-label="${t("chat.sceneTools")}"]`).trigger("click");
  await vi.waitFor(() =>
    expect(useToastState().value.some((toast) => toast.title === t("chat.bookmarkFailed"))).toBe(
      true,
    ),
  );
});
