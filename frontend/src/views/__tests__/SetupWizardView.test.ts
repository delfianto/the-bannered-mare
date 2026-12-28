import { afterEach, describe, expect, it, vi } from "vite-plus/test";
import { http, HttpResponse } from "msw";
import SetupWizardView from "../SetupWizardView.vue";
import ProfileForm from "@/components/profiles/ProfileForm.vue";
import SelectMenu from "@/components/shared/SelectMenu.vue";
import { profiles } from "@/mocks/data/profiles";
import { personas } from "@/mocks/data/personas";
import { providers } from "@/mocks/data/providers";
import { allModelsMock } from "@/mocks/data/models-data";
import { allModelFamiliesMock } from "@/mocks/data/model-families-data";
import { server } from "@/mocks/server";
import { useToastState } from "@/composables/useToast";
import { mountView, button, pickOption } from "@/test/views";
import i18n from "@/i18n";
const t = (k: string) => i18n.global.t(k);
afterEach(() => {
  useToastState().value = [];
  vi.restoreAllMocks();
});
async function setup(unfinished = false, noPersona = false, openProfileStep = true) {
  const local = { ...providers.find((p) => p.provider_type === "ollama")! };
  const cloud = { ...providers[0], enabled: true, api_key_configured: true };
  const model = {
    ...allModelsMock[0],
    id: "usable",
    display_name: "Usable model",
    enabled: true,
    provider_enabled: true,
  };
  const writes: unknown[] = [];
  server.use(
    http.get("/api/providers", () => HttpResponse.json({ items: [local, cloud] })),
    http.get("/api/providers/:id/models/available", () =>
      HttpResponse.json({
        models: [{ identifier: "local", display_name: "Local" }],
        last_synced_at: null,
      }),
    ),
    http.get("/api/models", () =>
      HttpResponse.json({ items: [model], meta: { page: 1, total: 1, has_more: false } }),
    ),
    http.get("/api/model-families/:id", () => HttpResponse.json(allModelFamiliesMock[0])),
    http.get("/api/profiles/", () =>
      HttpResponse.json({
        items: unfinished ? [{ ...profiles[0], name: "Unfinished", model_id: null }] : [],
      }),
    ),
    http.get("/api/prompt-templates/", () => HttpResponse.json({ items: [] })),
    http.get("/api/presets/", () => HttpResponse.json({ items: [] })),
    http.get("/api/personas/", () => HttpResponse.json({ items: noPersona ? [] : [personas[0]] })),
    http.post("/api/profiles/", async ({ request }) => {
      const body = await request.json();
      writes.push(body);
      return HttpResponse.json({ ...profiles[0], ...(body as object) });
    }),
    http.put("/api/profiles/:id", async ({ request }) => {
      const body = await request.json();
      writes.push(body);
      return HttpResponse.json({ ...profiles[0], ...(body as object) });
    }),
  );
  const host = await mountView(SetupWizardView, "/setup");
  await vi.waitFor(() => expect(host.wrapper.text()).toContain("1 models found"));
  if (openProfileStep) await button(host.wrapper, t("setup.next")).trigger("click");
  return { ...host, writes, model };
}

