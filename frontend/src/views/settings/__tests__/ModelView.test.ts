import { afterEach, describe, expect, it, vi } from "vite-plus/test";
import { http, HttpResponse } from "msw";
import { nextTick } from "vue";
import ModelView from "../ModelView.vue";
import SelectMenu from "@/components/shared/SelectMenu.vue";
import { allModelsMock } from "@/mocks/data/models-data";
import { allModelFamiliesMock } from "@/mocks/data/model-families-data";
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
async function setup(withJson = false) {
  const family = {
    ...structuredClone(allModelFamiliesMock[0]),
    id: "family",
    name: "Test family",
    provider_types: ["openai", "openrouter"],
    parameters: {
      temperature: { type: "float", default: 1, min_value: 0, max_value: 2 },
      ...(withJson ? { format: { type: "json", default: { mode: "text" } } } : {}),
    },
  };
  const otherFamily = {
    ...family,
    id: "other-family",
    name: "Google family",
    provider_types: ["google"],
  };
  let row = {
    ...structuredClone(allModelsMock[0]),
    id: "model",
    display_name: "Test model",
    model_family_id: family.id,
    model_family: family,
    enabled: true,
    parameters: { temperature: 1 },
    routes: [
      {
        ...allModelsMock[0].routes[0],
        id: "r1",
        provider_id: "prov-openai",
        model_registry_id: "model",
        model_identifier: "native-model",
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
    http.get("/api/model-families", () =>
      HttpResponse.json({
        items: [family, otherFamily],
        meta: { page: 1, total: 2, has_more: false },
      }),
    ),
    http.get("/api/model-families/parameter-docs", () => HttpResponse.json({})),
    http.put("/api/models/model", async ({ request }) => {
      const body = (await request.json()) as object;
      writes.push(body);
      row = { ...row, ...body };
      return HttpResponse.json(row);
    }),
    http.post("/api/models/model/routes", async ({ request }) => {
      const body = (await request.json()) as (typeof row.routes)[number];
      writes.push(body);
      row = { ...row, routes: [...row.routes, { ...body, id: "r2", model_registry_id: "model" }] };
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
  return { ...host, writes, family, reads: () => reads };
}
describe("model settings screen", () => {
  it("loads identity and schema defaults, and avoids unnecessary saves", async () => {
    const { wrapper, writes } = await setup();
    expect(wrapper.text()).toContain("native-model");
    expect(wrapper.get<HTMLInputElement>("input[type=number]").element.value).toBe("1");
    await button(wrapper, t("common.save")).trigger("click");
    expect(useToastState().value.at(-1)?.type).toBe("info");
    expect(writes).toEqual([]);
  });

  it("saves only changed registry fields and reloads full family detail", async () => {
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

  it("shows registry details when the family list or active provider is unavailable", async () => {
    const model = structuredClone(allModelsMock[0]);
    const family = { ...allModelFamiliesMock[0], name: "Embedded family" };
    server.use(
      http.get("/api/models/sparse", () =>
        HttpResponse.json({
          ...model,
          id: "sparse",
          model_family_id: family.id,
          model_family: family,
          active_route_id: "disconnected-route",
          routes: model.routes.slice(0, 1),
          parameters: undefined,
        }),
      ),
      http.get("/api/model-families", () =>
        HttpResponse.json({ items: [], meta: { has_more: false } }),
      ),
      http.get("/api/providers", () => HttpResponse.json({ items: [] })),
      http.get("/api/model-families/parameter-docs", () => HttpResponse.json({})),
    );
    const { wrapper, router } = await mountView(ModelView, "/models/sparse", "/models/:id");
    await vi.waitFor(() => expect(wrapper.text()).toContain("Embedded family"));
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
    await pickOption(menus[1].get("button"), "OpenRouter");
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
    await pickOption(wrapper.findAllComponents(SelectMenu)[1].get("button"), "OpenRouter");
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

  it("family changes clear an incompatible pending route provider", async () => {
    const { wrapper } = await setup();
    const menus = wrapper.findAllComponents(SelectMenu);
    await pickOption(menus[1].get("button"), "OpenRouter");
    await wrapper
      .get('input[placeholder="e.g. deepseek/deepseek-v4-pro"]')
      .setValue("vendor/model");
    expect(button(wrapper, t("connections.model.addRoute")).element.disabled).toBe(false);
    await pickOption(menus[0].get("button"), "Google family");
    await nextTick();
    expect(button(wrapper, t("connections.model.addRoute")).element.disabled).toBe(true);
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
      http.get("/api/model-families", () =>
        HttpResponse.json({ items: [], meta: { page: 1, total: 0, has_more: false } }),
      ),
      http.get("/api/model-families/parameter-docs", () => HttpResponse.json({})),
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
