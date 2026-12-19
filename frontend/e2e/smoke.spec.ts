import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

const SONG = path.resolve(process.cwd(), "../data/test_audio/toy_song.wav");

async function uploadAndOpen(page: Page) {
  await page.goto("/");
  await page.getByTestId("file-input").setInputFiles(SONG);
  await expect(page.getByRole("heading", { name: "toy_song" }).first()).toBeVisible({ timeout: 30_000 });
  await page.getByRole("link", { name: "Open toy_song" }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: "toy_song" })).toBeVisible();
}

test("upload → separate stems → mixer plays", async ({ page }) => {
  await uploadAndOpen(page);
  const best = page.getByRole("button", { name: /Voice \+ Music \(best quality\)/ });
  await expect(best.or(page.getByText("🎤 Voice"))).toBeVisible();
  if (await best.isVisible()) await best.click();
  await expect(page.getByText("🎤 Voice")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("🎻 Music (no voice)")).toBeVisible();
  await page.getByRole("button", { name: "Play" }).click();
  await expect(page.getByRole("button", { name: "Pause" })).toBeVisible();
  await page.waitForTimeout(600);
  const t = await page.locator("span.font-mono").first().textContent();
  expect(t).toMatch(/^0:0[0-9] \/ 0:08$/);
  await page.getByRole("button", { name: "Pause" }).click();
});