describe("first-run setup journey", () => {
  it.each([false, true])("can leave setup for Loadouts (profile step: %s)", async (profileStep) => {
    const { wrapper, router } = await setup(false, false, profileStep);
    await button(wrapper, t("setup.doManually")).trigger("click");
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe("/loadouts"));
  });

  it("reports local provider failure and missing cloud credentials independently", async () => {
    const local = providers.find((provider) => provider.provider_type === "ollama")!;
    server.use(
      http.get("/api/providers", () =>
        HttpResponse.json({
          items: [
            local,
            {
              ...providers[0],
              enabled: true,
              api_key_configured: false,
              env_var_name: "LOCAL_TEST_KEY",
            },
          ],
        }),
      ),
      http.get("/api/providers/:id/models/available", () => HttpResponse.json({}, { status: 503 })),
    );
    const { wrapper } = await mountView(SetupWizardView, "/setup");
    await vi.waitFor(() => expect(wrapper.text()).toContain(t("setup.notReachable")));
    expect(wrapper.text()).toContain("LOCAL_TEST_KEY");
    expect(button(wrapper, t("setup.next")).element.disabled).toBe(false);
  });

  it("creates a manual profile with a model and completes navigation home", async () => {
    const { wrapper, writes, router } = await setup();
    await wrapper
      .findAll("button")
      .find((b) => b.text().includes(t("setup.createManually")))!
      .trigger("click");
    const form = wrapper.getComponent(ProfileForm);
    await form.get("input[type=text]").setValue("My first tale");
    await pickOption(form.findAllComponents(SelectMenu)[3].get("button"), "Usable model");
    await button(form, t("profiles.form.create")).trigger("click");
    await vi.waitFor(() => expect(wrapper.text()).toContain(t("setup.allSet")));
    expect(writes[0]).toMatchObject({
      name: "My first tale",
      model_id: "usable",
      is_default: true,
    });
    await button(wrapper, t("common.done")).trigger("click");
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe("/"));
  });

  it("rejects manual profiles without a model and keeps the draft editable", async () => {
    const { wrapper, writes } = await setup();
    await wrapper
      .findAll("button")
      .find((b) => b.text().includes(t("setup.createManually")))!
      .trigger("click");
    const form = wrapper.getComponent(ProfileForm);
    await form.get("input[type=text]").setValue("Incomplete");
    await button(form, t("profiles.form.create")).trigger("click");
    expect(writes).toEqual([]);
    expect(useToastState().value.at(-1)?.title).toBe(t("setup.toast.pickModel"));
    expect(wrapper.findComponent(ProfileForm).exists()).toBe(true);
  });

  it("keeps the import open after an invalid file and uses the imported profile ID on retry", async () => {
    const { wrapper, writes } = await setup();
    const uploads: string[] = [];
    server.use(
      http.post("/api/presets/import", async ({ request }) => {
        const file = (await request.formData()).get("file") as File;
        uploads.push(file.name);
        if (file.name === "invalid.json") {
          return HttpResponse.json({ detail: "Invalid preset" }, { status: 422 });
        }
        return HttpResponse.json({
          template_id: "template-from-upload",
          template_name: "Uploaded template",
          profile_id: "profile-from-upload",
        });
      }),
      http.put("/api/profiles/profile-from-upload", async ({ request }) => {
        const body = (await request.json()) as object;
        writes.push(body);
        return HttpResponse.json({ ...profiles[0], ...body, id: "profile-from-upload" });
      }),
    );
    await wrapper
      .findAll("button")
      .find((element) => element.text().includes(t("setup.importPreset")))!
      .trigger("click");
    const picker = wrapper.get('input[type="file"]');
    const upload = async (name: string) => {
      Object.defineProperty(picker.element, "files", {
        configurable: true,
        value: [new File(["{}"], name, { type: "application/json" })],
      });
      await picker.trigger("change");
    };
    await upload("invalid.json");
    await vi.waitFor(() => expect(wrapper.text()).toContain(t("presetImport.failed")));
    await upload("preset.json");
    await vi.waitFor(() => expect(wrapper.text()).toContain(t("setup.attachModel")));
    expect(wrapper.text()).toContain(t("setup.importedProfileFallback"));
    await pickOption(button(wrapper, t("setup.selectModel")), "Usable model");
    await button(wrapper, t("setup.finish")).trigger("click");
    await vi.waitFor(() => expect(wrapper.text()).toContain(t("setup.allSet")));
    expect(uploads).toEqual(["invalid.json", "preset.json"]);
    expect(writes).toEqual([{ model_id: "usable", persona_id: null, is_default: true }]);
  });

  it("resumes an unfinished import and requires a model before finalizing it", async () => {
    const { wrapper, writes } = await setup(true);
    await button(wrapper, t("setup.finishSetup")).trigger("click");
    await button(wrapper, t("setup.finish")).trigger("click");
    expect(writes).toEqual([]);
    await pickOption(button(wrapper, t("setup.selectModel")), "Usable model");
    await button(wrapper, t("setup.finish")).trigger("click");
    await vi.waitFor(() => expect(wrapper.text()).toContain(t("setup.allSet")));
    expect(writes[0]).toEqual({ model_id: "usable", persona_id: null, is_default: true });
  });

  it("failed completion keeps the profile picker available for retry", async () => {
    const { wrapper } = await setup(true);
    server.use(
      http.put("/api/profiles/:id", () =>
        HttpResponse.json({ detail: "Offline" }, { status: 503 }),
      ),
    );
    await button(wrapper, t("setup.finishSetup")).trigger("click");
    await pickOption(button(wrapper, t("setup.selectModel")), "Usable model");
    await button(wrapper, t("setup.finish")).trigger("click");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("error"));
    expect(button(wrapper, t("setup.finish")).element.disabled).toBe(false);
    expect(wrapper.text()).not.toContain(t("setup.allSet"));
  });

  it("creates an optional persona inline before building a manual profile", async () => {
    const { wrapper } = await setup(false, true);
    server.use(
      http.post("/api/personas/", async ({ request }) => {
        const body = await request.formData();
        expect(body.get("name")).toBe("Traveler");
        return HttpResponse.json({ ...personas[0], id: "new-persona", name: "Traveler" });
      }),
    );
    await wrapper
      .findAll("button")
      .find((b) => b.text().includes(t("setup.createManually")))!
      .trigger("click");
    await wrapper
      .get('input[placeholder="' + t("setup.personaNamePlaceholder") + '"]')
      .setValue(" Traveler ");
    await button(wrapper, t("setup.create")).trigger("click");
    await vi.waitFor(() =>
      expect(
        wrapper.find('input[placeholder="' + t("setup.personaNamePlaceholder") + '"]').exists(),
      ).toBe(false),
    );
    expect(useToastState().value.at(-1)?.type).toBe("success");
  });

  it("handles inline persona errors, manual create failure, and backing out of finishing an unfinished profile", async () => {
    const { wrapper } = await setup(true, true);
    expect(wrapper.text()).toContain(t("setup.unfinishedProfile"));
    server.use(
      http.post("/api/personas/", () =>
        HttpResponse.json({ detail: "Bad persona" }, { status: 500 }),
      ),
      http.post("/api/profiles/", () =>
        HttpResponse.json({ detail: "Save failed" }, { status: 500 }),
      ),
    );
    await button(wrapper, t("setup.finishSetup")).trigger("click");
    await wrapper
      .get(`input[placeholder="${t("setup.personaNamePlaceholder")}"]`)
      .setValue("Failing Persona");
    await button(wrapper, t("setup.create")).trigger("click");
    await vi.waitFor(() =>
      expect(useToastState().value.at(-1)?.title).toBe(t("setup.toast.personaFailed")),
    );
    await button(wrapper, t("common.back")).trigger("click");
    await wrapper
      .findAll("button")
      .find((b) => b.text().includes(t("setup.createManually")))!
      .trigger("click");
    const form = wrapper.getComponent(ProfileForm);
    await form.get("input[type=text]").setValue("Will Fail");
    await pickOption(form.findAllComponents(SelectMenu)[3].get("button"), "Usable model");
    await button(form, t("profiles.form.create")).trigger("click");
    await vi.waitFor(() =>
      expect(useToastState().value.at(-1)?.title).toBe(t("setup.toast.profileFailed")),
    );
    expect(wrapper.findComponent(ProfileForm).exists()).toBe(true);
  });
});
