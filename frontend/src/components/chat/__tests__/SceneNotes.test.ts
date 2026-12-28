import { expect, it, vi } from "vite-plus/test";
import { mount } from "@vue/test-utils";
import { http, HttpResponse } from "msw";
import SceneNotes from "../SceneNotes.vue";
import { installAppApi } from "@/test/appApi";
import { server } from "@/mocks/server";

it("renders the persona and current tale's memories without leaking another tale", async () => {
  installAppApi();
  const memory = {
    id: "fact",
    name: "The key",
    content: "It was under the stair.",
    chat_id: "current",
  };
  server.use(
    http.get("/api/data-bank/", () =>
      HttpResponse.json({
        items: [memory, { ...memory, id: "other", name: "Different tale", chat_id: "other" }],
      }),
    ),
    http.get("/api/lorebooks", () =>
      HttpResponse.json({
        items: [{ id: "lore", name: "The Archive", description: "The old library is closed." }],
      }),
    ),
  );
  const wrapper = mount(SceneNotes, {
    props: {
      chatId: "current",
      characterId: "character",
      characterName: "Nerys",
      personaName: "Traveler",
      bookmarks: [],
    },
  });
  await vi.waitFor(() => expect(wrapper.text()).toContain("The key"));
  expect(wrapper.text()).not.toContain("Different tale");
  expect(wrapper.text()).toContain("Traveler");
  await vi.waitFor(() => expect(wrapper.text()).toContain("The old library is closed."));
  await wrapper.get('routerlink[to="/memory"]').trigger("click");
  expect(wrapper.emitted("navigate")).toHaveLength(1);
});

it("keeps the notes drawer usable if reference requests fail", async () => {
  installAppApi();
  server.use(
    http.get("/api/data-bank/", () =>
      HttpResponse.json({ detail: "Unavailable" }, { status: 503 }),
    ),
    http.get("/api/lorebooks", () => HttpResponse.json({ detail: "Unavailable" }, { status: 503 })),
  );
  const wrapper = mount(SceneNotes, {
    props: { chatId: "current", characterId: "character", characterName: "Nerys", bookmarks: [] },
  });
  await vi.waitFor(() => expect(wrapper.findAll('[role="alert"]')).toHaveLength(2));
  expect(wrapper.text()).toContain("Nerys");
});

it("loads lore entries on demand and retries an unavailable book when reopened", async () => {
  const { db } = installAppApi();
  const book = db.lorebooks[0];
  let attempts = 0;
  server.use(
    http.get(`/api/lorebooks/${book.id}`, () => {
      attempts++;
      return attempts === 1
        ? HttpResponse.json({ detail: "Unavailable" }, { status: 503 })
        : HttpResponse.json(book);
    }),
  );
  const wrapper = mount(SceneNotes, {
    props: {
      chatId: db.chats[0].id,
      characterId: db.characters[0].id,
      characterName: "Aranwen",
      bookmarks: [],
    },
  });
  await vi.waitFor(() => expect(wrapper.text()).toContain(book.name));
  const details = wrapper.findAll("details").find((item) => item.text().includes(book.name))!;
  expect(attempts).toBe(0);
  const toggle = async (open: boolean) => {
    (details.element as HTMLDetailsElement).open = open;
    await details.trigger("toggle");
  };
  await toggle(true);
  await vi.waitFor(() => expect(details.find('[role="alert"]').exists()).toBe(true));
  await toggle(false);
  await toggle(true);
  await vi.waitFor(() => expect(details.text()).toContain(book.entries[0].name));
  await toggle(false);
  await toggle(true);
  expect(attempts).toBe(2);
});
