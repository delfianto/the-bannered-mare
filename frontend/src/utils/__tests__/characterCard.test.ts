import { afterEach, describe, expect, it, vi } from "vite-plus/test";
import { normalizeCharacterPayload, parseCharacterFile, readPngTextChunks } from "../characterCard";

const PNG_SIGNATURE = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

function makeChunk(type: string, data: Uint8Array): Uint8Array {
  const chunk = new Uint8Array(12 + data.length);
  const view = new DataView(chunk.buffer);
  view.setUint32(0, data.length, false);
  for (let i = 0; i < 4; i++) chunk[4 + i] = type.charCodeAt(i);
  chunk.set(data, 8);
  // CRC (4 trailing zero bytes) is ignored by the metadata reader.
  return chunk;
}

function makeTextChunk(keyword: string, value: string): Uint8Array {
  const kwBytes = Uint8Array.from(keyword, (c) => c.charCodeAt(0));
  const valBytes = Uint8Array.from(value, (c) => c.charCodeAt(0));
  const data = new Uint8Array(kwBytes.length + 1 + valBytes.length);
  data.set(kwBytes, 0);
  data[kwBytes.length] = 0;
  data.set(valBytes, kwBytes.length + 1);
  return makeChunk("tEXt", data);
}

function encodeBase64Utf8(text: string): string {
  const bytes = new TextEncoder().encode(text);
  let binary = "";
  for (const b of bytes) binary += String.fromCharCode(b);
  return btoa(binary);
}

function makePngBytes(chunks: Uint8Array[]): Uint8Array<ArrayBuffer> {
  const iend = makeChunk("IEND", new Uint8Array());
  const parts = [new Uint8Array(PNG_SIGNATURE), ...chunks, iend];
  const total = parts.reduce((sum, p) => sum + p.length, 0);
  const out = new Uint8Array(new ArrayBuffer(total));
  let offset = 0;
  for (const part of parts) {
    out.set(part, offset);
    offset += part.length;
  }
  return out;
}

afterEach(() => vi.restoreAllMocks());

describe("readPngTextChunks", () => {
  it("extracts tEXt chunks and stops at IEND", () => {
    const png = makePngBytes([makeTextChunk("chara", "YWJj"), makeTextChunk("note", "ok")]);
    expect(readPngTextChunks(png)).toEqual({ chara: "YWJj", note: "ok" });
  });

  it("rejects non-PNG and truncated chunk data", () => {
    expect(() => readPngTextChunks(new Uint8Array([1, 2, 3]))).toThrow("Not a valid PNG file");
    const truncated = new Uint8Array([
      ...PNG_SIGNATURE,
      0x00,
      0x00,
      0x00,
      0x20,
      0x74,
      0x45,
      0x58,
      0x74,
    ]);
    expect(() => readPngTextChunks(truncated)).toThrow("Corrupt PNG chunk");
  });
});

describe("normalizeCharacterPayload", () => {
  it("maps TavernCard V2 fields, extensions, dialogues, and lorebooks", () => {
    const result = normalizeCharacterPayload({
      spec: "chara_card_v2",
      data: {
        name: "Ysolda — Merchant",
        description: "Trades in Whiterun.",
        personality: "Clever",
        first_mes: "Care for a tusk?",
        scenario: "Market square",
        creator_notes: "Friendly trader",
        system_prompt: "Stay in character.",
        tags: ["merchant", "skyrim"],
        mes_example: "<START>\n{{user}}: Hi\n{{char}}: Welcome!",
        extensions: {
          bannered_mare: { species: "Nord" },
          chara_personal_details: { gender: "Female", age: "28" },
        },
        character_book: {
          entries: [{ keys: ["mammoth"], content: "Rare ivory.", enabled: true }],
        },
      },
    });
    expect(result).toMatchObject({
      name: "Ysolda — Merchant",
      species: "Nord",
      gender: "Female",
      age: "28",
      tags: ["merchant", "skyrim"],
      description: "Trades in Whiterun.",
      personality: "Clever",
      greeting: "Care for a tusk?",
      scenario: "Market square",
      creatorNotes: "Friendly trader",
      systemPrompt: "Stay in character.",
    });
    expect(result?.exampleDialogues).toEqual([
      expect.objectContaining({ userMessage: "Hi", characterReply: "Welcome!" }),
    ]);
    expect(result?.lorebook).toEqual([
      expect.objectContaining({ keywords: ["mammoth"], content: "Rare ivory.", enabled: true }),
    ]);
  });

  it("maps TavernCard V1 cards and preserves creator JSON as-is", () => {
    expect(
      normalizeCharacterPayload({
        char_name: "Lydia",
        char_persona: "Housecarl",
        char_greeting: "Sworn to carry your burdens.",
        world_scenario: "Dragonsreach",
        example_dialogue: "Standing guard.",
      }),
    ).toMatchObject({
      name: "Lydia",
      description: "Housecarl",
      greeting: "Sworn to carry your burdens.",
      scenario: "Dragonsreach",
      exampleDialogues: [
        expect.objectContaining({ userMessage: "", characterReply: "Standing guard." }),
      ],
    });

    expect(normalizeCharacterPayload({ name: "Imported Hero" })).toEqual({
      name: "Imported Hero",
    });
    expect(normalizeCharacterPayload({ description: "missing name" })).toBeNull();
  });
});

describe("parseCharacterFile", () => {
  it("parses UTF-8 TavernCard PNGs and attaches the PNG as avatar", async () => {
    const createUrl = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:card-avatar");
    const payload = {
      spec: "chara_card_v2",
      data: { name: "Renée — Archivist", first_mes: "Salutations, traveler…" },
    };
    const png = makePngBytes([makeTextChunk("chara", encodeBase64Utf8(JSON.stringify(payload)))]);
    const file = new File([png], "renee.png", { type: "image/png" });

    const parsed = await parseCharacterFile(file);
    expect(parsed).toMatchObject({
      name: "Renée — Archivist",
      greeting: "Salutations, traveler…",
      avatarUrl: "blob:card-avatar",
      avatarFile: file,
    });
    expect(createUrl).toHaveBeenCalledWith(file);
  });

  it("throws when a PNG has no chara metadata chunk", async () => {
    const file = new File([makePngBytes([])], "plain.png", { type: "image/png" });
    await expect(parseCharacterFile(file)).rejects.toThrow("PNG does not contain a character card");
  });
});
