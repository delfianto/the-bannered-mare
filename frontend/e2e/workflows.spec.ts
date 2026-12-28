import { readFile } from "node:fs/promises";
import { test, expect } from "./fixtures";

// A valid 1x1 PNG exercises the browser's native file input and Blob URL preview.
const png = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=",
  "base64",
);
test("character upload, export, save and reload", async ({ page, api }) => {
  await page.goto("/characters/create");
  await page.getByPlaceholder("Isolde Fenwick").fill("Browser Archivist");
  await page
    .locator('input[type="file"][accept="image/*"]')
    .first()
    .setInputFiles({ name: "portrait.png", mimeType: "image/png", buffer: png });
  await expect(page.locator('img[src^="blob:"]:visible').first()).toBeVisible();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export", exact: true }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("Browser Archivist.json");
  expect(JSON.parse(await readFile((await download.path())!, "utf8"))).toMatchObject({
    name: "Browser Archivist",
  });
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page).toHaveURL(/\/characters$/);
  await expect(page.getByRole("button", { name: "Browser Archivist", exact: true })).toBeVisible();
  expect(
    api.writes.find((r) => r.method === "POST" && r.path === "/api/characters")?.body,
  ).toMatchObject({
    name: "Browser Archivist",
    avatar: { name: "portrait.png", type: "image/png" },
  });
  await page.reload();
  await expect(page.getByRole("button", { name: "Browser Archivist", exact: true })).toBeVisible();
});
test("character edits survive a rejected save and can be retried", async ({ page, api }) => {
  const char = api.db.characters[0];
  await page.goto(`/characters/${char.id}/edit`);
  const name = page.getByPlaceholder("Isolde Fenwick");
  await expect(name).toHaveValue(char.name);
  await name.fill("Revised Archivist");
  api.rejectNext("PUT", `/api/characters/${char.id}`);
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Save rejected by test server", { exact: true })).toBeVisible();
  await expect(name).toHaveValue("Revised Archivist");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page).toHaveURL(/\/characters$/);
  await expect(page.getByRole("button", { name: "Revised Archivist", exact: true })).toBeVisible();
});
test("profile dialog traps focus, restores focus on Escape and preserves a rejected draft", async ({
  page,
  api,
}) => {
  await page.goto("/loadouts?tab=profiles");
  const launcher = page.getByRole("button", { name: "New Profile", exact: true });
  await launcher.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  const close = dialog.getByRole("button", { name: "Close", exact: true });
  const cancel = dialog.getByRole("button", { name: "Cancel", exact: true });
  await expect(close).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(cancel).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(close).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await expect(launcher).toBeFocused();
  await launcher.click();
  await dialog.locator('input[type="text"]').first().fill("Unsaved browser profile");
  api.rejectNext("POST", "/api/profiles/");
  await dialog.getByRole("button", { name: "Create Profile", exact: true }).click();
  await expect(page.getByText("Could not create profile", { exact: true })).toBeVisible();
  await expect(dialog.locator('input[type="text"]').first()).toHaveValue("Unsaved browser profile");
  await dialog.getByRole("button", { name: "Create Profile", exact: true }).click();
  await expect(dialog).not.toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Unsaved browser profile", exact: true }),
  ).toBeVisible();
});
test("keyboard focus stays in the profile dialog when leaving its teleported model picker", async ({
  page,
}) => {
  await page.goto("/loadouts?tab=profiles");
  const launcher = page.getByRole("button", { name: "New Profile", exact: true });
  await launcher.click();
  const dialog = page.getByRole("dialog");
  const model = dialog.getByText("Model", { exact: true }).locator("..").getByRole("button");
  const search = page.getByRole("combobox");

  for (const key of ["Tab", "Shift+Tab"]) {
    await model.focus();
    await page.keyboard.press("ArrowDown");
    await expect(search).toBeFocused();
    await page.keyboard.press(key);
    await expect(search).toHaveCount(0);
    await expect(dialog).toBeVisible();
    await expect(dialog.locator(":focus")).toHaveCount(1);
    await expect(model).not.toBeFocused();
  }

  await model.focus();
  await page.keyboard.press("ArrowDown");
  await expect(search).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(model).toBeFocused();
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await expect(launcher).toBeFocused();
});

