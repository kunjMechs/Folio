import { test, expect } from "@playwright/test";
test("live Gemini · synthetic crop", async ({ page }) => {
  test.skip(process.env.FOLIO_LIVE !== "1", "Explicit opt-in only");
  test.setTimeout(150000);
  await page.goto("/");
  await expect(page.getByText("Socket cap screw").first()).toBeVisible({
    timeout: 15000,
  });
  await page.getByText("Import", { exact: true }).click();
  await page.getByLabel("Project", { exact: true }).fill("Tolerance check");
  await page
    .getByLabel("First revision")
    .setInputFiles("../samples/Scan-B.png");
  await page.getByText("Analyze drawings").click();
  await page
    .getByText(/Ø12 ±0.05/)
    .first()
    .click();
  page.once("dialog", (d) => d.accept());
  const reply = page.waitForResponse((r) => r.url().includes("/api/vision/"), {
    timeout: 130000,
  });
  await page.getByText("Suggest from crop · cloud").click();
  expect((await reply).status()).toBe(200);
  await expect(page.getByText(/Unverified · [Ø⌀]12\s*±\s*0.05/)).toBeVisible();
  await page.screenshot({ path: "../.work/vision-preview.png" });
});
test("live Gemini · public valve table with explicit opt-in", async ({
  page,
}) => {
  test.skip(
    process.env.FOLIO_TABLE_LIVE !== "1",
    "Requires tools/valve.py and explicit opt-in",
  );
  test.setTimeout(180000);
  await page.goto("/");
  await expect(page.getByText("Socket cap screw").first()).toBeVisible({
    timeout: 15000,
  });
  await page.getByText("Import", { exact: true }).click();
  await page.getByLabel("Project", { exact: true }).fill("Valve review");
  await page
    .getByLabel("First revision")
    .setInputFiles("../.work/industry/Valve-p106.pdf");
  await page.getByText("Analyze drawings").click();
  await page.getByRole("button", { name: "BOM", exact: true }).click();
  page.once("dialog", (d) => d.accept());
  const reply = page.waitForResponse((r) => r.url().includes("/api/table/"), {
    timeout: 160000,
  });
  await page.getByText("Check table with Gemini").click();
  const r = await reply;
  expect(r.status()).toBe(200);
  const results = Object.values(await r.json()) as any[];
  expect(results).toHaveLength(20);
  console.log(
    "Item numbers matched",
    results.filter((v, i) => String(i + 1) === v.item).length,
    "of 20",
  );
  console.log(
    "Quantities matched",
    results.filter(
      (v, i) =>
        v.qty ===
        ([4, 5].includes(i + 1) ? "4" : [17, 18].includes(i + 1) ? "9" : "1"),
    ).length,
    "of 20",
  );
  await page
    .getByText(/Gemini ·/)
    .first()
    .click();
  await page.getByText("Copy to draft").click();
  await expect(page.getByLabel("Qty", { exact: true })).toHaveValue(
    results[0].qty,
  );
  await page.getByLabel("Close", { exact: true }).click();
  await page.getByText("History", { exact: true }).click();
  await expect(
    page.getByText("Saved corrections will appear here."),
  ).toBeVisible();
});
