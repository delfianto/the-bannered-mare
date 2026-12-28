import { expect, test } from "@playwright/test";

const TINY_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

test("persists character, profile, and streamed tale through FastAPI and PostgreSQL", async ({
  page,
  request,
}) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));

  // Confirm live discovery through the seeded LM Studio provider -> fake server.
  const providersRes = await request.get("/api/providers");
  expect(providersRes.ok()).toBe(true);
  const providersData = (await providersRes.json()) as {
    items: { id: string; provider_type: string }[];
  };
  const lmstudio = providersData.items.find((p) => p.provider_type === "lmstudio");
  expect(lmstudio).toBeDefined();

  const availableRes = await request.get(`/api/providers/${lmstudio!.id}/models/available`);
  expect(availableRes.ok()).toBe(true);
  const availableData = (await availableRes.json()) as {
    models: { identifier: string; state: string }[];
  };
  expect(availableData.models).toEqual(
    expect.arrayContaining([
      expect.objectContaining({ identifier: "smoke-model", state: "loaded" }),
    ]),
  );

  // Register a model routed to the fake LM Studio provider and create a default loadout.
  const familiesRes = await request.get("/api/model-families?limit=100");
  expect(familiesRes.ok()).toBe(true);
  const familiesData = (await familiesRes.json()) as {
    items: { id: string; provider_types: string[] }[];
  };
  const compatibleFamily = familiesData.items.find((f) => f.provider_types.includes("lmstudio"));
  expect(compatibleFamily).toBeDefined();

  const modelRes = await request.post("/api/models", {
    data: {
      display_name: "Smoke Test Model",
      model_family_id: compatibleFamily!.id,
      enabled: true,
      routes: [{ provider_id: lmstudio!.id, model_identifier: "smoke-model", enabled: true }],
    },
  });
  expect(modelRes.ok()).toBe(true);
  const createdModel = (await modelRes.json()) as { id: string };

  const profileRes = await request.post("/api/profiles/", {
    data: {
      name: "Smoke Loadout",
      model_id: createdModel.id,
      is_default: true,
    },
  });
  expect(profileRes.ok()).toBe(true);

  // Create a character with a real PNG upload through the UI and confirm reload persistence.
  await page.goto("/characters/create");
  await page.getByPlaceholder("Isolde Fenwick").fill("Smoke Keeper");
  await page.locator('input[type="file"]').first().setInputFiles({
    name: "portrait.png",
    mimeType: "image/png",
    buffer: TINY_PNG,
  });
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page).toHaveURL(/\/characters$/);
  await expect(page.getByText("Smoke Keeper")).toBeVisible();

  await page.reload();
  await expect(page.getByText("Smoke Keeper")).toBeVisible();

  // Start a tale from the character detail page and stream a real reply end-to-end.
  await page.getByText("Smoke Keeper").click();
  await expect(page).toHaveURL(/\/characters\/[^/]+$/);
  await page.getByRole("button", { name: "Start Tale" }).click();
  await expect(page).toHaveURL(/\/chats\/[^/]+$/);

  await page.locator("textarea").fill("Hail, keeper!");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByText("Hail, keeper!")).toBeVisible();
  await expect(page.getByText("The tavern door creaks open.")).toBeVisible();

  // Reload and confirm PostgreSQL persisted both messages.
  await page.reload();
  await expect(page.getByText("Hail, keeper!")).toBeVisible();
  await expect(page.getByText("The tavern door creaks open.")).toBeVisible();
  expect(pageErrors).toEqual([]);
});