test("starts a tale with a chosen profile and receives an SSE reply", async ({ page, api }) => {
  await page.goto(`/characters/${api.db.characters[0].id}`);
  await page.getByRole("button", { name: "Start Tale", exact: true }).click();
  const picker = page.getByRole("dialog", { name: "Choose a Profile" });
  await picker.getByRole("radio", { name: api.db.profiles[1].name, exact: true }).check();
  await picker.getByRole("button", { name: "Start tale", exact: true }).click();
  await expect(page).toHaveURL(/\/chats\/browser-/);
  await expect(page.getByText("Welcome, traveler.", { exact: true })).toBeVisible();
  expect(api.writes.find((r) => r.path === "/api/chats")?.body).toMatchObject({
    character_id: api.db.characters[0].id,
    profile_id: api.db.profiles[1].id,
  });
  await page.getByPlaceholder("Continue the tale…").fill("Open the archive");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await expect(
    page.getByText("The archive opens. Your journey begins.", { exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByText("The archive opens. Your journey begins.", { exact: true }),
  ).toBeVisible();
});
test("a rejected passage edit stays in the tale and can be retried", async ({ page, api }) => {
  const tale = api.db.chats[0];
  const history = api.history(tale.id);
  const saved = {
    ...history[0],
    id: "revisable-passage",
    role: "user" as const,
    content: "Original turn.",
  };
  history.push(saved);
  let reject = true;
  await page.route(`**/api/chats/${tale.id}/messages/${saved.id}`, async (route) => {
    if (reject) {
      reject = false;
      return route.fulfill({ status: 422, json: { detail: "Passage save rejected" } });
    }
    saved.content = route.request().postDataJSON().content;
    await route.fulfill({ json: saved });
  });
  await page.goto(`/chats/${tale.id}`);
  const composer = page.getByPlaceholder("Continue the tale…");
  await composer.fill("Unsent reply");
  const passage = page.locator(`[data-message-id="${saved.id}"]`);
  await passage.getByLabel("Passage actions", { exact: true }).click();
  await passage.getByRole("button", { name: "Edit", exact: true }).click();
  const editor = passage.getByRole("textbox", { name: "Edit", exact: true });
  await editor.fill("Revised turn.");
  const save = passage.getByRole("button", { name: "Save", exact: true });
  await save.click();
  await expect(passage.getByRole("alert")).toHaveText("Passage save rejected");
  await expect(editor).toHaveValue("Revised turn.");
  await expect(editor).toBeFocused();
  await expect(composer).toHaveValue("Unsent reply");
  await save.click();
  await expect(passage.getByText("Revised turn.", { exact: true })).toBeVisible();
  await expect(editor).toHaveCount(0);
  await expect(passage.getByLabel("Passage actions", { exact: true })).toBeFocused();
});

test("chat failures offer retry without losing the user turn", async ({ page, api }) => {
  const chat = api.db.chats[0];
  await page.goto(`/chats/${chat.id}`);
  await expect(page.getByText("Welcome, traveler.", { exact: true })).toBeVisible();
  api.failGeneration = true;
  await page.getByPlaceholder("Continue the tale…").fill("Please continue");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await expect(page.getByText("Provider unavailable", { exact: true })).toBeVisible();
  await expect(page.getByText("Please continue", { exact: true })).toBeVisible();
  await page
    .getByRole("button", { name: "Regenerate", exact: true })
    .filter({ hasText: "Regenerate" })
    .click();
  await expect(
    page.getByText("The archive opens. Your journey begins.", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Please continue", { exact: true })).toBeVisible();
});
test("keyboard selection in a teleported menu persists reading preferences", async ({ page }) => {
  await page.goto("/settings");
  const menus = page.locator('[aria-haspopup="listbox"]');
  await menus.nth(1).getByRole("button").click();
  const listbox = page.getByRole("listbox");
  await expect(listbox).toBeVisible();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(listbox).not.toBeVisible();
  const slider = page.getByRole("slider", { name: "Text Size", exact: true });
  await slider.focus();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowRight");
  await expect(slider).toHaveValue("15");
  await expect.poll(() => page.evaluate(() => localStorage.getItem("font-size"))).toBe("15");
  await page.reload();
  await expect(slider).toHaveValue("15");
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    .toBe(true);
});
test("switches conversations without carrying messages into another tale", async ({
  page,
  api,
}) => {
  const [first, second] = api.db.chats;
  await page.goto(`/chats/${first.id}`);
  await page.getByPlaceholder("Continue the tale…").fill("A message for the first tale");
  await page.getByRole("button", { name: "Send message", exact: true }).click();
  await expect(
    page.getByText("The archive opens. Your journey begins.", { exact: true }),
  ).toBeVisible();
  if (!(await page.getByRole("complementary", { name: "Active Tales" }).isVisible())) {
    await page.getByRole("button", { name: "Sessions", exact: true }).click();
  }
  await page
    .getByRole("dialog", { name: "Active Tales" })
    .or(page.getByRole("complementary", { name: "Active Tales" }))
    .getByRole("button")
    .filter({ hasText: second.title! })
    .click();
  await expect(page).toHaveURL(new RegExp(`/chats/${second.id}$`));
  await expect(page.getByText("Welcome, traveler.", { exact: true })).toBeVisible();
  await expect(page.getByText("A message for the first tale", { exact: true })).not.toBeVisible();
  await expect(
    page.getByText("The archive opens. Your journey begins.", { exact: true }),
  ).not.toBeVisible();
});

test("recovers a stale chat link by selecting an existing conversation", async ({ page, api }) => {
  await page.goto("/chats/missing-session");
  await page.getByRole("button", { name: "Select a tale to continue…" }).click();
  await page.getByRole("button").filter({ hasText: api.db.chats[1].title! }).click();
  await expect(page).toHaveURL(new RegExp(`/chats/${api.db.chats[1].id}$`));
  await expect(page.getByPlaceholder("Continue the tale…")).toBeVisible();
  await expect(page.getByText("Welcome, traveler.", { exact: true })).toBeVisible();
});

test("keeps the reading layout and restores focus after closing Tales", async ({ page, api }) => {
  await page.setViewportSize({ width: 1024, height: 844 });
  await page.goto(`/chats/${api.db.chats[0].id}`);
  const tales = page.getByRole("button", { name: "Sessions", exact: true });
  const drawer = page.getByRole("dialog", { name: "Active Tales" });
  await tales.click();
  await expect(drawer).toBeVisible();
  await drawer.getByRole("textbox", { name: "Search tales…" }).fill(api.db.chats[0].title!);
  await page.keyboard.press("Escape");
  await expect(drawer).not.toBeVisible();
  await expect(tales).toBeFocused();

  await page.setViewportSize({ width: 1440, height: 900 });
  const pinned = page.getByRole("complementary", { name: "Active Tales" });
  await expect(pinned).toBeVisible();
  await expect(pinned.getByRole("textbox", { name: "Search tales…" })).toHaveValue(
    api.db.chats[0].title!,
  );
  await expect(pinned.locator('[aria-current="true"]')).toContainText(api.db.chats[0].title!);
  await tales.click();
  await expect(pinned).toHaveCount(0);
  await page.reload();
  await expect(pinned).toHaveCount(0);
  await expect(tales).toHaveAttribute("aria-expanded", "false");
  await tales.click();
  await expect(pinned).toBeVisible();
  await page.setViewportSize({ width: 1024, height: 844 });
  await expect(pinned).toHaveCount(0);
  await page.getByRole("button", { name: "Menu", exact: true }).click();
  await page.getByRole("dialog", { name: "Menu" }).getByRole("link", { name: /Home/ }).click();
  await expect(page).toHaveURL("/");
});

test("uses the same global navigation in a tale and the library", async ({ page, api }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const tale = api.db.chats[0];
  await page.goto("/characters");
  const globalLinks = page.locator("aside nav").getByRole("link");
  await expect(globalLinks.first()).toBeVisible();
  const libraryDestinations = await globalLinks.evaluateAll((links) =>
    links.map((link) => link.getAttribute("href")),
  );

  await page.goto(`/chats/${tale.id}`);
  await expect(globalLinks.first()).toBeVisible();
  expect(
    await globalLinks.evaluateAll((links) => links.map((link) => link.getAttribute("href"))),
  ).toEqual(libraryDestinations);
  await expect(page.getByRole("link", { name: "My tales", exact: true })).toHaveAttribute(
    "aria-current",
    "page",
  );

  const rail = page.getByRole("complementary", { name: "Active Tales" });
  const current = rail.locator('[aria-current="true"]');
  await expect(current).toBeVisible();
  expect((await rail.boundingBox())!.width).toBeGreaterThanOrEqual(300);
  expect((await current.boundingBox())!.height).toBeGreaterThanOrEqual(70);

  const menu = page.getByRole("button", { name: "Menu", exact: true });
  await menu.click();
  const drawer = page.getByRole("dialog", { name: "Menu" });
  await expect(drawer.getByRole("link", { name: /Home/ })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(menu).toBeFocused();
  await page.setViewportSize({ width: 390, height: 844 });
  await menu.click();
  await expect(drawer.getByRole("link", { name: /Home/ })).toBeVisible();
});

test("adapts Scene tools to the available gutter and restores it after Zen", async ({
  page,
  api,
}) => {
  await page.setViewportSize({ width: 2560, height: 900 });
  await page.addInitScript(() => localStorage.setItem("chat-width", "cozy"));
  const tale = api.db.chats[0];
  const history = api.history(tale.id);
  for (let index = 0; index < 10; index++) {
    history.push({
      ...history[0],
      id: `zen-${index}`,
      content: `Passage ${index}. ${"The snow settles over the abandoned road. ".repeat(18)}`,
    });
  }
  await page.goto(`/chats/${tale.id}`);
  const tales = page.getByRole("complementary", { name: "Active Tales" });
  const launcher = page.getByRole("button", { name: "Scene tools", exact: true });
  const tools = page.getByRole("complementary", { name: "Scene tools" });
  const drawer = page.getByRole("dialog", { name: "Scene tools" });
  const composer = page.getByPlaceholder("Continue the tale…");
  const passage = page.locator('[data-message-id="zen-4"]');
  await expect(tales).toBeVisible();
  await expect(tools).toHaveCount(0);
  await launcher.click();
  await expect(tools.getByRole("heading", { name: "Memories" })).toBeVisible();
  await tools.getByRole("button", { name: "Setup", exact: true }).click();
  await expect(tools.getByLabel("Scene artwork")).toBeVisible();

  await page.setViewportSize({ width: 850, height: 850 });
  await expect(drawer.getByLabel("Scene artwork")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(drawer).not.toBeVisible();
  await launcher.click();
  await expect(drawer.getByRole("button", { name: "Close", exact: true })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(drawer.locator(":focus")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(launcher).toBeFocused();

  await page.setViewportSize({ width: 2560, height: 900 });
  await expect(tales).toBeVisible();
  await launcher.click();
  await expect(tools.getByLabel("Scene artwork")).toBeVisible();
  await page.getByLabel("Reading view").selectOption("dialogue");
  await expect(tools).toBeVisible();
  await composer.fill("A line still taking shape.");
  await passage.evaluate((element) => element.scrollIntoView({ block: "start" }));
  await page.getByRole("button", { name: "Zen", exact: true }).click();
  await expect(page.getByRole("button", { name: "Menu", exact: true })).toHaveCount(0);
  await expect(tales).toHaveCount(0);
  await expect(tools).toHaveCount(0);
  await expect(composer).toHaveValue("A line still taking shape.");
  await expect(passage).toBeInViewport();

  await page.getByRole("button", { name: "Exit Zen", exact: true }).click();
  await expect(tales).toBeVisible();
  await expect(tools.getByLabel("Scene artwork")).toBeVisible();
  await expect(page.getByLabel("Reading view")).toHaveValue("dialogue");
  await expect(composer).toHaveValue("A line still taking shape.");
  await expect(passage).toBeInViewport();
});

test("keeps line breaks, reading position and the composer stable while using Scene tools", async ({
  page,
  api,
}) => {
  await page.addInitScript(() => localStorage.setItem("chat-width", "cozy"));
  const tale = api.db.chats[0];
  const history = api.history(tale.id);
  for (let index = 0; index < 10; index++) {
    history.push({
      ...history[0],
      id: `stable-${index}`,
      content: `Passage ${index}. ${"The snow settles over the abandoned road. ".repeat(18)}`,
    });
  }

  for (const width of [390, 1440, 2200]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(`/chats/${tale.id}`);
    const composer = page.getByPlaceholder("Continue the tale…");
    const send = page.getByRole("button", { name: "Send message" });
    const prose = page.locator('[data-message-id="stable-4"] .font-chat').first();
    const trigger = page.getByRole("button", { name: "Scene tools", exact: true });
    const tools = page.getByRole(width === 2200 ? "complementary" : "dialog", {
      name: "Scene tools",
    });

    if (width >= 1440) {
      await expect(page.getByRole("complementary", { name: "Active Tales" })).toBeVisible();
    }
    await composer.fill("An uninterrupted draft.");
    await page.evaluate(() => document.fonts.ready);
    await prose.evaluate((element) => element.scrollIntoView({ block: "start" }));

    const layout = async () => ({
      composer: await composer.boundingBox(),
      send: await send.boundingBox(),
      lines: await prose.evaluate((element) => {
        const range = document.createRange();
        range.selectNodeContents(element);
        return Array.from(range.getClientRects(), ({ x, y, width, height }) => ({
          x,
          y,
          width,
          height,
        }));
      }),
    });

    const before = await layout();
    expect(before.lines.length).toBeGreaterThan(1);
    await trigger.click();
    await expect(tools.getByRole("heading", { name: "Memories" })).toBeVisible();
    expect(await layout(), `reading layout at ${width}px`).toEqual(before);

    await tools.getByRole("button", { name: "Setup", exact: true }).click();
    await expect(tools.getByLabel("Scene artwork")).toBeVisible();
    if (width === 2200) {
      await composer.click();
      await expect(composer).toBeFocused();
    }
    expect(await layout(), `reading layout at ${width}px`).toEqual(before);

    await tools.getByRole("button", { name: "Close", exact: true }).click();
    await expect(tools).not.toBeVisible();
    await expect(trigger).toBeFocused();
    await expect(composer).toHaveValue("An uninterrupted draft.");
    expect(await layout(), `reading layout at ${width}px`).toEqual(before);
  }
});

test("keeps prose and gallery actions within narrow viewports", async ({ page, api }) => {
  api.history(api.db.chats[0].id)[0].content =
    "The lantern casts a faint light across the long hall and reveals an open door. ".repeat(12);

  for (const [width, minimumProse] of [
    [320, 270],
    [390, 340],
    [768, 540],
    [1024, 540],
    [1440, 540],
  ]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto(`/chats/${api.db.chats[0].id}`);
    const prose = page.locator(".font-chat").first();
    await expect(prose).toBeVisible();
    expect((await prose.boundingBox())!.width).toBeGreaterThanOrEqual(minimumProse);
    await expect(page.getByRole("button", { name: "Sessions", exact: true })).toBeInViewport();
    await expect(page.getByRole("button", { name: "Send message" })).toBeInViewport();

    await page.goto("/characters");
    const create = page.getByRole("button", { name: "Create New" });
    await expect(create).toBeInViewport({ ratio: 1 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
  }
});

test("keeps the default reading measure across presentations and scales it with text size", async ({
  page,
  api,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const url = `/chats/${api.db.chats[0].id}`;
  await page.goto(url);
  const prose = page.locator("[data-message-id] .font-chat").first();
  const view = page.getByLabel("Reading view");
  const proseWidth = async () => Math.round((await prose.boundingBox())?.width ?? 0);

  const panelWidthDifference = () =>
    prose.evaluate((element) => {
      const panel = element.closest("article")!;
      const list = element.closest("[data-passage-list]") as HTMLElement;
      const css = getComputedStyle(list);
      const available =
        list.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight);
      return Math.abs(available - panel.getBoundingClientRect().width);
    });

  await expect.poll(panelWidthDifference).toBeLessThanOrEqual(1);
  await expect.poll(proseWidth).toBeGreaterThan(576);
  await page.evaluate(() => localStorage.setItem("chat-width", "narrow"));
  await page.reload();

  for (const mode of ["chronicle", "dialogue"]) {
    await view.selectOption(mode);
    await expect.poll(proseWidth).toBe(576);
    await page.getByRole("button", { name: "Zen", exact: true }).click();
    await expect.poll(proseWidth).toBe(576);
    await page.getByRole("button", { name: "Exit Zen", exact: true }).click();
  }

  expect(await page.evaluate(() => localStorage.getItem("chat-width"))).toBe("cozy");
  await view.selectOption("chronicle");
  await page.evaluate(() => localStorage.setItem("font-size", "24"));
  await page.reload();
  await expect.poll(proseWidth).toBe(768);

  await page.evaluate(() => localStorage.setItem("chat-width", "wide"));
  await page.reload();
  await expect.poll(proseWidth).toBe(960);

  await page.goto("/settings");
  await expect(page.getByRole("button", { name: "Narrow", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Full", exact: true }).click();
  await page.goto(url);

  await expect.poll(panelWidthDifference).toBeLessThanOrEqual(1);
  await expect.poll(proseWidth).toBeGreaterThan(960);
  await view.selectOption("dialogue");
  await page.getByRole("button", { name: "Scene art", exact: true }).click();
  await expect.poll(panelWidthDifference).toBeLessThanOrEqual(1);

  await page.setViewportSize({ width: 1280, height: 900 });
  await page.evaluate(() => {
    localStorage.setItem("font-size", "18");
    localStorage.setItem("chat-width", "wide");
  });
  await page.reload();
  await expect.poll(proseWidth).toBe(720);
  const portrait = prose.locator("img");
  const portraitWidth = async () => (await portrait.boundingBox())?.width ?? 0;
  await expect.poll(portraitWidth).toBeGreaterThan(155);
  const widePortrait = await portraitWidth();
  await page.evaluate(() => localStorage.setItem("chat-width", "full"));
  await page.reload();
  await expect.poll(panelWidthDifference).toBeLessThanOrEqual(1);
  await expect.poll(proseWidth).toBeGreaterThan(720);
  await expect.poll(portraitWidth).toBeGreaterThan(widePortrait);
});

test("renders quiet Chronicle turns and shares Chat Style with Interface settings", async ({
  page,
  api,
}) => {
  const tale = api.db.chats[0];
  const history = api.history(tale.id);
  history.push(
    { ...history[0], id: "player-turn", role: "user", content: '"What did you hear?"' },
    { ...history[0], id: "character-turn", content: 'The candle bends in the draft. "Footsteps."' },
  );
  const url = `/chats/${tale.id}`;
  await page.goto(url);
  const player = page.locator('[data-message-id="player-turn"]');
  const reply = page.locator('[data-message-id="character-turn"]');
  const actions = player.getByLabel("Passage actions", { exact: true });
  await expect(player.getByText("You", { exact: true })).toBeVisible();
  await expect(reply).toHaveAttribute("aria-label", tale.character.name);
  await expect(reply.getByText(tale.character.name, { exact: true })).toHaveCount(0);
  await expect(reply.getByRole("button", { name: "Regenerate", exact: true })).toBeVisible();
  const opening = page.locator(`[data-message-id="${history[0].id}"]`);
  await expect(opening.getByText(tale.character.name, { exact: true })).toBeVisible();

  await actions.focus();
  const prose = player.locator(".font-chat");
  await expect(prose).toBeVisible();
  const before = await prose.boundingBox();
  await actions.press("Enter");
  await expect(player.getByRole("button", { name: "Edit", exact: true })).toBeVisible();
  expect(await prose.boundingBox()).toEqual(before);
  await page.keyboard.press("Escape");
  await expect(actions).toBeFocused();
  await expect(player.getByRole("button", { name: "Edit", exact: true })).toHaveCount(0);

  await actions.click();
  await expect(player.getByRole("button", { name: "Edit", exact: true })).toBeVisible();
  await actions.click();

  const persona = api.db.personas.find((item) => item.id !== tale.persona_id)!;
  await page.getByRole("button", { name: "Scene tools", exact: true }).click();
  const tools = page.getByRole("dialog", { name: "Scene tools" });
  await tools.getByRole("button", { name: "Setup", exact: true }).click();
  await tools.getByRole("button", { name: "Persona", exact: true }).click();
  await tools
    .getByRole("button")
    .filter({ has: page.getByText(persona.name, { exact: true }) })
    .click();
  await tools.getByRole("button", { name: "Close", exact: true }).click();
  await expect(page.locator("header").getByText(`Writing as ${persona.name}`)).toBeVisible();
  await expect(player.getByText("You", { exact: true })).toBeVisible();

  await page.goto("/settings");
  const styles = page.getByRole("group", { name: "Chat style", exact: true });
  await expect(styles.getByRole("radio", { name: "Chronicle", exact: true })).toBeChecked();
  await styles.getByRole("radio", { name: "Dialogue", exact: true }).check();
  await page.goto(url);
  const view = page.getByLabel("Reading view");
  await expect(view).toHaveValue("dialogue");
  await expect(reply.getByText(tale.character.name, { exact: true })).toBeVisible();
  await view.selectOption("chronicle");
  const sceneArt = page.getByRole("button", { name: "Scene art", exact: true });
  await sceneArt.click();
  await page.goto("/settings");
  await expect(styles.getByRole("radio", { name: "Chronicle", exact: true })).toBeChecked();
  await expect(page.getByRole("switch", { name: "Scene art", exact: true })).toBeChecked();
  await page.getByRole("switch", { name: "Scene art", exact: true }).uncheck();
  await page.goto(url);
  await expect(sceneArt).toHaveAttribute("aria-pressed", "false");
});

test("changes reading view while preserving the draft and current passage", async ({
  page,
  api,
}) => {
  const history = api.history(api.db.chats[0].id);
  for (let index = 0; index < 8; index++) {
    history.push({
      ...history[0],
      id: `passage-${index}`,
      content: `Passage ${index}. ${"The lantern lights up the archive. ".repeat(16)}`,
    });
  }
  await page.goto(`/chats/${api.db.chats[0].id}`);
  const composer = page.getByPlaceholder("Continue the tale…");
  const passage = page.locator('[data-message-id="passage-3"]');
  await composer.fill("A draft worth keeping.");
  await passage.evaluate((element) => element.scrollIntoView({ block: "start" }));
  await page.getByLabel("Reading view").selectOption("dialogue");
  await expect(composer).toHaveValue("A draft worth keeping.");
  await expect(passage).toBeInViewport();
  expect(await page.evaluate(() => localStorage.getItem("chat-presentation"))).toBe("dialogue");
  expect(api.writes).toHaveLength(0);
});

test("puts suggested replies into a draft and sends only after confirmation", async ({
  page,
  api,
}) => {
  const tale = api.db.chats[0];
  await page.goto(`/chats/${tale.id}`);
  const composer = page.getByRole("textbox", { name: "Continue the tale…" });
  await composer.fill("Is the archive open?");
  await page.getByRole("button", { name: "Suggest replies", exact: true }).click();
  expect(api.writes).toHaveLength(0);
  await page.getByRole("button", { name: "Generate replies", exact: true }).click();
  await page.getByRole("button", { name: "Where does this path lead?" }).click();
  await expect(composer).toHaveValue("Is the archive open?");
  await page.getByRole("button", { name: "Replace draft" }).click();
  await expect(composer).toHaveValue("Where does this path lead?");
  const sends = () => api.writes.filter((write) => write.path === `/api/chats/${tale.id}/messages`);
  expect(sends()).toHaveLength(0);
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByText("The archive opens. Your journey begins.")).toBeVisible();
  expect(sends()).toHaveLength(1);
});

test("keeps artwork local to the selected tale and honors the text-only choice", async ({
  page,
  api,
}) => {
  const [first, second] = api.db.chats;
  await page.goto(`/chats/${first.id}`);
  await page.getByRole("button", { name: "Scene tools" }).click();
  await page.getByRole("button", { name: "Setup", exact: true }).click();
  await page.getByLabel("Scene artwork").selectOption("archive");
  await page.keyboard.press("Escape");
  const artwork = page.locator('img[src*="scene-archive"]');
  await expect(artwork).toHaveCount(1);
  await page.goto(`/chats/${second.id}`);
  await expect(page.getByRole("heading", { name: second.title!, exact: true })).toBeVisible();
  await expect(artwork).toHaveCount(0);
  await page.goto("/");
  await expect(artwork).toBeVisible();
  await page.getByRole("link", { name: "Continue your tale" }).click();
  await page.getByRole("button", { name: "Scene tools" }).click();
  await page.getByRole("button", { name: "Setup", exact: true }).click();
  await page.getByLabel("Scene artwork").selectOption("none");
  await page.keyboard.press("Escape");
  await expect(artwork).toHaveCount(0);
  await expect(page.getByRole("heading", { name: first.title!, exact: true })).toBeVisible();
});

test("opens configuration lists directly from desktop and mobile navigation", async ({ page }) => {
  await page.goto("/");
  const menu = page.getByRole("button", { name: "Menu", exact: true });
  const revealNavigation = async () => {
    if (await menu.isVisible()) await menu.click();
  };

  for (const [name, path, heading] of [
    ["Loadouts", "/loadouts", "Loadouts"],
    ["Templates", "/loadouts?tab=templates", "Prompts"],
    ["Fragments", "/loadouts?tab=fragments", "Prompts"],
    ["Presets", "/loadouts?tab=presets", "Presets"],
    ["Connections", "/connections", "Connections"],
    ["Personas", "/loadouts?tab=personas", "Personas"],
  ]) {
    await revealNavigation();
    await page.getByRole("link", { name, exact: true }).click();
    await expect(page).toHaveURL(path);
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
    if (name === "Personas" || name === "Loadouts" || name === "Presets") {
      await expect(
        page.getByRole("button", { name: /^(Personas|Loadouts|Templates|Fragments|Presets)$/ }),
      ).toHaveCount(0);
    }

    await revealNavigation();
    const navigation = page
      .getByRole("navigation")
      .filter({ has: page.getByRole("link", { name, exact: true }) });
    await expect(navigation.locator('[aria-current="page"]')).toHaveCount(1);
    await expect(navigation.getByRole("link", { name, exact: true })).toHaveAttribute(
      "aria-current",
      "page",
    );
    if (await page.getByRole("dialog", { name: "Menu" }).isVisible())
      await page.keyboard.press("Escape");
  }

  await page.goto("/loadouts?tab=templates");
  await expect(
    page.getByRole("button", { name: /^(Personas|Loadouts|Templates|Fragments|Presets)$/ }),
  ).toHaveText(["Templates", "Fragments"]);
  await expect(
    page.locator("#loadout-tab-action").getByRole("link", { name: "New Template" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Fragments", exact: true }).click();
  await expect(page).toHaveURL("/loadouts?tab=fragments");
  await expect(
    page.locator("#loadout-tab-action").getByRole("link", { name: "New Fragment" }),
  ).toBeVisible();
  await revealNavigation();
  await expect(page.getByRole("link", { name: "Fragments", exact: true })).toHaveAttribute(
    "aria-current",
    "page",
  );

  await page.goto("/workshop");
  await expect(page.getByRole("heading", { name: "Workshop" })).toBeVisible();
});

test("saves a passage, opens it from Bookmarks after reload and removes it", async ({
  page,
  api,
}) => {
  await page.goto(`/chats/${api.db.chats[0].id}`);
  await page.getByLabel("Passage actions", { exact: true }).click();
  await page.getByRole("button", { name: "Bookmark", exact: true }).click();
  await expect(page.getByRole("button", { name: "Remove bookmark" })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Scene tools" }).click();
  await expect(
    page.getByRole("dialog", { name: "Scene tools" }).getByText("Welcome, traveler."),
  ).toBeVisible();
  await page.goto("/bookmarks");
  await page.getByRole("link", { name: "Open passage" }).click();
  const anchor = page.locator("[data-message-id]").first();
  await expect(anchor).toBeFocused();
  await page.goto("/bookmarks");
  await page.getByRole("button", { name: "Remove bookmark" }).click();
  await expect(page.getByRole("link", { name: "Open passage" })).toHaveCount(0);
});

test("anchors a chapter, returns through its index and skips the return recap", async ({
  page,
  api,
}) => {
  const tale = api.db.chats[0];
  await page.addInitScript((id) => {
    if (!localStorage.getItem("tale-last-read")) {
      localStorage.setItem("tale-last-read", JSON.stringify({ [id]: Date.now() - 90_000_000 }));
    }
  }, tale.id);
  await page.goto(`/chats/${tale.id}`);
  await page.getByText("Previously in your tale").click();
  await expect(page.locator("#app").getByText(tale.preview!, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Skip", exact: true }).click();
  await page.getByLabel("Passage actions", { exact: true }).click();
  await page.getByRole("button", { name: "Add chapter" }).click();
  await page.getByLabel("Chapter title").fill("The door");
  await page.getByLabel("Location", { exact: true }).fill("Library");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("heading", { name: "The door" })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Scene tools" }).click();
  await page.getByRole("button", { name: "The door" }).click();
  await expect(page.locator("[data-message-id]").first()).toBeFocused();
  await page.getByLabel("Passage actions", { exact: true }).click();
  await page.getByRole("button", { name: "Edit chapter" }).click();
  await page.getByRole("button", { name: "Remove chapter" }).click();
  await expect(page.getByRole("heading", { name: "The door" })).toHaveCount(0);
});

test("migrates Cinematic and keeps scene art, illustrated turns and history independent", async ({
  page,
  api,
}) => {
  const tale = api.db.chats[0];
  const persona = api.db.personas[0];
  tale.persona_id = persona.id;
  persona.avatar_large = null;
  persona.avatar = null;
  persona.avatar_thumbnail = null;
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript((id) => {
    localStorage.setItem("chat-width", "cozy");
    localStorage.setItem("scene-artwork", JSON.stringify({ [id]: "archive" }));
    if (!localStorage.getItem("chat-presentation"))
      localStorage.setItem("chat-presentation", "cinematic");
  }, tale.id);
  const history = api.history(tale.id);
  history.push(
    { ...history[0], id: "earlier-user", role: "user", content: "I set the candle on the desk." },
    {
      ...history[0],
      id: "latest-user",
      role: "user",
      content: "I look out of the window. The lantern on the gate flickers in the wind. ".repeat(9),
    },
    {
      ...history[0],
      id: "latest-reply",
      content:
        "Snow falls over the courtyard. A thin trail of footprints leads to the door. ".repeat(9),
    },
  );
  await page.goto(`/chats/${tale.id}`);
  const composer = page.getByPlaceholder("Continue the tale…");
  const view = page.getByLabel("Reading view");
  const art = page.getByRole("button", { name: "Scene art", exact: true });
  const stage = page.getByRole("region", { name: "Scene art", exact: true });
  const backdrop = stage.locator('img[src*="scene-archive"]').first();
  const reply = page.locator('[data-message-id="latest-reply"]');
  const player = page.locator('[data-message-id="latest-user"]');
  const prose = reply.locator(".font-chat");
  const width = async () => Math.round((await prose.boundingBox())?.width ?? 0);

  await composer.fill("A draft in the scene.");
  await expect(view).toHaveValue("chronicle");
  await expect(art).toHaveAttribute("aria-pressed", "true");
  await expect(backdrop).toBeVisible();
  expect((await backdrop.boundingBox())!.height).toBeGreaterThan(600);
  await expect(stage.locator('img:not([src*="scene-archive"])')).toHaveCount(2);
  await expect(page.getByText("Welcome, traveler.")).toHaveCount(0);
  await expect.poll(width).toBe(576);

  await view.selectOption("dialogue");
  await expect(stage.locator('img:not([src*="scene-archive"])')).toHaveCount(0);
  await expect(reply.locator("img")).toBeVisible();
  await expect(player.locator("img")).toBeVisible();
  await expect(player.getByText("You", { exact: true })).toBeVisible();
  await expect(player.getByText(`Writing as ${persona.name}`)).toBeVisible();
  await expect.poll(width).toBe(576);
  await expect(player.locator("img")).toHaveAttribute("src", "/portraits/default-persona.webp");
  await expect
    .poll(() => player.locator("img").evaluate((img) => (img as HTMLImageElement).naturalWidth))
    .toBeGreaterThan(0);

  for (const [turn, side] of [
    [player, "left"],
    [reply, "right"],
  ] as const) {
    await expect
      .poll(async () => Math.round((await turn.locator("img").boundingBox())?.width ?? 0))
      .toBe(154);
    const wrapped = await turn.locator(".font-chat").evaluate((content, side) => {
      const portrait = content.querySelector("img")!.getBoundingClientRect();
      const range = document.createRange();
      range.selectNodeContents(content.querySelector("span:not([aria-hidden])")!);
      const lines = Array.from(range.getClientRects());
      const spansPastPortrait = (line: DOMRect) =>
        side === "left" ? line.left < portrait.right - 1 : line.right > portrait.left + 1;
      return {
        alongside: lines.some((line) => line.top < portrait.bottom && !spansPastPortrait(line)),
        beneath: lines.some((line) => line.top >= portrait.bottom && spansPastPortrait(line)),
      };
    }, side);
    expect(wrapped).toEqual({ alongside: true, beneath: true });
    const edgeBlur = await turn
      .locator(".dialogue-portrait")
      .evaluate((portrait) => getComputedStyle(portrait, "::after").backdropFilter);
    expect(edgeBlur).toBe("blur(5px)");
  }

  await page.setViewportSize({ width: 390, height: 844 });
  for (const turn of [reply, player]) {
    await expect
      .poll(async () => Math.round((await turn.locator("img").boundingBox())?.width ?? 0))
      .toBe(104);
  }
  await expect(page.getByRole("button", { name: "Send message" })).toBeInViewport();
  await expect(composer).toHaveValue("A draft in the scene.");
  await art.click();
  await expect(stage).toHaveCount(0);
  await expect(page.getByText("Welcome, traveler.")).toHaveCount(0);
  await page.getByRole("button", { name: "Show history" }).click();
  await expect(page.getByText("Welcome, traveler.")).toBeVisible();
  await art.click();
  const earlierReply = page.locator(`[data-message-id="${history[0].id}"]`);
  const earlierPlayer = page.locator('[data-message-id="earlier-user"]');
  await expect(earlierReply.locator("img")).toBeVisible();
  await expect(earlierPlayer.locator("img")).toBeVisible();
  await expect(earlierPlayer.getByText("You", { exact: true })).toBeVisible();
  await expect(earlierPlayer.getByText(`Writing as ${persona.name}`)).toHaveCount(0);
  await page.getByRole("button", { name: "Focus on exchange" }).click();
  await expect(page.getByText("Welcome, traveler.")).toHaveCount(0);
  expect(api.writes).toHaveLength(0);
});

test("branches from an alternative while preserving the source timeline", async ({ page, api }) => {
  const source = api.db.chats[0];
  const history = api.history(source.id);
  history.push({
    ...history[0],
    id: "source-future",
    role: "user",
    content: "Only the original goes there.",
  });
  await page.goto(`/chats/${source.id}`);
  await page.getByLabel("Passage actions", { exact: true }).first().click();
  await page.getByRole("button", { name: "Branch from here" }).click();
  await page.getByLabel("Name the new timeline").fill("The other door");
  await page.getByRole("combobox", { name: "Alternatives", exact: true }).selectOption("alt-other");
  await page.getByRole("button", { name: "Create timeline" }).click();
  await expect(page.getByText("Branch timeline · The other door")).toBeVisible();
  await expect(page.getByText("A different outcome.", { exact: true })).toBeVisible();
  await expect(page.getByText("Only the original goes there.")).toHaveCount(0);
  await page.reload();
  await expect(page.getByText("A different outcome.", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Open source timeline" }).click();
  await expect(page.getByText("Only the original goes there.")).toBeVisible();
  await expect(page.getByText("Welcome, traveler.", { exact: true })).toBeVisible();
});

test("plays local ambience only on demand and stops it when switching tales", async ({
  page,
  api,
}) => {
  const requestedSounds: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/ambience/")) requestedSounds.push(request.url());
  });
  await page.goto(`/chats/${api.db.chats[0].id}`);
  await page.getByRole("button", { name: "Scene tools" }).click();
  const notes = page.getByRole("dialog", { name: "Scene tools" });
  const play = notes.getByRole("button", { name: "Play ambience", exact: true });
  await expect(play).toBeVisible();
  expect(requestedSounds).toHaveLength(0);
  const playback = page.waitForResponse((response) =>
    response.url().endsWith("/ambience/rain.mp3"),
  );
  await play.click();
  expect((await playback).ok()).toBe(true);
  await expect(notes.getByRole("button", { name: "Stop ambience" })).toBeVisible();
  await notes.getByRole("button", { name: "Mute", exact: true }).click();
  await expect(notes.getByRole("button", { name: "Unmute" })).toBeVisible();
  await page.keyboard.press("Escape");
  if (!(await page.getByRole("complementary", { name: "Active Tales" }).isVisible())) {
    await page.getByRole("button", { name: "Sessions", exact: true }).click();
  }
  const tales = page
    .getByRole("dialog", { name: "Active Tales" })
    .or(page.getByRole("complementary", { name: "Active Tales" }));
  await tales.getByRole("button").filter({ hasText: api.db.chats[1].title! }).click();
  await expect(page.getByRole("button", { name: "Stop ambience" })).toHaveCount(0);
  await page.getByRole("button", { name: "Scene tools" }).click();
  await expect(play).toBeVisible();
  await expect(notes.getByRole("button", { name: "Unmute" })).toBeVisible();
});

test("shows readable persona cards in a responsive grid with visible actions", async ({
  page,
  api,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const sample = api.db.personas[0];
  api.db.personas.push({
    ...sample,
    id: "long-persona",
    name: "A Very Long Name for a Persona with a Longer Backstory",
    description: "A long backstory about a traveler and their companions. ".repeat(12),
    is_default: false,
  });
  for (const width of [320, 390, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/loadouts?tab=personas");
    await expect(page.getByRole("heading", { name: "Personas", exact: true })).toBeVisible();
    const first = page.getByRole("group", { name: sample.name, exact: true });
    const second = page.getByRole("group", { name: api.db.personas[1].name, exact: true });
    await expect(first.getByRole("button", { name: "Edit Persona", exact: true })).toBeVisible();
    await expect(second.getByRole("button", { name: "Set as default" })).toBeVisible();
    await expect(second.getByRole("button", { name: "Delete", exact: true })).toBeVisible();
    const cards = page.locator("main ul").filter({ has: first }).getByRole("group");
    await expect
      .poll(() =>
        cards.evaluateAll((elements) => {
          const [left, middle, next] = elements
            .slice(0, 3)
            .map((element) => element.getBoundingClientRect());
          if (!left || !middle || !next) return "loading";
          if (middle.top > left.bottom) return "stacked";
          if (
            Math.abs(left.top - middle.top) < 2 &&
            middle.left > left.right &&
            next.top > left.bottom
          )
            return "two columns";
          return "partial grid";
        }),
      )
      .toBe(width === 1440 ? "two columns" : "stacked");
    expect((await first.boundingBox())!.height).toBeGreaterThanOrEqual(105);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  }
  const edit = page
    .getByRole("group", { name: sample.name, exact: true })
    .getByRole("button", { name: "Edit Persona", exact: true });
  await edit.press("Enter");
  await expect(page.getByRole("dialog", { name: "Edit Persona" })).toBeVisible();
});
