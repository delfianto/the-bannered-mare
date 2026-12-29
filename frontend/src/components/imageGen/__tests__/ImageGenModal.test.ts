import { describe, expect, it } from "vite-plus/test";
import { mount } from "@vue/test-utils";
import { http, HttpResponse } from "msw";
import { server } from "@/mocks/server";
import ImageGenModal from "../ImageGenModal.vue";
import {
  base64ToFile,
  fileOrUrlToBase64,
  resolveImageUrl,
  useImageGen,
  type ImageGenDraft,
  type ImageProviderSummary,
} from "@/composables/useImageGen";
import i18n from "@/i18n";

const t = (k: string) => i18n.global.t(k);

const mockProviders: ImageProviderSummary[] = [
  {
    id: "prov-google",
    name: "Google AI",
    provider_type: "google",
    base_url: "https://generativelanguage.googleapis.com",
    env_var_name: "GOOGLE_API_KEY",
    api_key_configured: true,
    enabled: true,
    supported: true,
    default_model: "gemini-nano-banana-3",
  },
  {
    id: "prov-openai",
    name: "OpenAI",
    provider_type: "openai",
    base_url: "https://api.openai.com/v1",
    env_var_name: "OPENAI_API_KEY",
    api_key_configured: true,
    enabled: true,
    supported: true,
    default_model: "gpt-image-2.6-sunburst",
  },
  {
    id: "prov-arliai",
    name: "Arli AI",
    provider_type: "arliai",
    base_url: "https://api.arliai.com/v1",
    env_var_name: "ARLI_IMG_API_KEY",
    api_key_configured: true,
    enabled: true,
    supported: true,
    default_model: null,
  },
];

describe("useImageGen composable", () => {
  it("lists providers/models, generates txt2img + img2img, deletes, and converts base64", async () => {
    const api = useImageGen();
    const provs = await api.fetchImageProviders();
    expect(provs.some((p) => p.provider_type === "google")).toBe(true);

    const models = await api.fetchImageModels("prov-google");
    expect(models[0]?.id).toBe("gemini-nano-banana-3");

    const draft: ImageGenDraft = {
      mode: "portrait",
      providerId: "prov-google",
      providerType: "google",
      model: "gemini-nano-banana-3",
      promptMode: "direct",
      prompt: "Warm tavern portrait",
      aspectRatio: "3:4",
      useReference: false,
      setAsSceneArt: false,
      negativePrompt: "",
      steps: 20,
      cfgScale: 6,
      imageSize: "1K",
      quality: "auto",
      background: "auto",
    };
    const img = await api.generate(draft, { includeBase64: true });
    expect(img.id).toBeTruthy();
    expect(img.data_base64).toBeTruthy();
    expect(resolveImageUrl(img.url)).toContain("/api/image-gen/images/");

    const file = base64ToFile(img.data_base64!, img.content_type, "lyra");
    expect(file.name).toBe("lyra.png");
    expect(file.type).toBe("image/png");

    const varied = await api.generate(
      {
        ...draft,
        useReference: true,
        providerId: "prov-arliai",
        providerType: "arliai",
        model: null,
      },
      { referenceBase64: img.data_base64!, includeBase64: true },
    );
    expect(varied.model).toBe("SDXL-aamXLAnimeMix_v10");

    await api.deleteImage(img.id!);
  });
});

