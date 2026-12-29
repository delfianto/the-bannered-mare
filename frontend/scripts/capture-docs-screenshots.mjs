/**
 * Capture documentation screenshots from the frontend running in MSW mock mode.
 *
 * Usage (from frontend/):
 *   node scripts/capture-docs-screenshots.mjs
 *
 * Spawns `bun run dev:mock --port 4179 --strictPort`, captures high-DPI screenshots
 * into ../docs/public/screenshots/*.png, then shuts the dev server down.
 * Convert to WebP afterwards if desired (Pillow / cwebp).
 */

import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_DIR = path.resolve(__dirname, "..");
const OUT_DIR = path.resolve(FRONTEND_DIR, "../docs/public/screenshots");
const PORT = 4179;
const BASE_URL = `http://127.0.0.1:${PORT}`;

const SHOTS = [
  { name: "home", path: "/", waitFor: "body", delay: 1200 },
  { name: "chat", path: "/chats/chat-nerys-01", waitFor: "textarea", delay: 1400 },
  { name: "characters", path: "/characters", waitFor: "main", delay: 1400 },
  {
    name: "character-detail",
    path: "/characters/5770-nerys-dren",
    waitFor: "main",
    delay: 1200,
  },
  { name: "lorebooks", path: "/lorebooks", waitFor: "main", delay: 1200 },
  { name: "memory", path: "/memory", waitFor: "main", delay: 1200 },
  { name: "loadouts", path: "/loadouts", waitFor: "main", delay: 1200 },
  {
    name: "connections-providers",
    path: "/connections?tab=providers",
    waitFor: "main",
    delay: 1200,
  },
  {
    name: "connections-models",
    path: "/connections?tab=models",
    waitFor: "table",
    delay: 1200,
  },
  {
    name: "model-detail",
    path: "/settings/models/mdl-deepseek-v4-flash",
    waitFor: "input[readonly]",
    delay: 1200,
  },
  { name: "setup-wizard", path: "/setup", waitFor: "main", delay: 1400 },
  { name: "settings-interface", path: "/settings", waitFor: "main", delay: 1200 },
  {
    name: "character-creator",
    path: "/characters/5770-nerys-dren/edit",
    waitFor: "input",
    delay: 1200,
  },
  {
    name: "character-creator-behavior",
    path: "/characters/5770-nerys-dren/edit",
    clickTab: "Behavior",
    waitFor: "input",
    delay: 800,
  },
  {
    name: "character-creator-world",
    path: "/characters/5770-nerys-dren/edit",
    clickTab: "World",
    waitFor: "input",
    delay: 800,
  },
];

async function waitForServer(url, timeoutMs = 30000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.ok) return;
    } catch {
      // still booting
    }
    await new Promise((r) => setTimeout(r, 300));
  }
  throw new Error(`Timed out waiting for ${url}`);
}

mkdirSync(OUT_DIR, { recursive: true });

const vpBin = path.join(FRONTEND_DIR, "node_modules/.bin/vp");
const server = spawn(
  vpBin,
  ["dev", "--host", "127.0.0.1", "--port", String(PORT), "--strictPort", "--bypass-lock"],
  {
    cwd: FRONTEND_DIR,
    env: { ...process.env, VITE_USE_MOCKS: "true" },
    stdio: ["ignore", "pipe", "pipe"],
  },
);
let serverLog = "";
server.stdout.on("data", (d) => (serverLog += d.toString()));
server.stderr.on("data", (d) => (serverLog += d.toString()));

try {
  await waitForServer(BASE_URL).catch((err) => {
    console.error("Server output:\n", serverLog);
    throw err;
  });
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 900 },
      deviceScaleFactor: 1,
      colorScheme: "dark",
    });
    const page = await context.newPage();

    // Let MSW service worker register and take control on first navigation.
    await page.goto(BASE_URL, { waitUntil: "networkidle" });
    await page.waitForTimeout(1500);
    await page.evaluate(() => {
      localStorage.setItem("theme-mode", "dark");
      localStorage.setItem("sidebar-collapsed", "false");
    });

    const only = process.env.ONLY
      ? new Set(process.env.ONLY.split(",").map((s) => s.trim()))
      : null;

    for (const shot of SHOTS) {
      if (only && !only.has(shot.name)) continue;
      await page.goto(`${BASE_URL}${shot.path}`, { waitUntil: "networkidle" });
      await page.locator(shot.waitFor).first().waitFor({ state: "visible", timeout: 15000 });
      // Wait for any loading spinners to disappear.
      await page
        .locator(".animate-spin")
        .first()
        .waitFor({ state: "hidden", timeout: 10000 })
        .catch(() => {});
      if (shot.clickTab) {
        await page.getByRole("button", { name: shot.clickTab, exact: true }).click();
      }
      await page.waitForTimeout(shot.delay);
      // Ensure fonts/images settled.
      await page.evaluate(async () => {
        await document.fonts.ready;
        const imgs = Array.from(document.images);
        await Promise.all(
          imgs.map((img) =>
            img.complete
              ? Promise.resolve()
              : new Promise((resolve) => {
                  img.addEventListener("load", resolve, { once: true });
                  img.addEventListener("error", resolve, { once: true });
                  setTimeout(resolve, 4000);
                }),
          ),
        );
      });
      const outPath = path.join(OUT_DIR, `${shot.name}.png`);
      await page.screenshot({ path: outPath, fullPage: false });
      console.log(`Captured ${shot.name}.png`);
    }
  } finally {
    await browser.close();
  }
} finally {
  server.kill("SIGTERM");
}
