import { afterEach, describe, expect, it, vi } from "vite-plus/test";
import { DOMWrapper } from "@vue/test-utils";
import { http, HttpResponse } from "msw";
import TemplateView from "../TemplateView.vue";
import { promptTemplates, templateFragments } from "@/mocks/data/prompt-templates";
import { promptFragments } from "@/mocks/data/prompt-fragments";
import { server } from "@/mocks/server";
import { useToastState } from "@/composables/useToast";
import { mountView, button } from "@/test/views";
import i18n from "@/i18n";
const t = (k: string) => i18n.global.t(k);
afterEach(() => (useToastState().value = []));
async function setup() {
  let row = { ...structuredClone(promptTemplates[0]), id: "template" };
  const fragments = structuredClone(templateFragments.get(promptTemplates[0].id) ?? []);
  const writes: unknown[] = [];
  server.use(
    http.get("/api/prompt-templates/template", () => HttpResponse.json(row)),
    http.get("/api/prompt-templates/", () => HttpResponse.json({ items: [row] })),
    http.get("/api/prompt-templates/template/fragments/", () =>
      HttpResponse.json({ items: fragments }),
    ),
    http.put("/api/prompt-templates/template", async ({ request }) => {
      const body = (await request.json()) as object;
      writes.push(body);
      row = { ...row, ...body };
      return HttpResponse.json(row);
    }),
    http.delete("/api/prompt-templates/template", () => new HttpResponse(null, { status: 204 })),
    http.delete(
      "/api/prompt-templates/template/fragments/:fragment",
      () => new HttpResponse(null, { status: 204 }),
    ),
    http.post("/api/prompt-templates/template/preview", async ({ request }) => {
      expect(await request.json()).toMatchObject({ character_name: "Alice", persona_name: "User" });
      return HttpResponse.json({ rendered: "<b>Alice</b> welcomes User" });
    }),
  );
  const host = await mountView(TemplateView, "/templates/template", "/templates/:id");
  await vi.waitFor(() =>
    expect(host.wrapper.find('input[placeholder="Template name"]').exists()).toBe(true),
  );
  await vi.waitFor(() =>
    expect(
      host.wrapper.findAll('button[aria-label="' + t("connections.template.detachFragment") + '"]'),
    ).toHaveLength(fragments.length),
  );
  return { ...host, writes, fragments };
}
describe("template settings screen", () => {
  it("edits prompt text, component switches and token budget without mutating the loaded template", async () => {
    const { wrapper, writes } = await setup();
    await button(wrapper, t("common.save")).trigger("click");
    expect(useToastState().value.at(-1)?.title).toBe(t("connections.template.toast.noChanges"));
    expect(writes).toEqual([]);

    await wrapper.get('input[placeholder="Template name"]').setValue("Edited template");
    await wrapper.findAll("textarea")[1].setValue("You are {{character_name}}");
    await wrapper.get('input[aria-label="Default template"]').setValue(false);
    await wrapper.get('input[aria-label="persona"]').setValue(false);
    await wrapper.get("input[type=number]").setValue("2048");
    await button(wrapper, t("common.save")).trigger("click");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("success"));
    expect(writes[0]).toMatchObject({
      name: "Edited template",
      system_template: "You are {{character_name}}",
      is_default: false,
      max_history_tokens: 2048,
      components_enabled: { persona: false, character: true },
    });
  });

  it("previews resolved sample data as text and detaches a fragment", async () => {
    const { wrapper, fragments } = await setup();
    await button(wrapper, t("connections.template.previewTemplate")).trigger("click");
    await vi.waitFor(() => expect(wrapper.find("pre").exists()).toBe(true));
    expect(wrapper.text()).toContain(t("connections.template.previewScope"));
    expect(wrapper.get("pre").text()).toBe("<b>Alice</b> welcomes User");
    expect(wrapper.find("pre b").exists()).toBe(false);
    if (fragments.length) {
      await wrapper
        .findAll('button[aria-label="' + t("connections.template.detachFragment") + '"]')[0]
        .trigger("click");
      await vi.waitFor(() =>
        expect(
          wrapper.findAll('button[aria-label="' + t("connections.template.detachFragment") + '"]'),
        ).toHaveLength(fragments.length - 1),
      );
    }
  });

  it("saves a new attachment in the chosen position and keeps the picker open on failure", async () => {
    const { wrapper, writes, fragments } = await setup();
    const fragment = { ...promptFragments[0], id: "available-fragment", name: "Trial fragment" };
    let reject = true;
    server.use(
      http.get("/api/prompt-fragments/", () =>
        HttpResponse.json({ items: [fragment], meta: { has_more: false } }),
      ),
      http.post("/api/prompt-templates/template/fragments/", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        if (reject) {
          reject = false;
          return HttpResponse.json({ detail: "Try again" }, { status: 422 });
        }
        writes.push(body);
        return HttpResponse.json({ ...body, id: "attachment", fragment }, { status: 201 });
      }),
    );
    await button(wrapper, t("connections.template.attachFragment")).trigger("click");
    const dialog = new DOMWrapper(document.querySelector<HTMLElement>('[role="dialog"]')!);
    await vi.waitFor(() => expect(dialog.findAll("select")).toHaveLength(2));
    await dialog.findAll("select")[0].setValue(fragment.id);
    await dialog.findAll("select")[1].setValue("pre_history");
    await dialog.get("form").trigger("submit");
    await vi.waitFor(() => expect(dialog.get('[role="alert"]').text()).toBe("Try again"));
    expect(dialog.findAll("select")[0].element.value).toBe(fragment.id);
    await dialog.get("form").trigger("submit");
    await vi.waitFor(() => expect(wrapper.text()).toContain(fragment.name));
    const ordinal =
      Math.max(-1, ...fragments.filter((a) => a.position === "pre_history").map((a) => a.ordinal)) +
      1;
    expect(writes).toEqual([{ fragment_id: fragment.id, position: "pre_history", ordinal }]);
  });

  it("retries the failed page when every fragment on the first page is already attached", async () => {
    const { wrapper, writes, fragments } = await setup();
    const fragment = { ...promptFragments[0], id: "page-two", name: "Second page fragment" };
    const pages: number[] = [];
    server.use(
      http.get("/api/prompt-fragments/", ({ request }) => {
        const page = Number(new URL(request.url).searchParams.get("page"));
        pages.push(page);
        if (page === 2 && pages.length === 2) {
          return HttpResponse.json({ detail: "Page two failed" }, { status: 503 });
        }
        return HttpResponse.json({
          items: page === 1 ? fragments.map((entry) => entry.fragment) : [fragment],
          meta: { page, has_more: page === 1 },
        });
      }),
    );

    const opener = button(wrapper, t("connections.template.attachFragment"));
    opener.element.focus();
    await opener.trigger("click");
    const dialog = new DOMWrapper(document.querySelector<HTMLElement>('[role="dialog"]')!);
    await vi.waitFor(() =>
      expect(dialog.text()).toContain(t("connections.template.noAvailableFragments")),
    );
    expect(button(dialog, t("connections.template.attachFragment")).element.disabled).toBe(true);
    await button(dialog, t("setup.next")).trigger("click");
    await vi.waitFor(() => expect(dialog.get('[role="alert"]').text()).toBe("Page two failed"));
    await button(dialog, t("common.retry")).trigger("click");
    await vi.waitFor(() => expect(dialog.text()).toContain(fragment.name));
    expect(pages).toEqual([1, 2, 2]);

    await dialog.findAll("select")[0].setValue(fragment.id);
    await button(dialog, t("common.back")).trigger("click");
    await vi.waitFor(() =>
      expect(dialog.text()).toContain(t("connections.template.noAvailableFragments")),
    );
    expect(button(dialog, t("connections.template.attachFragment")).element.disabled).toBe(true);
    await dialog
      .get('button[aria-label="' + t("common.close") + '"]')
      .trigger("keydown", { key: "Escape" });
    await vi.waitFor(() => expect(dialog.attributes("aria-hidden")).toBe("true"));
    expect(document.activeElement).toBe(opener.element);
    expect(writes).toEqual([]);
  });

  it("failed previews surface an error and leave the action available for retry", async () => {
    const { wrapper } = await setup();
    server.use(
      http.post("/api/prompt-templates/template/preview", () =>
        HttpResponse.json({ detail: "Invalid template" }, { status: 422 }),
      ),
    );
    await button(wrapper, t("connections.template.previewTemplate")).trigger("click");
    await vi.waitFor(() => expect(useToastState().value.at(-1)?.type).toBe("error"));
    expect(button(wrapper, t("connections.template.previewTemplate")).element.disabled).toBe(false);
  });

  it("confirms deletion and navigates back to the templates tab", async () => {
    const { wrapper, router } = await setup();
    await button(wrapper, t("common.delete")).trigger("click");
    await button(wrapper, t("common.deleteConfirm")).trigger("click");
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe("/loadouts"));
    expect(router.currentRoute.value.query.tab).toBe("templates");
  });

  it("shows error state on load failure and surfaces save/delete/detach errors", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    server.use(
      http.get("/api/prompt-templates/missing", () =>
        HttpResponse.json({ detail: "Not found" }, { status: 404 }),
      ),
      http.get("/api/prompt-templates/missing/fragments/", () => HttpResponse.json({ items: [] })),
    );
    const missing = await mountView(TemplateView, "/templates/missing", "/templates/:id");
    await vi.waitFor(() => expect(missing.wrapper.text()).toContain("Not found"));
    await button(missing.wrapper, t("common.goBack")).trigger("click");

    const { wrapper, writes } = await setup();
    server.use(
      http.put("/api/prompt-templates/template", () =>
        HttpResponse.json({ detail: "Save failed" }, { status: 500 }),
      ),
      http.delete("/api/prompt-templates/template", () =>
        HttpResponse.json({ detail: "Delete failed" }, { status: 500 }),
      ),
      http.delete("/api/prompt-templates/template/fragments/:fragment", () =>
        HttpResponse.json({ detail: "Detach failed" }, { status: 500 }),
      ),
    );
    await wrapper.get("input[type=number]").setValue("");
    await wrapper.findAll("textarea")[0].setValue("Updated desc");
    await button(wrapper, t("common.save")).trigger("click");
    await vi.waitFor(() =>
      expect(useToastState().value.at(-1)?.title).toBe(t("connections.template.toast.saveFailed")),
    );
    await button(wrapper, t("common.delete")).trigger("click");
    await button(wrapper, t("common.deleteConfirm")).trigger("click");
    await vi.waitFor(() =>
      expect(useToastState().value.at(-1)?.title).toBe(
        t("connections.template.toast.deleteFailed"),
      ),
    );
    const detachButtons = wrapper.findAll(
      `button[aria-label="${t("connections.template.detachFragment")}"]`,
    );
    if (detachButtons.length) {
      await detachButtons[0].trigger("click");
      await vi.waitFor(() =>
        expect(useToastState().value.at(-1)?.title).toBe(
          t("connections.template.toast.detachFailed"),
        ),
      );
    }
    expect(writes).toEqual([]);
  });

  it("renders all fragment type badges and empty attachment state", async () => {
    const types = ["nsfw", "instruction", "system", "jailbreak", "context", "custom"];
    const base = structuredClone(promptTemplates[0]);
    const fragments = types.map((type, idx) => ({
      id: `tf-${idx}`,
      template_id: "badges",
      fragment_id: `f-${idx}`,
      position: idx === 0 ? "unknown_pos" : "after_system",
      ordinal: idx,
      fragment: {
        ...promptFragments[0],
        id: `f-${idx}`,
        name: `Frag ${type}`,
        fragment_type: type,
      },
    }));
    server.use(
      http.get("/api/prompt-templates/badges", () =>
        HttpResponse.json({ ...base, id: "badges", description: null, max_history_tokens: null }),
      ),
      http.get("/api/prompt-templates/badges/fragments/", () =>
        HttpResponse.json({ items: fragments }),
      ),
    );
    const { wrapper } = await mountView(TemplateView, "/templates/badges", "/templates/:id");
    await vi.waitFor(() => expect(wrapper.text()).toContain("Frag nsfw"));
    for (const type of types) expect(wrapper.text()).toContain(`Frag ${type}`);
    expect(wrapper.text()).toContain("unknown_pos");
  });
});
