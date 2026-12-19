const { test, expect } = require("@playwright/test");

// The static demo in site/, served as plain files: python -m http.server 8766 -d site
test.use({ baseURL: process.env.DEMO_URL || "http://127.0.0.1:8766", headless: true });

test("Demoen viser personvern-eksemplene og GDPR-spørsmålene", async ({ page }) => {
  await page.route("**/api/**", route => route.abort());
  await page.goto("./");
  await expect(page.locator("#mode")).toHaveText("Demo");
  await expect(page.locator("#banner")).toContainText("employee privacy");
  const books = page.locator("#source");
  for (const id of ["A", "B", "C", "E", "F"]) {
    await expect(books.locator('option[value="' + id + '"]')).toHaveCount(1);
  }
  for (const id of ["E", "F"]) {
    await books.selectOption(id);
    await expect(books.locator('option[value="' + id + '"]')).toContainText("Personvern");
    await expect(page.locator("#progress")).toContainText("Kameraovervåking:");
    await expect(page.locator("#progress")).not.toContainText("Særlig fare");
    await expect(page.locator("#scores")).toContainText("Andel avvik funnet");
    await expect(page.locator("#rows > *")).toHaveCount(28);
  }
  await books.selectOption("A");
  await expect(page.locator("#progress")).toContainText("Særlig fare for liv eller helse");

  await page.locator("#askTab").click();
  await expect(page.locator("#questionCount")).toHaveText("130 spørsmål");
  const q = page.locator("#questions details").filter({ hasText: "q101 ·" });
  await expect(q).toHaveCount(1);
  await q.locator("summary").click();
  await expect(q).toContainText("Modellsvar");
  await expect(q).toContainText("Fasit");
  await page.locator("#split").selectOption("test");
  await expect(page.locator("#questionCount")).toHaveText("40 spørsmål");
});
