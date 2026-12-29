import { afterEach, describe, expect, it, vi } from "vite-plus/test";
import { http, HttpResponse } from "msw";
import ModelView from "../ModelView.vue";
import SelectMenu from "@/components/shared/SelectMenu.vue";
import { allModelsMock } from "@/mocks/data/models-data";
import { providers } from "@/mocks/data/providers";
import { useToastState } from "@/composables/useToast";
import { server } from "@/mocks/server";
import { mountView, button, pickOption } from "@/test/views";
import i18n from "@/i18n";

const t = (k: string) => i18n.global.t(k);

afterEach(() => {
  useToastState().value = [];
  vi.restoreAllMocks();
});

function makeCapabilities(withJson = false) {
  return {
    archetype: "openai/chat",
    name: "Test profile",
    vendor: "openai",
    reasoning_mode: "adaptive",
    context_window: 128000,
    max_output_tokens: 16384,
    unsupported_parameters: [],
    supports_vision: true,
    supports_function_calling: true,
    supports_prompt_caching: false,
    metadata_source: "live-api",
    parameters: {
      temperature: { type: "float", default: 1, min_value: 0, max_value: 2 },
      ...(withJson ? { format: { type: "json", default: { mode: "text" } } } : {}),
    },
  };
}

async function setup(withJson = false) {
  const capabilities = makeCapabilities(withJson);
  let row = {
    ...structuredClone(allModelsMock[0]),
    id: "model",
    display_name: "Test model",
    original_identifier: "native-model",
    enabled: true,
    parameters: { temperature: 1 },
    resolved_capabilities: capabilities,
    routes: [
      {
        ...allModelsMock[0].routes[0],
        id: "r1",
        provider_id: "prov-openai",
        model_registry_id: "model",
        model_identifier: "native-model",
        upstream_available: true,
      },
    ],
    active_route_id: "r1",
  };
  const writes: unknown[] = [];
  let reads = 0;
  server.use(
    http.get("/api/models/model", () => {
      reads++;
      return HttpResponse.json(row);
    }),
    http.get("/api/providers", () => HttpResponse.json({ items: providers })),
    http.get("/api/models/parameter-docs", () => HttpResponse.json({})),
    http.put("/api/models/model", async ({ request }) => {
      const body = (await request.json()) as object;
      writes.push(body);
      row = { ...row, ...body };
      return HttpResponse.json(row);
    }),
    http.post("/api/models/model/routes", async ({ request }) => {
      const body = (await request.json()) as (typeof row.routes)[number];
      writes.push(body);
      row = {
        ...row,
        routes: [
          ...row.routes,
          { ...body, id: "r2", model_registry_id: "model", upstream_available: true },
        ],
      };
      return HttpResponse.json(row);
    }),
    http.put("/api/models/model/active-route", async ({ request }) => {
      const body = (await request.json()) as { route_id: string };
      row = { ...row, active_route_id: body.route_id };
      return HttpResponse.json(row);
    }),
    http.delete("/api/models/model/routes/:route", ({ params }) => {
      row = { ...row, routes: row.routes.filter((r) => r.id !== params.route) };
      return HttpResponse.json(row);
    }),
    http.delete("/api/models/model", () => new HttpResponse(null, { status: 204 })),
  );
  const host = await mountView(ModelView, "/models/model", "/models/:id");
  await vi.waitFor(() => expect(host.wrapper.find("input[readonly]").exists()).toBe(true));
  return { ...host, writes, reads: () => reads };
}

