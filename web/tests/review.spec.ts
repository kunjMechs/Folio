import { test, expect } from "@playwright/test";
test("demo review", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Socket cap screw").first()).toBeVisible({
    timeout: 10000,
  });
  await page.waitForLoadState("networkidle");
  expect(
    await page
      .locator(".paper img")
      .evaluateAll((imgs) =>
        imgs.every((i) => (i as HTMLImageElement).naturalWidth > 0),
      ),
  ).toBeTruthy();
  await page.screenshot({ path: "../.work/demo.png" });
  await page.getByRole("button", { name: "BOM", exact: true }).click();
  await page.getByText("Socket cap screw").first().click();
  await page.getByLabel("Qty", { exact: true }).fill("8");
  await page.getByText("Save correction").click();
  await page.reload();
  await page.getByText("History", { exact: true }).click();
  await expect(page.getByText(/Qty.*8/i)).toBeVisible();
});
test("single input and optional model", async ({ page }) => {
  await page.goto("/");
  await page.getByText("Import", { exact: true }).click();
  await page.getByLabel("Project", { exact: true }).fill("Check single");
  await page
    .getByLabel("First revision")
    .setInputFiles("../samples/Fixture-A.pdf");
  await page.getByText("Analyze drawings").click();
  await expect(page.getByText("Drawing fields")).toBeVisible();
  await expect(page.getByText(/FP-120 · Vector/)).toBeVisible();
  await page.getByText("STEP", { exact: true }).click();
  await page.getByLabel("STEP file").setInputFiles("../samples/Plate-B.step");
  await expect(page.getByText(/120 × 60 × 10|requires FreeCAD/)).toBeVisible();
});
test("confirm pairing and register translated overlay", async ({ page }) => {
  await page.goto("/");
  await page.getByText("Import", { exact: true }).click();
  await page.getByLabel("Project", { exact: true }).fill("Shift control");
  await page
    .getByLabel("First revision")
    .setInputFiles("../samples/Scan-A.png");
  await page
    .getByLabel("Second revision (optional)")
    .setInputFiles("../samples/Shifted.png");
  await page.getByText("Analyze drawings").click();
  await expect(
    page.getByText("0 visual · 0 record changes", { exact: false }),
  ).toBeVisible({
    timeout: 12000,
  });
  await expect(page.getByAltText("Earlier revision")).toHaveCSS(
    "transform",
    /matrix/,
  );
  await page.getByText("Import", { exact: true }).click();
  await page.getByLabel("Project", { exact: true }).fill("Manual pairing");
  await page.getByLabel("First revision").setInputFiles("../samples/Mixed.pdf");
  await page
    .getByLabel("Second revision (optional)")
    .setInputFiles("../samples/Heldout.pdf");
  await page.getByText("Analyze drawings").click();
  await page.getByText("Confirm pair").click({ timeout: 6000 });
});
