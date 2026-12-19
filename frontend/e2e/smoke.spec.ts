import { expect, test } from "@playwright/test";
import path from "node:path";

const SONG = path.resolve(process.cwd(), "../data/test_audio/toy_song.wav");

test("upload a song and see it in the library", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("file-input").setInputFiles(SONG);
  await expect(page.getByRole("heading", { name: "toy_song" }).first()).toBeVisible({ timeout: 30_000 });
});