describe("model settings screen", () => {
  it("loads identity, resolved capabilities, and schema defaults, and avoids unnecessary saves", async () => {
    const { wrapper, writes } = await setup();
    expect(wrapper.text()).toContain("native-model");
    expect(wrapper.text()).toContain("Test profile");
    expect(wrapper.text()).toContain("live-api");
    expect(wrapper.text()).toContain("128,000");
    expect(wrapper.text()).toContain("16,384");
    expect(wrapper.text()).toContain("adaptive");
    expect(wrapper.text()).toContain("Yes");
    expect(wrapper.get<HTMLInputElement>("input[type=number]").element.value).toBe("1");
    await button(wrapper, t("common.save")).trigger("click");
    expect(useToastState().value.at(-1)?.type).toBe("info");
    expect(writes).toEqual([]);
  });

  it("saves only changed registry fields and reloads full model detail", async () => {
    const { wrapper, writes, reads } = await setup();
    await wrapper.get("input[type=text]:not([readonly])").setValue("Renamed");
    await wrapper.get('input[aria-label="Enabled"]').setValue(false);
    await wrapper.get("input[type=number]").setValue("0.6");
    await button(wrapper, t("common.save")).trigger("click");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("success"));
    expect(writes[0]).toEqual({
      display_name: "Renamed",
      enabled: false,
      parameters: { temperature: 0.6 },
    });
    expect(reads()).toBe(2);
  });

  it("shows registry details when the active provider is unavailable", async () => {
    const model = structuredClone(allModelsMock[0]);
    server.use(
      http.get("/api/models/sparse", () =>
        HttpResponse.json({
          ...model,
          id: "sparse",
          active_route_id: "disconnected-route",
          routes: [{ ...model.routes[0], upstream_available: false }],
          parameters: undefined,
          resolved_capabilities: {
            ...makeCapabilities(),
            name: "Fallback profile",
          },
        }),
      ),
      http.get("/api/providers", () => HttpResponse.json({ items: [] })),
      http.get("/api/models/parameter-docs", () => HttpResponse.json({})),
    );
    const { wrapper, router } = await mountView(ModelView, "/models/sparse", "/models/:id");
    await vi.waitFor(() => expect(wrapper.text()).toContain("Fallback profile"));
    expect(wrapper.text()).toContain("Unavailable upstream");
    expect(wrapper.text()).toContain("—");
    await wrapper
      .get(`button[aria-label="${t("connections.model.backToModels")}"]`)
      .trigger("click");
    await vi.waitFor(() => expect(router.currentRoute.value.query.tab).toBe("models"));
  });

  it("adding a provider route trims its identifier, allows activation and removal", async () => {
    const { wrapper, writes } = await setup();
    await wrapper.get("input[type=text]:not([readonly])").setValue("Draft name");
    await wrapper.get("input[type=number]").setValue("0.6");
    const menus = wrapper.findAllComponents(SelectMenu);
    await pickOption(menus[0].get("button"), "OpenRouter");
    await wrapper
      .get('input[placeholder="e.g. deepseek/deepseek-v4-pro"]')
      .setValue(" vendor/model ");
    await button(wrapper, t("connections.model.addRoute")).trigger("click");
    await vi.waitFor(() => expect(wrapper.findAll("input[type=radio]")).toHaveLength(2));
    expect(writes[0]).toEqual({
      provider_id: "prov-openrouter",
      model_identifier: "vendor/model",
      enabled: true,
    });
    await wrapper.findAll("input[type=radio]")[1].setValue();
    await vi.waitFor(() =>
      expect(wrapper.findAll<HTMLInputElement>("input[type=radio]")[1].element.checked).toBe(true),
    );
    await vi.waitFor(() =>
      expect(
        wrapper.findAll<HTMLButtonElement>(
          'button[aria-label="' + t("connections.model.removeRoute") + '"]',
        )[1].element.disabled,
      ).toBe(false),
    );
    await wrapper
      .findAll('button[aria-label="' + t("connections.model.removeRoute") + '"]')[1]
      .trigger("click");
    await vi.waitFor(() => expect(wrapper.findAll("input[type=radio]")).toHaveLength(1));
    expect(wrapper.get<HTMLInputElement>("input[type=text]:not([readonly])").element.value).toBe(
      "Draft name",
    );
    expect(wrapper.get<HTMLInputElement>("input[type=number]").element.value).toBe("0.6");
    expect(
      wrapper.get<HTMLButtonElement>(
        'button[aria-label="' + t("connections.model.removeRoute") + '"]',
      ).element.disabled,
    ).toBe(true);
  });

  it("surfaces rejected route mutations and keeps the model and route drafts editable", async () => {
    const { wrapper } = await setup();
    const draft = wrapper.get<HTMLInputElement>("input[type=text]:not([readonly])");
    await draft.setValue("Unsaved model");
    await pickOption(wrapper.findAllComponents(SelectMenu)[0].get("button"), "OpenRouter");
    const identifier = wrapper.get<HTMLInputElement>(
      'input[placeholder="e.g. deepseek/deepseek-v4-pro"]',
    );
    await identifier.setValue("vendor/model");
    server.use(
      http.post(
        "/api/models/model/routes",
        () => HttpResponse.json({ detail: "Already registered" }, { status: 409 }),
        { once: true },
      ),
      http.put("/api/models/model/active-route", () =>
        HttpResponse.json({ detail: "Unavailable" }, { status: 409 }),
      ),
      http.delete("/api/models/model/routes/:route", () =>
        HttpResponse.json({ detail: "In use" }, { status: 409 }),
      ),
    );
    await button(wrapper, t("connections.model.addRoute")).trigger("click");
    await vi.waitFor(() =>
      expect(useToastState().value.at(-1)?.title).toBe(t("connections.model.toast.routeAddFailed")),
    );
    expect(identifier.element.value).toBe("vendor/model");

    await button(wrapper, t("connections.model.addRoute")).trigger("click");
    await vi.waitFor(() => expect(wrapper.findAll("input[type=radio]")).toHaveLength(2));
    const radios = wrapper.findAll("input[type=radio]");
    await radios[1].setValue();
    await vi.waitFor(() =>
      expect(useToastState().value.at(-1)?.title).toBe(
        t("connections.model.toast.activeRouteFailed"),
      ),
    );

    await wrapper
      .findAll('button[aria-label="' + t("connections.model.removeRoute") + '"]')[1]
      .trigger("click");
    await vi.waitFor(() =>
      expect(useToastState().value.at(-1)?.title).toBe(
        t("connections.model.toast.routeRemoveFailed"),
      ),
    );
    expect(wrapper.findAll("input[type=radio]")).toHaveLength(2);
    expect(draft.element.value).toBe("Unsaved model");
  });

  it("blocks saving invalid JSON until the parameter draft is corrected", async () => {
    const { wrapper, writes } = await setup(true);
    const field = wrapper.get('textarea[aria-label="format"]');
    await field.setValue('{"mode":');
    expect(button(wrapper, t("common.save")).element.disabled).toBe(true);
    expect(writes).toEqual([]);
    await field.setValue('{"mode":"custom"}');
    expect(button(wrapper, t("common.save")).element.disabled).toBe(false);
    await button(wrapper, t("common.save")).trigger("click");
    await vi.waitFor(() =>
      expect(writes[0]).toMatchObject({ parameters: { format: { mode: "custom" } } }),
    );
  });

  it("rejected saves keep the user's draft and surface an error toast", async () => {
    const { wrapper } = await setup();
    server.use(
      http.put("/api/models/model", () =>
        HttpResponse.json({ detail: "Rejected" }, { status: 422 }),
      ),
    );
    await wrapper.get("input[type=text]:not([readonly])").setValue("Unsaved draft");
    await button(wrapper, t("common.save")).trigger("click");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("error"));
    expect(wrapper.get<HTMLInputElement>("input[type=text]:not([readonly])").element.value).toBe(
      "Unsaved draft",
    );
  });

  it("two-click deletion navigates back to the models tab", async () => {
    const { wrapper, router } = await setup();
    await button(wrapper, t("common.delete")).trigger("click");
    expect(router.currentRoute.value.path).toBe("/models/model");
    await button(wrapper, t("common.deleteConfirm")).trigger("click");
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe("/connections"));
    expect(router.currentRoute.value.query.tab).toBe("models");
  });

  it("shows error state on load failure and surfaces delete failures", async () => {
    server.use(
      http.get("/api/models/missing", () =>
        HttpResponse.json({ detail: "Model missing" }, { status: 404 }),
      ),
      http.get("/api/providers", () => HttpResponse.json({ items: providers })),
      http.get("/api/models/parameter-docs", () => HttpResponse.json({})),
    );
    const missing = await mountView(ModelView, "/models/missing", "/models/:id");
    await vi.waitFor(() => expect(missing.wrapper.text()).toContain("Model missing"));
    await button(missing.wrapper, t("common.goBack")).trigger("click");

    const { wrapper } = await setup();
    server.use(
      http.delete("/api/models/model", () =>
        HttpResponse.json({ detail: "In use" }, { status: 409 }),
      ),
    );
    await button(wrapper, t("common.delete")).trigger("click");
    await button(wrapper, t("common.deleteConfirm")).trigger("click");
    await vi.waitFor(() =>
      expect(useToastState().value.at(-1)?.title).toBe(t("connections.model.toast.deleteFailed")),
    );
  });

  it("ignores clicking the already active route and renders provider identifier format", async () => {
    const { wrapper } = await setup();
    const activeProvider = providers.find((p) => p.id === "prov-openai");
    if (activeProvider?.identifier_style) {
      expect(wrapper.text()).toContain(activeProvider.identifier_style);
    }
    const radio = wrapper.get("input[type=radio]");
    await radio.trigger("change");
    expect(useToastState().value).toEqual([]);
  });
});
