import { describe, expect, it } from "vite-plus/test";
import { nextTick, ref } from "vue";
import { http, HttpResponse } from "msw";
import { flushPromises } from "@vue/test-utils";
import { useChapters } from "@/composables/useChapters";
import { server } from "@/mocks/server";
import { deferred, mountComposable } from "@/test/helpers";

describe("useChapters", () => {
  it("ignores stale chapter loads when switching chats and clears on empty id", async () => {
    const chatId = ref("chat-1");
    const firstGate = deferred<void>();
    server.use(
      http.get("/api/chats/:id/chapters", async ({ params }) => {
        if (params.id === "chat-1") {
          await firstGate.promise;
          return HttpResponse.json([
            { id: "m-old", created_at: "2026-01-01T00:00:00Z", chapter_title: "Old" },
          ]);
        }
        return HttpResponse.json([
          { id: "m-new", created_at: "2026-01-02T00:00:00Z", chapter_title: "New" },
        ]);
      }),
    );
    const { api } = mountComposable(() => useChapters(() => chatId.value));
    chatId.value = "chat-2";
    await flushPromises();
    expect(api.chapters.value.map((c) => c.chapter_title)).toEqual(["New"]);

    firstGate.resolve();
    await flushPromises();
    expect(api.chapters.value.map((c) => c.chapter_title)).toEqual(["New"]);

    chatId.value = "";
    await nextTick();
    expect(api.chapters.value).toEqual([]);
    expect(api.error.value).toBe(false);
  });

  it("sets error on network failure and ignores saves settling after a chat switch", async () => {
    const chatId = ref("chat-1");
    const saveGate = deferred<void>();
    server.use(
      http.get("/api/chats/:id/chapters", ({ params }) =>
        params.id === "broken"
          ? HttpResponse.error()
          : HttpResponse.json([
              { id: "b", created_at: "2026-01-02T00:00:00Z", chapter_title: "Second" },
            ]),
      ),
      http.put("/api/chats/:id/messages/:messageId/chapter", async () => {
        await saveGate.promise;
        return HttpResponse.json({
          id: "a",
          created_at: "2026-01-01T00:00:00Z",
          chapter_title: "First",
        });
      }),
    );
    const { api } = mountComposable(() => useChapters(() => chatId.value));
    await flushPromises();

    const pending = api.save("a", { chapter_title: "First" });
    chatId.value = "broken";
    await flushPromises();
    expect(api.error.value).toBe(true);

    saveGate.resolve();
    expect(await pending).toBe(false);
    expect(api.saving.value).toBe(false);
    expect(api.chapters.value).toEqual([]);
  });

  it("sorts saved chapters chronologically and ties by id", async () => {
    const chatId = ref("chat-1");
    server.use(
      http.get("/api/chats/:id/chapters", () =>
        HttpResponse.json([
          { id: "b", created_at: "2026-01-01T00:00:00Z", chapter_title: "B" },
          { id: "c", created_at: "2026-01-02T00:00:00Z", chapter_title: "C" },
        ]),
      ),
      http.put("/api/chats/:id/messages/:messageId/chapter", async ({ params, request }) => {
        const body = (await request.json()) as { chapter_title: string | null };
        return HttpResponse.json({
          id: params.messageId,
          created_at: "2026-01-01T00:00:00Z",
          chapter_title: body.chapter_title,
        });
      }),
    );
    const { api } = mountComposable(() => useChapters(() => chatId.value));
    await flushPromises();
    expect(await api.save("a", { chapter_title: "A" })).toBe(true);
    expect(api.chapters.value.map((c) => c.id)).toEqual(["a", "b", "c"]);
  });
});
