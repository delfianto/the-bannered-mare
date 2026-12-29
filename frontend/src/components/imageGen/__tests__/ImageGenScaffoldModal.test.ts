import { describe, expect, it, vi } from "vite-plus/test";
import { createPinia, setActivePinia } from "pinia";
import { mount } from "@vue/test-utils";
import { http, HttpResponse } from "msw";
import { server } from "@/mocks/server";
import { providers } from "@/mocks/data/providers";
import ImageGenScaffoldModal, { type ImageGenDraft } from "../ImageGenScaffoldModal.vue";
import { useSettingsStore } from "@/stores/settings";
import i18n from "@/i18n";

const t = (k: string) => i18n.global.t(k);

async function mountModal(props: {
  mode: "portrait" | "scene";
  initialPrompt: string;
  hasSourceImage?: boolean;
}) {
  setActivePinia(createPinia());
  server.use(
    http.get("/api/providers", () =>
      HttpResponse.json({
        items: providers,
        meta: { page: 1, limit: providers.length, total: providers.length, has_more: false },
      }),
    ),
  );
  await useSettingsStore().fetchProviders(true);
  const wrapper = mount(ImageGenScaffoldModal, {
    props: { show: true, ...props },
    global: {
      stubs: {
        RouterLink: { template: "<a><slot /></a>" },
        Teleport: true,
      },
    },
  });
  await vi.waitFor(() => expect(wrapper.find("textarea").exists()).toBe(true));
  return wrapper;
}

describe("ImageGenScaffoldModal", () => {
  it("lists only image-capable providers and emits editable portrait drafts with reference toggle", async () => {
    const wrapper = await mountModal({
      mode: "portrait",
      initialPrompt: "Portrait of Lyra",
      hasSourceImage: true,
    });
    const options = wrapper.findAll("select option").map((o) => o.text());
    expect(options.some((text) => text.includes("Arli AI"))).toBe(true);
    expect(options.some((text) => text.includes("Google AI"))).toBe(true);
    expect(options.some((text) => text.includes("OpenAI"))).toBe(true);
    expect(options.some((text) => text.includes("Ollama"))).toBe(false);

    await wrapper.get("textarea").setValue("Portrait of Lyra, lantern light");
    await wrapper.get('input[type="checkbox"]').setValue(true);
    const generateBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes(t("imageGen.generate")))!;
    await generateBtn.trigger("click");

    const emitted = wrapper.emitted<[ImageGenDraft]>("generate")?.[0]?.[0];
    expect(emitted?.mode).toBe("portrait");
    expect(emitted?.prompt).toBe("Portrait of Lyra, lantern light");
    expect(emitted?.aspectRatio).toBe("3:4");
    expect(emitted?.useReference).toBe(true);
  });

  it("shows provider-specific progressive disclosure options and scene toggles", async () => {
    const wrapper = await mountModal({
      mode: "scene",
      initialPrompt: "A warm tavern hearth.",
    });

    const select = wrapper.get("select");
    await select.setValue("prov-google");
    expect(wrapper.text()).toContain(t("imageGen.imageSize"));

    await select.setValue("prov-openai");
    expect(wrapper.text()).toContain(t("imageGen.quality"));
    expect(wrapper.text()).toContain(t("imageGen.background"));

    await select.setValue("prov-arliai");
    expect(wrapper.text()).toContain(t("imageGen.negativePrompt"));
    expect(wrapper.text()).toContain(t("imageGen.steps"));

    const directBtn = wrapper
      .findAll("button")
      .find((b) => b.text() === t("imageGen.promptMode.direct"))!;
    await directBtn.trigger("click");
    const generateBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes(t("imageGen.generate")))!;
    await generateBtn.trigger("click");

    const emitted = wrapper.emitted<[ImageGenDraft]>("generate")?.[0]?.[0];
    expect(emitted?.mode).toBe("scene");
    expect(emitted?.promptMode).toBe("direct");
    expect(emitted?.aspectRatio).toBe("16:9");
    expect(emitted?.setAsSceneArt).toBe(true);
  });
});