describe("ImageGenModal", () => {
  it("preselects default model, discloses provider options, and emits generate payload", async () => {
    const wrapper = mount(ImageGenModal, {
      props: {
        show: true,
        mode: "scene",
        initialPrompt: "Candlelit hall",
        providers: mockProviders,
        modelsByProvider: {
          "prov-google": [
            {
              id: "gemini-nano-banana-3",
              name: "Nano Banana 3",
              model_type: "gemini-image",
              supports_img2img: true,
              supports_inpaint: false,
              recommended_prompt: "",
              recommended_negative_prompt: "",
            },
          ],
          "prov-openai": [
            {
              id: "gpt-image-2.6-sunburst",
              name: "gpt-image-2.6-sunburst",
              model_type: "gpt-image",
              supports_img2img: true,
              supports_inpaint: true,
              recommended_prompt: "",
              recommended_negative_prompt: "",
            },
          ],
          "prov-arliai": [
            {
              id: "SDXL-aamXLAnimeMix_v10",
              name: "SDXL-aamXLAnimeMix_v10",
              model_type: "SDXL",
              supports_img2img: true,
              supports_inpaint: true,
              recommended_prompt: "",
              recommended_negative_prompt: "",
            },
          ],
        },
      },
      global: { stubs: { RouterLink: { template: "<a><slot /></a>" }, Teleport: true } },
    });

    expect(wrapper.emitted("providerChange")?.[0]).toEqual(["prov-google"]);
    expect(wrapper.text()).toContain(t("imageGen.imageSize"));

    await wrapper.get("select").setValue("prov-openai");
    expect(wrapper.text()).toContain(t("imageGen.quality"));
    expect(wrapper.text()).toContain(t("imageGen.background"));

    await wrapper.get("select").setValue("prov-arliai");
    expect(wrapper.text()).toContain(t("imageGen.negativePrompt"));

    const genBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes(t("imageGen.generate")))!;
    await genBtn.trigger("click");

    const draft = wrapper.emitted<[ImageGenDraft]>("generate")?.[0]?.[0];
    expect(draft?.providerId).toBe("prov-arliai");
    expect(draft?.aspectRatio).toBe("16:9");
    expect(draft?.setAsSceneArt).toBe(true);
  });

  it("handles empty providers, error banner, portrait reference toggle, and API failures", async () => {
    const empty = mount(ImageGenModal, {
      props: {
        show: true,
        mode: "portrait",
        initialPrompt: "",
        providers: [],
        modelsByProvider: {},
        error: "Upstream unavailable",
        hasSourceImage: true,
      },
      global: { stubs: { RouterLink: { template: "<a><slot /></a>" }, Teleport: true } },
    });
    expect(empty.text()).toContain(t("imageGen.noProviders"));
    expect(empty.text()).toContain("Upstream unavailable");
    expect(empty.get("button[disabled]").text()).toContain(t("imageGen.generate"));

    const portrait = mount(ImageGenModal, {
      props: {
        show: true,
        mode: "portrait",
        initialPrompt: "Alchemist portrait",
        providers: mockProviders,
        modelsByProvider: {},
        hasSourceImage: true,
      },
      global: { stubs: { RouterLink: { template: "<a><slot /></a>" }, Teleport: true } },
    });
    await portrait.get('input[type="checkbox"]').setValue(true);
    await portrait.get('input[type="text"]').setValue("custom-model");
    const genBtn = portrait
      .findAll("button")
      .find((b) => b.text().includes(t("imageGen.generate")))!;
    await genBtn.trigger("click");
    const emitted = portrait.emitted<[ImageGenDraft]>("generate")?.[0]?.[0];
    expect(emitted?.useReference).toBe(true);
    expect(emitted?.model).toBe("custom-model");

    // Helper & error branches in useImageGen
    const encoded = await fileOrUrlToBase64(new File(["abc"], "ref.png", { type: "image/png" }));
    expect(encoded.startsWith("data:image/png;base64,")).toBe(true);
    await expect(fileOrUrlToBase64(null, "")).rejects.toThrow();

    expect(resolveImageUrl("")).toBe("");
    expect(resolveImageUrl("https://example.com/a.png")).toBe("https://example.com/a.png");

    server.use(
      http.get("/api/image-gen/providers", () =>
        HttpResponse.json({ detail: "boom" }, { status: 503 }),
      ),
      http.get("/api/image-gen/models", () =>
        HttpResponse.json({ detail: "no models" }, { status: 404 }),
      ),
      http.post("/api/image-gen/txt2img", () =>
        HttpResponse.json({ detail: "blocked" }, { status: 502 }),
      ),
      http.delete("/api/image-gen/images/missing", () =>
        HttpResponse.json({ detail: "not found" }, { status: 404 }),
      ),
    );
    const api = useImageGen();
    await expect(api.fetchImageProviders()).rejects.toThrow();
    await expect(api.fetchImageModels("prov-google")).rejects.toThrow();
    await expect(
      api.generate({
        ...emitted!,
        useReference: false,
      }),
    ).rejects.toThrow("blocked");
    await expect(api.deleteImage("missing")).rejects.toThrow("not found");
  });
});
