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

test("upload → stems → karaoke export (MP3 download)", async ({ page }) => {
  await uploadAndOpen(page);
  await page.getByRole("link", { name: "🎤 Karaoke" }).click();
  const best = page.getByRole("button", { name: /Voice \+ Music \(best quality\)/ });
  await expect(best.or(page.getByText("Done. The music without the voice is ready."))).toBeVisible();
  if (await best.isVisible()) await best.click();
  await expect(page.getByText("Done. The music without the voice is ready.")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Higher" }).click();
  await page.getByRole("button", { name: "Higher" }).click();
  await expect(page.getByText("Up 2", { exact: true })).toBeVisible();
  await page.getByRole("slider", { name: "Guide voice" }).fill("10");
  await page.getByRole("button", { name: /Make karaoke/ }).click();
  const link = page.getByTestId("karaoke-download");
  await expect(link).toBeVisible({ timeout: 90_000 });
  const [download] = await Promise.all([page.waitForEvent("download"), link.click()]);
  expect(download.suggestedFilename()).toMatch(/\.mp3$/);
  const size = (await (await download.createReadStream()).toArray()).reduce((a, b) => a + b.length, 0);
  expect(size).toBeGreaterThan(100_000);
});

test("lyrics: paste and tap to sync", async ({ page }) => {
  await uploadAndOpen(page);
  await page.getByRole("link", { name: "🎤 Karaoke" }).click();
  const box = page.getByRole("textbox", { name: "Lyrics" });
  await expect(box.or(page.getByRole("button", { name: /Tap to sync/ }))).toBeVisible();
  if (await box.isVisible()) {
    await box.fill("First line\nSecond line");
    await page.getByRole("button", { name: "Save lyrics" }).click();
  }
  await page.getByRole("button", { name: /Tap to sync/ }).click();
  await page.getByRole("button", { name: "Play" }).click();
  await page.waitForTimeout(700);
  await page.getByTestId("tap").click();
  await page.waitForTimeout(700);
  await page.getByTestId("tap").click();
  await expect(page.getByText("All done! 🎉")).toBeVisible();
  const lrc = await page.request.get(page.url().replace(/\/song\/([^/]+).*/, "/api/songs/$1/lyrics.lrc"));
  expect(await lrc.text()).toMatch(/\[00:0\d\.\d\d\]Second line/);
});

test("swaras: write, switch script, correct a swara, download", async ({ page }) => {
  test.setTimeout(180_000);
  await uploadAndOpen(page);
  const best = page.getByRole("button", { name: /Voice \+ Music \(best quality\)/ });
  await expect(best.or(page.getByText("🎤 Voice"))).toBeVisible();
  if (await best.isVisible()) await best.click();
  await expect(page.getByText("🎤 Voice")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("link", { name: /Swaras/ }).click();
  await page.getByLabel("Raga or scale").selectOption("mela:29");
  await page.getByRole("button", { name: /Write the swaras/ }).click();
  const notation = page.getByTestId("swara-notation");
  await expect(notation).toBeVisible({ timeout: 150_000 });
  await expect(page.getByText("Auto draft: please check by ear.").first()).toBeVisible();
  await expect(page.getByText(/only suggestions/)).toBeVisible();
  await expect(page.getByTestId("pitch-contour")).toBeVisible();
  await expect(notation).toContainText("||");

  await page.getByLabel("Script").selectOption("tamil");
  await expect(notation).toContainText("ஸ");

  await notation.locator("button:not([disabled])").first().click();
  await expect(page.getByText("Correct this swara:")).toBeVisible();
  await page.getByRole("button", { name: /Higher octave/ }).click();
  await expect(page.getByText("with your corrections")).toBeVisible();

  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: /Text/ }).click()]);
  expect(download.suggestedFilename()).toMatch(/swaras\.txt$/);
  const text = Buffer.concat(await (await download.createReadStream()).toArray()).toString("utf-8");
  expect(text).toContain("Auto draft");
  expect(text).toContain("||");
});

test("every page fits the screen width (no sideways scrolling)", async ({ page }) => {
  await uploadAndOpen(page);
  const songUrl = page.url().replace(/\/$/, "");
  const pages = ["/", "/settings", "/models", songUrl, `${songUrl}/key`, `${songUrl}/karaoke`, `${songUrl}/sheet`, `${songUrl}/swaras`];
  for (const url of pages) {
    await page.goto(url);
    await page.waitForLoadState("networkidle");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, url).toBeLessThanOrEqual(1);
  }
  await page.goto("/settings");
  await page.getByLabel("Script for swaras").selectOption("malayalam");
  await page.goto(`${songUrl}/swaras`);
  await page.getByRole("button", { name: /Write the swaras/ }).waitFor();
  expect(await page.evaluate(() => localStorage.getItem("swaraScript"))).toBe('"malayalam"');
});
