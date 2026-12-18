const { test, expect } = require("@playwright/test");

test.use({ baseURL: process.env.BASE_URL || "http://127.0.0.1:8765", headless: true });

test("Fasit vises bare for eksempelets eget regelverk", async ({ page }) => {
  // Keep the real example list. Never forward a model request.
  let submitted;
  await page.route("**/api/**", route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/gap") {
      submitted = request.postDataJSON();
      return route.fulfill({ json: { job: "fixture" } });
    }
    if (path === "/api/gap/fixture") {
      return route.fulfill({ json: {
        status: "done", total: 1, progress: 1, findings: [],
        report: { handbook: submitted.example }, scores: { accuracy: 1, gap_recall: 1 }
      } });
    }
    return request.method() === "GET" ? route.continue() : route.abort();
  });
  await page.goto("/");
  const sources = page.locator("#sources");
  const hms = sources.getByRole("checkbox", { name: /^HMS/ });
  const privacy = sources.getByRole("checkbox", { name: /^Personvern/ });
  await expect(hms).toBeChecked();
  await expect(privacy).toBeVisible();
  const books = page.locator("#source");
  for (const id of ["E", "F"]) {
    await expect(books.locator('option[value="' + id + '"]')).toContainText("Personvern");
  }
  const preview = page.locator("#exampleScores");
  const scores = page.locator("#scores");
  await books.selectOption("E");
  await expect(privacy).toBeChecked();
  await expect(hms).not.toBeChecked();
  await expect(preview).toBeVisible();
  await expect(preview).toContainText("Dekket 16");
  await page.locator("#run").click();
  await expect(scores).toBeVisible();
  expect(submitted).toEqual({ example: "E", sources: ["personvern"] });
  await hms.check();
  await expect(preview).toBeHidden();
  await expect(scores).toBeHidden();
  await books.selectOption("A");
  await expect(hms).toBeChecked();
  await expect(privacy).not.toBeChecked();
  await expect(preview).toBeVisible();
  await expect(preview).toContainText("Fasit for HMS");
  await page.locator("#run").click();
  await expect(scores).toBeVisible();
  expect(submitted).toEqual({ example: "A", sources: ["hms"] });
});
