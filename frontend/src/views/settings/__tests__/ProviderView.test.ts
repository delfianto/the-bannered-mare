import { afterEach, describe, expect, it, vi } from "vite-plus/test";
import { flushPromises } from "@vue/test-utils";
import { http, HttpResponse } from "msw";
import ProviderView from "../ProviderView.vue";
import ModelForm from "@/components/connections/ModelForm.vue";
import { providers } from "@/mocks/data/providers";
import { allModelsMock } from "@/mocks/data/models-data";
import { server } from "@/mocks/server";
import { useToastState } from "@/composables/useToast";
import { mountView, button } from "@/test/views";
import { useConfirmState } from "@/composables/useConfirm";
import { deferred } from "@/test/helpers";
import i18n from "@/i18n";
const t = (k: string) => i18n.global.t(k);
afterEach(() => {
  useConfirmState().onCancel();
  useToastState().value = [];
});
async function setup(
  options: {
    local?: boolean;
    waitForModels?: boolean;
    override?: (models: { identifier: string; display_name: string; state: string }[]) => void;
  } = {},
) {
  let row = {
    ...structuredClone(
      providers.find((p) => p.provider_type === (options.local ? "ollama" : "openrouter"))!,
    ),
    id: "provider",
    name: "My router",
    enabled: true,
    allowed_models: ["already"],
    api_key_configured: true,
  };
  const writes: unknown[] = [];
  const models = [
    {
      identifier: "already",
      display_name: "Already saved",
      state: "not-loaded",
      size_bytes: null,
      quantization: null,
    },
    {
      identifier: "new",
      display_name: "New discovered",
      state: "not-loaded",
      size_bytes: 2 * 1024 ** 3,
      quantization: "Q4",
    },
  ];
  server.use(
    http.get("/api/providers/provider", () => HttpResponse.json(row)),
    http.get("/api/providers", () => HttpResponse.json({ items: [row] })),
    http.get("/api/providers/provider/models/available", () =>
      HttpResponse.json({ models, last_synced_at: null }),
    ),
    http.post("/api/providers/provider/models/sync", () =>
      HttpResponse.json({ models, last_synced_at: new Date().toISOString() }),
    ),
    http.put("/api/providers/provider", async ({ request }) => {
      const body = (await request.json()) as object;
      writes.push(body);
      row = { ...row, ...body };
      return HttpResponse.json(row);
    }),
    http.put("/api/providers/provider/models/filter", async ({ request }) => {
      const body = (await request.json()) as { allowed_models: string[] };
      row.allowed_models = body.allowed_models;
      return HttpResponse.json({ models });
    }),
    http.get("/api/models", () =>
      HttpResponse.json({
        items: [
          {
            ...allModelsMock[0],
            routes: [
              {
                ...allModelsMock[0].routes[0],
                provider_id: "provider",
                model_identifier: "already",
              },
            ],
          },
        ],
        meta: { has_more: false, total: 1 },
      }),
    ),
  );
  options.override?.(models);
  const host = await mountView(ProviderView, "/providers/provider", "/providers/:id");
  if (options.waitForModels !== false)
    await vi.waitFor(() => expect(host.wrapper.text()).toContain("New discovered"));
  return { ...host, writes };
}
describe("provider settings screen", () => {
  it("loads provider state and saves only changed fields, mapping a cleared URL to null", async () => {
    const { wrapper, writes } = await setup();
    await button(wrapper, t("common.save")).trigger("click");
    expect(writes).toEqual([]);
    expect(useToastState().value.at(-1)?.type).toBe("info");
    await wrapper
      .get('input[placeholder="' + t("connections.provider.namePlaceholder") + '"]')
      .setValue("Renamed router");
    await wrapper
      .get('input[placeholder="' + t("connections.provider.baseUrlPlaceholder") + '"]')
      .setValue("");
    await wrapper
      .get('input[aria-label="' + t("connections.provider.enabled") + '"]')
      .setValue(false);
    await button(wrapper, t("common.save")).trigger("click");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("success"));
    expect(writes[0]).toMatchObject({ name: "Renamed router", base_url: null, enabled: false });
  });

  it("syncs the catalog and removes an allow-list chip", async () => {
    const { wrapper } = await setup();
    await button(wrapper, t("connections.provider.syncNow")).trigger("click");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("success"));
    await wrapper
      .get('button[aria-label="' + t("connections.provider.removeFromFilter") + '"]')
      .trigger("click");
    await vi.waitFor(() => expect(wrapper.text()).toContain(t("connections.provider.noFilterSet")));
  });

  it("distinguishes already-persisted routes from discoverable models and opens a prefilled editor", async () => {
    const { wrapper } = await setup();
    let row = wrapper.findAll("li").find((li) => li.text().includes("Already saved"))!;
    await row.get("button").trigger("click");
    expect(row.text()).toContain(t("connections.provider.added"));
    row = wrapper.findAll("li").find((li) => li.text().includes("New discovered"))!;
    await row.get("button").trigger("click");
    await row
      .findAll("button")
      .find((b) => b.text() === t("connections.provider.addAsModel"))!
      .trigger("click");
    await vi.waitFor(() => expect(wrapper.findComponent(ModelForm).exists()).toBe(true));
    const form = wrapper.getComponent(ModelForm);
    expect(form.findAll<HTMLInputElement>("input[type=text]").map((i) => i.element.value)).toEqual([
      "New discovered",
      "new",
    ]);
  });

  it("keeps an older search response from replacing a newer filter result", async () => {
    const old = deferred<void>();
    const queries: string[] = [];
    const { wrapper } = await setup({
      override: () =>
        server.use(
          http.get("/api/providers/provider/models/search", async ({ request }) => {
            const query = new URL(request.url).searchParams.get("q")!;
            queries.push(query);
            if (query === "old") await old.promise;
            return HttpResponse.json({ models: [{ identifier: query, display_name: query }] });
          }),
        ),
    });
    const filter = wrapper.get(
      'input[placeholder="' + t("connections.provider.searchToFilter") + '"]',
    );
    await filter.setValue("old");
    await vi.waitFor(() => expect(queries).toEqual(["old"]));
    await filter.setValue("current");
    await vi.waitFor(() => expect(button(wrapper, "current").exists()).toBe(true));
    old.resolve();
    await flushPromises();
    expect(button(wrapper, "current").exists()).toBe(true);
    expect(wrapper.findAll("button").some((element) => element.text() === "old")).toBe(false);
    await button(wrapper, "current").trigger("click");
    await vi.waitFor(() => expect((filter.element as HTMLInputElement).value).toBe(""));
    expect(wrapper.text()).toContain("current");
    await button(wrapper, t("connections.provider.clearAll")).trigger("click");
    await vi.waitFor(() => expect(wrapper.text()).toContain(t("connections.provider.noFilterSet")));
  });

  it("recognizes registered routes on a later registry page", async () => {
    const pages: string[] = [];
    const { wrapper } = await setup({
      override: () =>
        server.use(
          http.get("/api/models", ({ request }) => {
            const url = new URL(request.url);
            const page = url.searchParams.get("page")!;
            pages.push(page);
            expect(url.searchParams.get("provider_id")).toBe("provider");
            const row = {
              ...allModelsMock[0],
              routes: [
                { ...allModelsMock[0].routes[0], provider_id: "provider", model_identifier: "new" },
              ],
            };
            return HttpResponse.json({
              items: page === "1" ? [] : [row],
              meta: { page: Number(page), has_more: page === "1" },
            });
          }),
        ),
    });
    const row = wrapper.findAll("li").find((li) => li.text().includes("New discovered"))!;
    await row.get("button").trigger("click");
    await vi.waitFor(() => expect(row.text()).toContain(t("connections.provider.added")));
    expect(pages).toEqual(["1", "2"]);
    expect(row.text()).not.toContain(t("connections.provider.addAsModel"));
  });

  it("loads and unloads a local model through the inventory, preserving status after failure", async () => {
    const gate = deferred<void>();
    const writes: unknown[] = [];
    let failUnload = true;
    const { wrapper } = await setup({
      local: true,
      override: (models) =>
        server.use(
          http.post("/api/providers/provider/models/load", async ({ request }) => {
            writes.push(await request.json());
            await gate.promise;
            models[1].state = "loaded";
            return HttpResponse.json({});
          }),
          http.post("/api/providers/provider/models/unload", async ({ request }) => {
            writes.push(await request.json());
            if (failUnload) return HttpResponse.json({}, { status: 503 });
            models[1].state = "not-loaded";
            return HttpResponse.json({});
          }),
        ),
    });
    const row = () => wrapper.findAll("li").find((li) => li.text().includes("New discovered"))!;
    const click = async (key: string, accept = true) => {
      await row().get("button").trigger("click");
      await button(row(), t(key)).trigger("click");
      if (accept) useConfirmState().onConfirm();
      else useConfirmState().onCancel();
    };

    await click("connections.provider.loadModel", false);
    expect(writes).toEqual([]);
    await click("connections.provider.loadModel");
    await vi.waitFor(() => expect(row().get("button").attributes("disabled")).toBeDefined());
    gate.resolve();
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("success"));
    expect(row().text()).toContain(t("connections.provider.loaded"));
    await click("connections.provider.unloadModel");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("error"));
    expect(row().text()).toContain(t("connections.provider.loaded"));
    failUnload = false;
    await click("connections.provider.unloadModel");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("success"));
    expect(row().text()).toContain(t("connections.provider.notLoaded"));
    expect(writes).toEqual(Array(3).fill({ model_identifier: "new" }));
  });

  it("shows discovery failure, then explains the empty catalog after syncing", async () => {
    const { wrapper } = await setup({
      waitForModels: false,
      override: () =>
        server.use(
          http.get("/api/providers/provider/models/available", () =>
            HttpResponse.json({}, { status: 503 }),
          ),
          http.post("/api/providers/provider/models/sync", () =>
            HttpResponse.json({ models: [], last_synced_at: null }),
          ),
        ),
    });
    await vi.waitFor(() => expect(wrapper.text()).toContain("Failed to load available models"));
    await button(wrapper, t("connections.provider.syncNow")).trigger("click");
    await vi.waitFor(() =>
      expect(wrapper.text()).toContain(t("connections.provider.noModelsMatchFilter")),
    );
  });

  it("save failures show feedback and preserve the unsaved name", async () => {
    const { wrapper } = await setup();
    server.use(
      http.put("/api/providers/provider", () =>
        HttpResponse.json({ detail: "Rejected" }, { status: 422 }),
      ),
    );
    await wrapper
      .get('input[placeholder="' + t("connections.provider.namePlaceholder") + '"]')
      .setValue("Unsaved provider");
    await button(wrapper, t("common.save")).trigger("click");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("error"));
    expect(
      wrapper.get<HTMLInputElement>(
        'input[placeholder="' + t("connections.provider.namePlaceholder") + '"]',
      ).element.value,
    ).toBe("Unsaved provider");
  });

  it("deletes an unused provider and surfaces 409 conflict details when routed", async () => {
    let failDelete = true;
    const { wrapper, router } = await setup({
      override: () =>
        server.use(
          http.delete("/api/providers/provider", () =>
            failDelete
              ? HttpResponse.json({ detail: "Still referenced by 1 route" }, { status: 409 })
              : new HttpResponse(null, { status: 204 }),
          ),
        ),
    });

    await button(wrapper, t("common.delete")).trigger("click");
    const confirmModal = wrapper.findComponent({ name: "ConfirmModal" });
    confirmModal.vm.$emit("confirm");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("error"));
    expect(useToastState().value.at(-1)?.description).toContain("Still referenced by 1 route");

    failDelete = false;
    await button(wrapper, t("common.delete")).trigger("click");
    confirmModal.vm.$emit("confirm");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("success"));
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe("/connections"));
  });

  it("displays capability badges and a separate image key status when configured", async () => {
    const arliai = structuredClone(providers.find((p) => p.provider_type === "arliai")!);
    server.use(
      http.get("/api/providers/arliai", () => HttpResponse.json({ ...arliai, id: "arliai" })),
      http.get("/api/providers/arliai/models/available", () =>
        HttpResponse.json({ models: [], last_synced_at: null }),
      ),
      http.get("/api/models", () =>
        HttpResponse.json({ items: [], meta: { has_more: false, total: 0 } }),
      ),
    );
    const { wrapper } = await mountView(ProviderView, "/providers/arliai", "/providers/:id");
    await vi.waitFor(() => expect(wrapper.text()).toContain("ARLI_IMG_API_KEY"));
    expect(wrapper.text()).toContain("ARLI_TXT_API_KEY");
    expect(wrapper.text()).toContain(t("connections.provider.capabilities.image"));
    expect(wrapper.text()).toContain(t("connections.provider.capabilities.text"));
  });
});
