import { afterEach, describe, expect, it, vi } from "vite-plus/test";
import { downloadJson } from "@/utils/download";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("downloadJson", () => {
  it("serializes pretty JSON, triggers an anchor download, and revokes the object URL", async () => {
    let capturedBlob: Blob | undefined;
    const createObjectURL = vi.spyOn(URL, "createObjectURL").mockImplementation((blob) => {
      capturedBlob = blob as Blob;
      return "blob:test-url";
    });
    const revokeObjectURL = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    const origCreate = document.createElement.bind(document);
    let anchor: HTMLAnchorElement | undefined;
    vi.spyOn(document, "createElement").mockImplementation((tag: string) => {
      const el = origCreate(tag);
      if (tag === "a") anchor = el as HTMLAnchorElement;
      return el;
    });

    downloadJson("lydia.json", { name: "Lydia", tags: ["companion"] });

    expect(createObjectURL).toHaveBeenCalledOnce();
    expect(capturedBlob?.type).toBe("application/json");
    expect(await capturedBlob?.text()).toBe(
      '{\n  "name": "Lydia",\n  "tags": [\n    "companion"\n  ]\n}',
    );
    expect(anchor?.href).toBe("blob:test-url");
    expect(anchor?.download).toBe("lydia.json");
    expect(click).toHaveBeenCalledOnce();
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:test-url");
  });
});
