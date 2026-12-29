import type { CharacterData, DialoguePair, LorebookEntry } from "@/types/creator";
import { INITIAL_CHARACTER } from "@/types/creator";

const PNG_SIGNATURE = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

const V1_CARD_KEYS = [
  "char_name",
  "char_persona",
  "char_greeting",
  "first_mes",
  "mes_example",
  "example_dialogue",
  "world_scenario",
] as const;

type JsonRecord = Record<string, unknown>;

function isRecord(value: unknown): value is JsonRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asString(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.map(String).filter(Boolean) : [];
}

function bytesToLatin1(bytes: Uint8Array): string {
  let out = "";
  for (const b of bytes) out += String.fromCharCode(b);
  return out;
}

function hasPngSignature(bytes: Uint8Array): boolean {
  if (bytes.length < PNG_SIGNATURE.length) return false;
  return PNG_SIGNATURE.every((expected, i) => bytes[i] === expected);
}

/** Extract `tEXt` chunks from raw PNG bytes. Mirrors `backend/src/character/card_parser.py`. */
export function readPngTextChunks(bytes: Uint8Array): Record<string, string> {
  if (!hasPngSignature(bytes)) throw new Error("Not a valid PNG file");

  const chunks: Record<string, string> = {};
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let offset = PNG_SIGNATURE.length;

  while (offset + 8 <= bytes.length) {
    const length = view.getUint32(offset, false);
    const type = bytesToLatin1(bytes.subarray(offset + 4, offset + 8));
    const dataStart = offset + 8;
    const dataEnd = dataStart + length;
    if (dataEnd + 4 > bytes.length) throw new Error("Corrupt PNG chunk");

    if (type === "tEXt") {
      const payload = bytes.subarray(dataStart, dataEnd);
      const nullIdx = payload.indexOf(0);
      if (nullIdx !== -1) {
        chunks[bytesToLatin1(payload.subarray(0, nullIdx))] = bytesToLatin1(
          payload.subarray(nullIdx + 1),
        );
      }
    } else if (type === "IEND") {
      break;
    }
    offset = dataEnd + 4;
  }

  return chunks;
}

function decodeBase64Utf8(b64: string): string {
  const binary = atob(b64);
  const bytes = Uint8Array.from(binary, (ch) => ch.charCodeAt(0));
  return new TextDecoder("utf-8").decode(bytes);
}

function parseDialogueBlock(block: string, index: number): DialoguePair {
  const id = `dlg-${Date.now()}-${index}`;
  const hasMarkers = /(^|\n)\s*\{{0,2}\s*(user|char(?:acter)?)\s*\}{0,2}\s*:/i.test(block);
  if (!hasMarkers) return { id, userMessage: "", characterReply: block.trim() };

  const userMatch = block.match(
    /\{{0,2}\s*user\s*\}{0,2}\s*:\s*([\s\S]*?)(?:\n\s*\{{0,2}\s*char(?:acter)?\s*\}{0,2}\s*:|$)/i,
  );
  const charMatch = block.match(/\{{0,2}\s*char(?:acter)?\s*\}{0,2}\s*:\s*([\s\S]*?)$/i);
  return {
    id,
    userMessage: userMatch ? userMatch[1].trim() : "",
    characterReply: charMatch ? charMatch[1].trim() : "",
  };
}

function parseExampleDialogues(raw: unknown): DialoguePair[] {
  const text = asString(raw).trim();
  if (!text) return [];
  return text
    .split(/<START>/i)
    .map((block) => block.trim())
    .filter(Boolean)
    .map(parseDialogueBlock);
}

function parseCharacterBook(book: unknown): LorebookEntry[] {
  if (!isRecord(book) || !Array.isArray(book.entries)) return [];
  return book.entries.filter(isRecord).map((entry) => ({
    id: `lore-${crypto.randomUUID()}`,
    keywords: asStringArray(entry.keys),
    content: asString(entry.content),
    enabled: entry.enabled !== false,
  }));
}

function firstExtValue(exts: JsonRecord, key: string, includePersonal = true): string {
  const bm = isRecord(exts.bannered_mare) ? exts.bannered_mare : {};
  const cp =
    includePersonal && isRecord(exts.chara_personal_details) ? exts.chara_personal_details : {};
  const val = bm[key] || exts[key] || cp[key];
  return val ? String(val) : "";
}

function mapV2Card(data: JsonRecord): CharacterData | null {
  const name = asString(data.name).trim();
  if (!name) return null;
  const exts = isRecord(data.extensions) ? data.extensions : {};
  const customGender = firstExtValue(exts, "custom_gender", false);
  return {
    ...INITIAL_CHARACTER,
    name,
    species: firstExtValue(exts, "species"),
    gender: customGender || firstExtValue(exts, "gender"),
    age: firstExtValue(exts, "age"),
    tags: asStringArray(data.tags).slice(0, 10),
    description: asString(data.description),
    personality: asString(data.personality),
    greeting: asString(data.first_mes),
    scenario: asString(data.scenario),
    creatorNotes: asString(data.creator_notes),
    systemPrompt: asString(data.system_prompt),
    exampleDialogues: parseExampleDialogues(data.mes_example),
    lorebook: parseCharacterBook(data.character_book),
  };
}

function mapV1Card(data: JsonRecord): CharacterData | null {
  const name = asString(data.name || data.char_name).trim();
  if (!name) return null;
  return {
    ...INITIAL_CHARACTER,
    name,
    description: asString(data.description || data.char_persona),
    personality: asString(data.personality),
    greeting: asString(data.first_mes || data.char_greeting),
    scenario: asString(data.scenario || data.world_scenario),
    exampleDialogues: parseExampleDialogues(data.mes_example || data.example_dialogue),
  };
}

function isV1Card(data: JsonRecord): boolean {
  return V1_CARD_KEYS.some((key) => key in data);
}

/** Normalize parsed TavernCard V2, V1, or creator CharacterData JSON. */
export function normalizeCharacterPayload(raw: unknown): CharacterData | null {
  if (!isRecord(raw)) return null;
  if (isRecord(raw.data)) return mapV2Card(raw.data);
  if (isV1Card(raw)) return mapV1Card(raw);
  return raw.name ? (raw as unknown as CharacterData) : null;
}

/** Parse a `.json` or TavernCard `.png` file into form-ready character data. */
export async function parseCharacterFile(file: File): Promise<CharacterData | null> {
  const isPng = file.type === "image/png" || file.name.toLowerCase().endsWith(".png");
  if (!isPng) {
    return normalizeCharacterPayload(JSON.parse(await file.text()));
  }

  const bytes = new Uint8Array(await file.arrayBuffer());
  const chunks = readPngTextChunks(bytes);
  if (!chunks.chara) {
    throw new Error("PNG does not contain a character card");
  }

  const parsed = normalizeCharacterPayload(JSON.parse(decodeBase64Utf8(chunks.chara)));
  if (!parsed) return null;
  return {
    ...parsed,
    avatarFile: file,
    avatarUrl: URL.createObjectURL(file),
  };
}
