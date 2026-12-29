import { describe, expect, it } from "vite-plus/test";
import { http, HttpResponse } from "msw";
import { useCardTools } from "@/composables/useCardTools";
import { server } from "@/mocks/server";

describe("useCardTools", () => {
  it("inspects single files and raw folders", async () => {
    const tools = useCardTools();
    const file = new File(["data"], "card.avif", { type: "image/avif" });
    const single = await tools.inspectFile(file, "pub123");
    expect(single.source_kind).toBe("mare-avif");

    const folderFile = new File(["spec: mare\n"], "card.yaml", { type: "application/yaml" });
    Object.defineProperty(folderFile, "webkitRelativePath", { value: "demo/card.yaml" });
    const folder = await tools.inspectFolder([folderFile], "pub123");
    expect(folder.source_kind).toBe("mare-dir");
  });

  it("compiles archives and raw folders and imports both", async () => {
    const tools = useCardTools();
    const zip = new File(["zip"], "demo.zip", { type: "application/zip" });
    const compiled = await tools.compileArchive(zip, {
      slim: true,
      allowErrors: true,
      signingKey: "sk",
    });
    expect(compiled.filename).toBe("demo.avif");

    const part = new File(["spec: mare\n"], "card.yaml", { type: "application/yaml" });
    const compiledFolder = await tools.compileFolder([part], {
      slim: true,
      allowErrors: true,
      signingKey: "sk",
    });
    expect(compiledFolder.filename).toBe("card.avif");

    const importedFile = await tools.importFile(zip, true);
    expect(importedFile.name).toBe("Demo");

    const importedFolder = await tools.importFolder([part], true);
    expect(importedFolder.name).toBe("Mock Folder Character");
  });

  it("validates and builds MARE drafts in multiple output formats", async () => {
    const tools = useCardTools();
    const draft = {
      display_name: "Nora Finch",
      actor_kind: "character" as const,
      description: "",
      depth_prompt_depth: 4,
      depth_prompt_role: "system" as const,
      creator: "synth",
      license: "LicenseRef-private",
    };
    const validated = await tools.validateDraft(draft);
    expect(validated.source_kind).toBe("mare-json");

    const avatar = new File(["img"], "avatar.png", { type: "image/png" });
    const extra = new File(["img2"], "01.png", { type: "image/png" });

    const yamlOut = await tools.buildArtifact(draft, {
      outputFormat: "yaml",
      avatar,
      images: [extra],
      slim: true,
      allowErrors: true,
      signingKey: "sk",
    });
    expect(yamlOut.filename).toBe("card.mare.yaml");

    const jsonOut = await tools.buildArtifact(draft, { outputFormat: "json" });
    expect(jsonOut.filename).toBe("card.mare.json");

    const avifOut = await tools.buildArtifact(draft, { outputFormat: "avif" });
    expect(avifOut.filename).toBe("card.avif");
  });

  it("surfaces API errors from inspect, compile, import, validate, and build", async () => {
    server.use(
      http.post("/api/characters/inspect", () =>
        HttpResponse.json({ detail: "Bad card" }, { status: 422 }),
      ),
      http.post("/api/characters/inspect-folder", () =>
        HttpResponse.json({ detail: "Bad folder" }, { status: 422 }),
      ),
      http.post("/api/characters/compile", () =>
        HttpResponse.json({ detail: "Lint failed" }, { status: 422 }),
      ),
      http.post("/api/characters/compile-folder", () =>
        HttpResponse.json({ detail: "Lint failed" }, { status: 422 }),
      ),
      http.post("/api/characters/import", () =>
        HttpResponse.json({ detail: "Corrupt" }, { status: 422 }),
      ),
      http.post("/api/characters/import-folder", () =>
        HttpResponse.json({ detail: "Corrupt" }, { status: 422 }),
      ),
      http.post("/api/characters/mare/validate", () =>
        HttpResponse.json({ detail: "Invalid draft" }, { status: 422 }),
      ),
      http.post("/api/characters/mare/build", () =>
        HttpResponse.json({ detail: "Build error" }, { status: 422 }),
      ),
    );
    const tools = useCardTools();
    const f = new File(["x"], "x.zip", { type: "application/zip" });
    const draft = {
      display_name: "Bad",
      actor_kind: "character" as const,
      description: "",
      depth_prompt_depth: 4,
      depth_prompt_role: "system" as const,
      creator: "synth",
      license: "LicenseRef-private",
    };

    await expect(tools.inspectFile(f)).rejects.toThrow("Bad card");
    await expect(tools.inspectFolder([f])).rejects.toThrow("Bad folder");
    await expect(tools.compileArchive(f)).rejects.toThrow("Lint failed");
    await expect(tools.compileFolder([f])).rejects.toThrow("Lint failed");
    await expect(tools.importFile(f)).rejects.toThrow("Corrupt");
    await expect(tools.importFolder([f])).rejects.toThrow("Corrupt");
    await expect(tools.validateDraft(draft)).rejects.toThrow("Invalid draft");
    await expect(tools.buildArtifact(draft, { outputFormat: "avif" })).rejects.toThrow(
      "Build error",
    );
  });
});
