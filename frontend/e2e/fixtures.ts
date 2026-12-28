import { test as base, expect, type Request } from "@playwright/test";
import { createStreamServer } from "./streamServer";
import { characters } from "../src/mocks/data/characters";
import { chats } from "../src/mocks/data/chats";
import { profiles } from "../src/mocks/data/profiles";
import { providers } from "../src/mocks/data/providers";
import { allModelsMock } from "../src/mocks/data/models-data";
import { allModelFamiliesMock } from "../src/mocks/data/model-families-data";
import { promptFragments } from "../src/mocks/data/prompt-fragments";
import { promptTemplates } from "../src/mocks/data/prompt-templates";
import { presets } from "../src/mocks/data/presets";
import { personas } from "../src/mocks/data/personas";
import type { components } from "../src/api/schema";

type Message = components["schemas"]["MessageResponse"];
const timestamp = "2026-10-23T00:00:00Z";
const portrait = "/e2e-portrait.svg";
const svg =
  '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="100"><rect width="80" height="100" fill="#C9922E"/></svg>';
function createApi(streamServer: Awaited<ReturnType<typeof createStreamServer>>) {
  const pendingStreams: ReturnType<typeof streamServer.reserve>[] = [];
  const db = structuredClone({
    characters: characters.slice(0, 2),
    chats: chats.slice(0, 2),
    profiles,
    providers,
    models: allModelsMock,
    families: allModelFamiliesMock,
    templates: promptTemplates,
    fragments: promptFragments,
    presets,
    personas,
  });
  for (const char of db.characters)
    Object.assign(char, { avatar: portrait, avatar_large: portrait, avatar_thumbnail: portrait });
  for (const chat of db.chats)
    Object.assign(chat.character, { avatar: portrait, avatar_thumbnail: portrait });
  const messages = new Map<string, Message[]>();
  const chapters = new Map<string, components["schemas"]["ChapterResponse"][]>();
  const writes: { method: string; path: string; body: Record<string, unknown> }[] = [];
  const rejected = new Set<string>();
  let sequence = 0;
  function history(id: string) {
    if (!messages.has(id))
      messages.set(id, [
        {
          id: `greeting-${id}`,
          chat_id: id,
          role: "assistant",
          content: "Welcome, traveler.",
          active_index: 0,
          is_bookmarked: false,
          created_at: timestamp,
        },
      ]);
    return messages.get(id)!;
  }
  return {
    db,
    writes,
    chapters,
    history,
    rejected,
    failGeneration: false,
    pendingStreams,
    holdNextStream: () => {
      const stream = streamServer.reserve();
      pendingStreams.push(stream);
      return stream;
    },
    nextId: () => `browser-${++sequence}`,
    rejectNext: (method: string, path: string) => rejected.add(`${method} ${path}`),
  };
}
function characterFields(body: Record<string, unknown>) {
  const { avatar, ...fields } = body;
  if (avatar)
    Object.assign(fields, { avatar: portrait, avatar_large: portrait, avatar_thumbnail: portrait });
  if (fields.version) fields.version = Number(fields.version);
  return fields;
}
type BrowserApi = ReturnType<typeof createApi>;
async function readBody(request: Request): Promise<Record<string, unknown>> {
  const contentType = request.headers()["content-type"] ?? "";
  if (contentType.includes("multipart/form-data")) {
    const form = await new Response(new Uint8Array(request.postDataBuffer()!), {
      headers: { "Content-Type": contentType },
    }).formData();
    return Object.fromEntries(
      Array.from(form.entries(), ([key, value]) => [
        key,
        typeof value === "string" && ["tags", "example_dialogues"].includes(key)
          ? JSON.parse(value)
          : typeof value === "string"
            ? value
            : { name: value.name, type: value.type, size: value.size },
      ]),
    );
  }
  return request.postData() ? request.postDataJSON() : {};
}
export const test = base.extend<{ api: BrowserApi }>({
  api: [
    async ({ page, context, baseURL }, use) => {
      const streamServer = await createStreamServer();
      const api = createApi(streamServer);
      const unexpected: string[] = [];
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await context.route("**/*", async (route) => {
        const request = route.request();
        const url = new URL(request.url());
        const path = url.pathname;
        const method = request.method();
        if (url.origin !== baseURL) {
          if (request.resourceType() === "image")
            return route.fulfill({ contentType: "image/svg+xml", body: svg });
          if (request.resourceType() === "stylesheet")
            return route.fulfill({ contentType: "text/css", body: "" });
          return route.abort("blockedbyclient");
        }
        if (path === portrait) return route.fulfill({ contentType: "image/svg+xml", body: svg });
        if (!path.startsWith("/api/") && !path.startsWith("/admin/")) return route.continue();
        const json = (body: unknown, status = 200) =>
          route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
        const list = (items: unknown[]) =>
          json({
            items,
            meta: { total: items.length, page: 1, limit: 100, has_more: false, cursor: null },
          });
        const body = method === "GET" ? {} : await readBody(request);
        if (method !== "GET") api.writes.push({ method, path, body });
        if (api.rejected.delete(`${method} ${path}`))
          return json({ detail: "Save rejected by test server" }, 422);
        if (method === "GET") {
          if (path === "/api/model-families/parameter-docs") return json({});
          if (path === "/admin/logs/llm/stats") return json({ total_calls: 0 });
          if (["/admin/logs/http", "/admin/logs/llm", "/admin/logs/errors"].includes(path)) {
            return list([]);
          }
          const collections: Record<string, unknown[]> = {
            "/api/characters": api.db.characters,
            "/api/chats": api.db.chats,
            "/api/profiles/": api.db.profiles,
            "/api/providers": api.db.providers,
            "/api/models": api.db.models,
            "/api/model-families": api.db.families,
            "/api/prompt-templates/": api.db.templates,
            "/api/prompt-fragments/": api.db.fragments,
            "/api/presets/": api.db.presets,
            "/api/personas/": api.db.personas,
            "/api/lorebooks": [],
            "/api/data-bank/": [],
            "/api/bookmarks/characters": [],
            "/api/bookmarks/sessions": [],
          };
          if (path === "/api/bookmarks/messages") {
            const chatId = url.searchParams.get("chat_id");
            return list(
              api.db.chats
                .filter((tale) => !chatId || tale.id === chatId)
                .flatMap((tale) => api.history(tale.id))
                .filter((message) => message.is_bookmarked),
            );
          }
          if (path === "/api/chats" && url.searchParams.has("character_id")) {
            return list(
              api.db.chats.filter(
                (tale) => tale.character.id === url.searchParams.get("character_id"),
              ),
            );
          }
          if (path in collections) return list(collections[path]);
          if (/^\/api\/chats\/[^/]+$/.test(path)) {
            const chat = api.db.chats.find((item) => path === `/api/chats/${item.id}`);
            return chat ? json(chat) : json({ detail: "Tale not found" }, 404);
          }
          const family = api.db.families.find((f) => path === `/api/model-families/${f.id}`);
          if (family) return json(family);
          if (api.db.providers.some((p) => path === `/api/providers/${p.id}/models/available`))
            return json({
              models: [
                {
                  identifier: "local-fixture",
                  display_name: "Local fixture model",
                  state: "not-loaded",
                  size_bytes: null,
                  quantization: null,
                },
              ],
              last_synced_at: null,
            });
          const char = api.db.characters.find((c) => path === `/api/characters/${c.id}`);
          if (char) return json(char);
          const alternatives = path.match(
            /^\/api\/chats\/([^/]+)\/messages\/([^/]+)\/alternatives$/,
          );
          if (alternatives) {
            const message = api
              .history(alternatives[1])
              .find((item) => item.id === alternatives[2]);
            return json(
              message
                ? [
                    {
                      id: "alt-current",
                      content: message.content,
                      message_id: message.id,
                      ordinal: 0,
                    },
                    {
                      id: "alt-other",
                      content: "A different outcome.",
                      message_id: message.id,
                      ordinal: 1,
                    },
                  ]
                : [],
            );
          }
          const chapterList = path.match(/^\/api\/chats\/([^/]+)\/chapters$/);
          if (chapterList) return json(api.chapters.get(chapterList[1]) ?? []);
          const chatMessages = path.match(/^\/api\/chats\/([^/]+)\/messages$/);
          if (chatMessages) return list([...api.history(chatMessages[1])].reverse());
        }
        if (path === "/api/characters" && method === "POST") {
          const char = {
            ...api.db.characters[0],
            ...characterFields(body),
            id: api.nextId(),
            created_at: timestamp,
            updated_at: timestamp,
          };
          api.db.characters.unshift(char);
          return json(char, 201);
        }
        const charIndex = api.db.characters.findIndex((c) => path === `/api/characters/${c.id}`);
        if (charIndex >= 0 && method === "PUT") {
          Object.assign(api.db.characters[charIndex], characterFields(body), {
            updated_at: timestamp,
          });
          return json(api.db.characters[charIndex]);
        }
        if (path === "/api/profiles/" && method === "POST") {
          const profile = {
            ...structuredClone(profiles[0]),
            ...body,
            id: api.nextId(),
            created_at: timestamp,
            updated_at: timestamp,
          };
          api.db.profiles.unshift(profile);
          return json(profile, 201);
        }
        if (path === "/api/personas/" && method === "POST") {
          const persona = {
            ...structuredClone(personas[0]),
            description: null,
            ...body,
            id: api.nextId(),
            is_default: body.is_default === "true" || body.is_default === true,
            avatar: null,
            avatar_thumbnail: null,
          };
          api.db.personas.unshift(persona);
          return json(persona, 201);
        }
        if (path === "/api/providers" && method === "POST") {
          const provider = {
            ...structuredClone(providers[0]),
            ...body,
            id: api.nextId(),
            env_var_name: body.api_key_env_var as string | null,
            api_key_configured: false,
          };
          api.db.providers.unshift(provider);
          return json(provider, 201);
        }
        if (path === "/api/models" && method === "POST") {
          const id = api.nextId();
          const routes = (
            (body.routes as components["schemas"]["ModelCreate"]["routes"]) ?? []
          ).map((r, i) => ({ ...api.db.models[0].routes[0], ...r, id: `${id}-route-${i}` }));
          const model = {
            ...api.db.models[0],
            ...body,
            id,
            routes,
            active_route_id: routes[0].id,
            slug: id,
            original_identifier: routes[0].model_identifier,
            provider_enabled: true,
          };
          api.db.models.unshift(model);
          return json(model, 201);
        }
        if (path === "/api/chats" && method === "POST") {
          const character = api.db.characters.find((c) => c.id === body.character_id)!;
          const profile = api.db.profiles.find((p) => p.id === body.profile_id)!;
          const chat = {
            ...api.db.chats[0],
            id: api.nextId(),
            title: "Browser tale",
            character: {
              id: character.id,
              name: character.name,
              avatar: portrait,
              avatar_thumbnail: portrait,
            },
            model: { id: profile.model_id!, name: "Test model" },
            last_profile_name: profile.name,
            created_at: timestamp,
            updated_at: timestamp,
          };
          api.db.chats.unshift(chat);
          return json(chat, 201);
        }
        if (method === "POST" && /^\/api\/chats\/[^/]+\/messages\/suggestions$/.test(path)) {
          return json({ suggestions: ["Where does this path lead?"] });
        }
        const chatUpdate = path.match(/^\/api\/chats\/([^/]+)$/);
        if (method === "PUT" && chatUpdate && "persona_id" in body) {
          const tale = api.db.chats.find((item) => item.id === chatUpdate[1]);
          if (!tale) return json({ detail: "Tale not found" }, 404);
          tale.persona_id = body.persona_id as string | null;
          return json(tale);
        }
        const branch = path.match(/^\/api\/chats\/([^/]+)\/branches$/);
        if (method === "POST" && branch) {
          const source = api.db.chats.find((tale) => tale.id === branch[1]);
          if (!source) return json({ detail: "Tale not found" }, 404);
          const history = api.history(source.id);
          const index = history.findIndex((message) => message.id === body.message_id);
          if (index < 0) return json({ detail: "Passage not found" }, 404);
          const copy = {
            ...source,
            id: api.nextId(),
            title: String(body.title),
            parent_chat_id: source.id,
            branch_from_message_id: history[index].id,
          };
          api.db.chats.unshift(copy);
          api.history(copy.id).splice(
            0,
            1,
            ...history.slice(0, index + 1).map((item, i) => ({
              ...item,
              id: api.nextId(),
              chat_id: copy.id,
              content:
                i === index && body.alternative_id === "alt-other"
                  ? "A different outcome."
                  : item.content,
            })),
          );
          return json(copy, 201);
        }
        const chapter = path.match(/^\/api\/chats\/([^/]+)\/messages\/([^/]+)\/chapter$/);
        if (method === "PUT" && chapter) {
          const message = api.history(chapter[1]).find((item) => item.id === chapter[2]);
          if (!message) return json({ detail: "Passage not found" }, 404);
          const updated = {
            id: message.id,
            created_at: message.created_at,
            ...body,
          } as components["schemas"]["ChapterResponse"];
          const items = (api.chapters.get(chapter[1]) ?? []).filter(
            (item) => item.id !== updated.id,
          );
          if (updated.chapter_title) items.push(updated);
          api.chapters.set(chapter[1], items);
          return json(updated);
        }
        const bookmark = path.match(/^\/api\/bookmarks\/messages\/([^/]+)$/);
        if (method === "PUT" && bookmark) {
          const message = api.db.chats
            .flatMap((tale) => api.history(tale.id))
            .find((item) => item.id === bookmark[1]);
          if (!message) return json({ detail: "Passage not found" }, 404);
          message.is_bookmarked = body.is_bookmarked === true;
          return json(message);
        }
        const send = path.match(/^\/api\/chats\/([^/]+)\/messages$/);
        if (send && method === "POST") {
          const id = send[1];
          const history = api.history(id);
          if (!url.searchParams.has("regenerate"))
            history.push({
              id: api.nextId(),
              chat_id: id,
              role: "user",
              content: String(body.content ?? ""),
              active_index: 0,
              is_bookmarked: false,
              created_at: timestamp,
            });
          if (api.failGeneration) {
            api.failGeneration = false;
            return json({ detail: "Provider unavailable" }, 503);
          }
          const reply = {
            id: api.nextId(),
            chat_id: id,
            role: "assistant" as const,
            content: "The archive opens. Your journey begins.",
            active_index: 0,
            is_bookmarked: false,
            created_at: timestamp,
          };
          const controlled = api.pendingStreams.shift();
          if (controlled) {
            reply.content = "";
            const regenerating = url.searchParams.has("regenerate");
            controlled.onEvent = (event) => {
              if (event.type === "text") {
                reply.content += event.content;
                if (!regenerating && !history.includes(reply)) history.push(reply);
              }
              if (event.type === "start" && event.message_id) reply.id = event.message_id;
            };
            controlled.onClose = () => {
              if (regenerating && controlled.completed && reply.content) {
                if (history.at(-1)?.role === "assistant") history.pop();
                history.push(reply);
              }
            };
            return route.continue({ url: controlled.url });
          }
          if (url.searchParams.has("regenerate") && history.at(-1)?.role === "assistant")
            history.pop();
          history.push(reply);
          return route.fulfill({
            contentType: "text/event-stream",
            body:
              [
                { type: "start", message_id: reply.id },
                { type: "text", content: "The archive opens. " },
                { type: "text", content: "Your journey begins." },
              ]
                .map((event) => `data: ${JSON.stringify(event)}\n\n`)
                .join("") + "data: [DONE]\n\n",
          });
        }
        if (path.endsWith("/messages/suggestions") && method === "POST")
          return json({
            suggestions:
              body.mode === "impersonate" ? ["I seek forgotten knowledge."] : ["Curious", "Bold"],
          });
        unexpected.push(`${method} ${path}`);
        return json({ detail: `Unhandled browser fixture: ${method} ${path}` }, 501);
      });
      try {
        await use(api);
      } finally {
        await streamServer.dispose();
      }
      expect(unexpected, "Every API endpoint must have an explicit fixture").toEqual([]);
      expect(errors, "Uncaught browser errors").toEqual([]);
    },
    { auto: true },
  ],
});
export { expect } from "@playwright/test";
