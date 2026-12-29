import { ref } from "vue";
import { APIError, client, extractApiError } from "@/api/client";
import type { components } from "@/api/schema";

export type ImageProviderSummary = components["schemas"]["ImageProviderSummary"];
export type ImageModelInfo = components["schemas"]["ImageModelInfo"];
export type GeneratedImageItem = components["schemas"]["GeneratedImageItem"];
export type ImageGenMode = "portrait" | "scene";
export type ImageAspectPreset = "3:4" | "1:1" | "16:9";

export interface ImageGenDraft {
  mode: ImageGenMode;
  providerId: string | null;
  providerType: string | null;
  model: string | null;
  promptMode: "direct" | "draft";
  prompt: string;
  aspectRatio: ImageAspectPreset;
  useReference: boolean;
  setAsSceneArt: boolean;
  negativePrompt: string;
  steps: number;
  cfgScale: number;
  imageSize: "1K" | "2K" | "4K";
  quality: "auto" | "low" | "medium" | "high";
  background: "auto" | "opaque" | "transparent";
}

const ASPECT_DIMENSIONS: Record<ImageAspectPreset, { width: number; height: number }> = {
  "3:4": { width: 768, height: 1024 },
  "1:1": { width: 1024, height: 1024 },
  "16:9": { width: 1280, height: 720 },
};

const EXT_BY_MIME: Record<string, string> = {
  "image/png": "png",
  "image/jpeg": "jpg",
  "image/webp": "webp",
  "image/gif": "gif",
  "image/avif": "avif",
};

export function resolveImageUrl(url: string | null | undefined): string {
  if (!url) return "";
  if (/^(https?:|data:|blob:)/.test(url)) return url;
  const baseUrl = import.meta.env.VITE_API_URL || "";
  return `${baseUrl}${url}`;
}

export function base64ToFile(base64: string, contentType: string, stem = "portrait"): File {
  const raw = base64.includes(",") ? base64.split(",", 2)[1]! : base64;
  const binary = atob(raw);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i);
  }
  const ext = EXT_BY_MIME[contentType] ?? "png";
  return new File([bytes], `${stem}.${ext}`, { type: contentType });
}

export async function fileOrUrlToBase64(file?: File | null, url?: string): Promise<string> {
  let blob: Blob;
  if (file) {
    blob = file;
  } else if (url) {
    const resp = await fetch(resolveImageUrl(url));
    if (!resp.ok) throw new Error("Failed to read reference image");
    blob = await resp.blob();
  } else {
    throw new Error("No reference image available");
  }
  return await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error ?? new Error("Failed to encode image"));
    reader.readAsDataURL(blob);
  });
}

function buildPayload(draft: ImageGenDraft, includeBase64: boolean) {
  const dims = ASPECT_DIMENSIONS[draft.aspectRatio];
  const base: components["schemas"]["ImageGenRequest"] = {
    provider_id: draft.providerId,
    model: draft.model || null,
    prompt: draft.prompt,
    width: dims.width,
    height: dims.height,
    save: true,
    include_base64: includeBase64,
    batch_size: 1,
  };
  if (draft.providerType === "google") {
    base.aspect_ratio = draft.aspectRatio;
    base.image_size = draft.imageSize;
  } else if (draft.providerType === "openai") {
    base.quality = draft.quality;
    base.background = draft.background;
  } else {
    if (draft.negativePrompt) base.negative_prompt = draft.negativePrompt;
    base.steps = draft.steps;
    base.cfg_scale = draft.cfgScale;
  }
  return base;
}

export function useImageGen() {
  const providers = ref<ImageProviderSummary[]>([]);
  const modelsByProvider = ref<Record<string, ImageModelInfo[]>>({});
  const generating = ref(false);
  const loadingProviders = ref(false);
  const loadingModels = ref(false);
  const error = ref<string | null>(null);

  async function fetchImageProviders(): Promise<ImageProviderSummary[]> {
    loadingProviders.value = true;
    error.value = null;
    try {
      const { data, error: apiErr } = await client.GET("/api/image-gen/providers");
      if (apiErr || !data) {
        throw new APIError("Failed to load image providers", apiErr);
      }
      providers.value = data.items;
      return data.items;
    } catch (err) {
      error.value = err instanceof Error ? err.message : "Failed to load image providers";
      throw err;
    } finally {
      loadingProviders.value = false;
    }
  }

  async function fetchImageModels(providerId: string): Promise<ImageModelInfo[]> {
    loadingModels.value = true;
    try {
      const {
        data,
        error: apiErr,
        response,
      } = await client.GET("/api/image-gen/models", {
        params: { query: { provider_id: providerId } },
      });
      if (apiErr || !data) {
        throw extractApiError(apiErr, "Failed to load image models", response.status);
      }
      modelsByProvider.value = { ...modelsByProvider.value, [providerId]: data.models };
      return data.models;
    } finally {
      loadingModels.value = false;
    }
  }

  async function generate(
    draft: ImageGenDraft,
    options: { referenceBase64?: string; includeBase64?: boolean } = {},
  ): Promise<GeneratedImageItem> {
    generating.value = true;
    error.value = null;
    try {
      const base = buildPayload(draft, options.includeBase64 ?? false);
      const isImg2Img = draft.useReference && !!options.referenceBase64;
      const result = isImg2Img
        ? await client.POST("/api/image-gen/img2img", {
            body: {
              ...base,
              init_image_base64: options.referenceBase64!,
              denoising_strength: 0.65,
            },
          })
        : await client.POST("/api/image-gen/txt2img", { body: base });

      if (result.error || !result.data?.images?.length) {
        throw extractApiError(result.error, "Image generation failed", result.response.status);
      }
      return result.data.images[0]!;
    } catch (err) {
      error.value = err instanceof Error ? err.message : "Image generation failed";
      throw err;
    } finally {
      generating.value = false;
    }
  }

  async function deleteImage(imageId: string): Promise<void> {
    const { error: apiErr, response } = await client.DELETE("/api/image-gen/images/{image_id}", {
      params: { path: { image_id: imageId } },
    });
    if (apiErr) {
      throw extractApiError(apiErr, "Failed to delete image", response.status);
    }
  }

  return {
    providers,
    modelsByProvider,
    generating,
    loadingProviders,
    loadingModels,
    error,
    fetchImageProviders,
    fetchImageModels,
    generate,
    deleteImage,
  };
}
