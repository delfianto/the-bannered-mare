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
