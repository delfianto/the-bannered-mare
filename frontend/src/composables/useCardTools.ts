import type { components } from "@/api/schema";
import { client, extractApiError, multipartBlobFetch, multipartFetch } from "@/api/client";

export type MareInspectionReport = components["schemas"]["MareInspectionResponse"];
export type MareBuildRequest = components["schemas"]["MareBuildRequest"];
export type MareBuildFormat = "avif" | "zip" | "yaml" | "json";
type Character = components["schemas"]["CharacterResponse"];

export interface CompileOptions {
  slim?: boolean;
  allowErrors?: boolean;
  signingKey?: string;
}

function appendFolderFiles(formData: FormData, files: File[]): void {
  for (const file of files) {
    // Preserve webkitRelativePath so the backend reconstructs nested folder layout.
    const relName =
      (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name;
    formData.append("files", file, relName);
  }
}

export function useCardTools() {
  async function inspectFile(file: File, publicKey?: string): Promise<MareInspectionReport> {
    const formData = new FormData();
    formData.append("file", file);
    if (publicKey?.trim()) formData.append("public_key", publicKey.trim());
    const { data, error } = await multipartFetch<MareInspectionReport>("/api/characters/inspect", {
      method: "POST",
      body: formData,
    });
    if (error || !data) throw error ?? new Error("Inspection failed");
    return data;
  }

  async function inspectFolder(files: File[], publicKey?: string): Promise<MareInspectionReport> {
    const formData = new FormData();
    appendFolderFiles(formData, files);
    if (publicKey?.trim()) formData.append("public_key", publicKey.trim());
    const { data, error } = await multipartFetch<MareInspectionReport>(
      "/api/characters/inspect-folder",
      {
        method: "POST",
        body: formData,
      },
    );
    if (error || !data) throw error ?? new Error("Folder inspection failed");
    return data;
  }

  async function compileArchive(
    file: File,
    options: CompileOptions = {},
  ): Promise<{ blob: Blob; filename: string }> {
    const formData = new FormData();
    formData.append("file", file);
    if (options.slim) formData.append("slim", "true");
    if (options.allowErrors) formData.append("allow_errors", "true");
    if (options.signingKey?.trim()) formData.append("signing_key", options.signingKey.trim());
    const { data, error } = await multipartBlobFetch("/api/characters/compile", {
      method: "POST",
      body: formData,
      fallbackName: `${file.name.replace(/\.zip$/i, "") || "card"}.avif`,
    });
    if (error || !data) throw error ?? new Error("Compile failed");
    return data;
  }

  async function compileFolder(
    files: File[],
    options: CompileOptions = {},
  ): Promise<{ blob: Blob; filename: string }> {
    const formData = new FormData();
    appendFolderFiles(formData, files);
    if (options.slim) formData.append("slim", "true");
    if (options.allowErrors) formData.append("allow_errors", "true");
    if (options.signingKey?.trim()) formData.append("signing_key", options.signingKey.trim());
    const { data, error } = await multipartBlobFetch("/api/characters/compile-folder", {
      method: "POST",
      body: formData,
      fallbackName: "card.avif",
    });
    if (error || !data) throw error ?? new Error("Folder compile failed");
    return data;
  }

  async function importFile(file: File, allowErrors = false): Promise<Character> {
    const formData = new FormData();
    formData.append("file", file);
    const qs = allowErrors ? "?allow_errors=true" : "";
    const { data, error } = await multipartFetch<Character>(`/api/characters/import${qs}`, {
      method: "POST",
      body: formData,
    });
    if (error || !data) throw error ?? new Error("Import failed");
    return data;
  }

  async function importFolder(files: File[], allowErrors = false): Promise<Character> {
    const formData = new FormData();
    appendFolderFiles(formData, files);
    const qs = allowErrors ? "?allow_errors=true" : "";
    const { data, error } = await multipartFetch<Character>(`/api/characters/import-folder${qs}`, {
      method: "POST",
      body: formData,
    });
    if (error || !data) throw error ?? new Error("Folder import failed");
    return data;
  }

  async function validateDraft(draft: MareBuildRequest): Promise<MareInspectionReport> {
    const { data, error, response } = await client.POST("/api/characters/mare/validate", {
      body: draft,
    });
    if (error || !data) {
      throw extractApiError(error, "Validation failed", response.status);
    }
    return data;
  }

  async function buildArtifact(
    draft: MareBuildRequest,
    options: {
      outputFormat: MareBuildFormat;
      avatar?: File | null;
      images?: File[];
      slim?: boolean;
      allowErrors?: boolean;
      signingKey?: string;
    },
  ): Promise<{ blob: Blob; filename: string }> {
    const formData = new FormData();
    formData.append("payload", JSON.stringify(draft));
    formData.append("output_format", options.outputFormat);
    if (options.slim) formData.append("slim", "true");
    if (options.allowErrors) formData.append("allow_errors", "true");
    if (options.signingKey?.trim()) formData.append("signing_key", options.signingKey.trim());
    if (options.avatar) formData.append("avatar", options.avatar);
    for (const img of options.images ?? []) {
      formData.append("images", img);
    }
    const ext =
      options.outputFormat === "yaml"
        ? "mare.yaml"
        : options.outputFormat === "json"
          ? "mare.json"
          : options.outputFormat;
    const { data, error } = await multipartBlobFetch("/api/characters/mare/build", {
      method: "POST",
      body: formData,
      fallbackName: `card.${ext}`,
    });
    if (error || !data) throw error ?? new Error("Build failed");
    return data;
  }

  return {
    inspectFile,
    inspectFolder,
    compileArchive,
    compileFolder,
    importFile,
    importFolder,
    validateDraft,
    buildArtifact,
  };
}
