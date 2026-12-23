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

test("add missed evidence and reopen the source from history", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByText("Import", { exact: true }).click();
  await page.getByLabel("Project", { exact: true }).fill("Manual notes");
  await page
    .getByLabel("First revision")
    .setInputFiles("../samples/Fixture-A.pdf");
  await page.getByText("Analyze drawings").click();
  await expect(page.getByText(/FP-120 · Vector/)).toBeVisible();
  await page
    .getByRole("button", { name: "Add field" })
    .click({ timeout: 2500 });
  const paper = (await page.locator(".paper").boundingBox())!;
  await page.mouse.move(
    paper.x + paper.width * 0.87,
    paper.y + paper.height * 0.116,
  );
  await page.mouse.down();
  await page.mouse.move(
    paper.x + paper.width * 0.916,
    paper.y + paper.height * 0.18,
  );
  await page.mouse.up();
  await page.getByLabel("Text", { exact: true }).fill("Balloon 2");
  await page.getByRole("button", { name: "Save observation" }).click();
  await expect(page.getByText(/Balloon 2 · Manual/)).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "History", exact: true }).click();
  await expect(page.locator("article")).toContainText("Fixture-A.pdf · page 1");
  await page.getByRole("button", { name: "View source" }).first().click();
  await expect(page.getByAltText("Original source region")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("reject both revisions when the second input is invalid", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByText("Import", { exact: true }).click();
  await page.getByLabel("Project", { exact: true }).fill("Rejected pair");
  await page
    .getByLabel("First revision")
    .setInputFiles("../samples/Fixture-A.pdf");
  await page.getByLabel("Second revision (optional)").setInputFiles({
    name: "empty.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.alloc(0),
  });
  await page.getByText("Analyze drawings").click();
  await expect(page.getByText(/empty file/i)).toBeVisible({ timeout: 3000 });
  expect(await (await page.request.get("/api/projects")).json()).not.toContain(
    "Rejected pair",
  );
});

test("clear setup guidance when OCR is unavailable", async ({ page }) => {
  await page.route("**/api/health", (route) =>
    route.fulfill({ json: { ocr: false, jobs: {}, vision_configured: false } }),
  );
  await page.goto("/");
  await expect(page.getByText(/Install Tesseract/)).toBeVisible({
    timeout: 2500,
  });
  await page.getByRole("button", { name: "BOM", exact: true }).click();
  await page.getByText("Socket cap screw").first().click();
  await expect(page.getByText(/Set GEMINI_API_KEY/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Save correction" }),
  ).toBeEnabled();
});

test("compare using filters, sheet navigation, keyboard and focus mode", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .getByLabel("Projects", { exact: true })
    .selectOption({ label: "Fixture plate" });
  await expect(page.getByText("4 visual · 6 record changes")).toBeVisible();
  await page
    .getByRole("button", { name: "Geometry", exact: true })
    .click({ timeout: 2500 });
  await expect(page.locator(".mark")).toHaveCount(4);
  await page.keyboard.press("ArrowDown");
  await expect(page.locator(".chosen")).toHaveCount(1);
  await page.keyboard.press("ArrowDown");
  await expect(page.locator(".chosen")).toHaveAttribute("title", /Moved/);
  await page.getByRole("button", { name: "All changes", exact: true }).click();
  await page.getByRole("button", { name: "Next sheet" }).click();
  await expect(page.getByLabel("Sheet 0", { exact: true })).toHaveValue("1");
  await page.getByRole("button", { name: "Previous sheet" }).click();
  await page.getByRole("button", { name: "Focus drawing" }).click();
  await expect(page.locator("aside")).not.toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("aside")).toBeVisible();
  await page.getByRole("button", { name: "Paper view" }).click();
  await expect(page.locator(".stage")).not.toHaveClass(/blueprint/);
  await page.getByRole("button", { name: "Blueprint view" }).click();
  await expect(page.locator(".stage")).toHaveClass(/blueprint/);
});
test("compact screens retain access to comparison, uploads and export", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 760 });
  await page.goto("/");
  await page
    .getByLabel("Projects", { exact: true })
    .selectOption({ label: "Fixture plate" });
  await expect(page.getByText("4 visual · 6 record changes")).toBeVisible();
  await page.getByRole("button", { name: "Split", exact: true }).click();
  await expect(page.locator(".paper")).toHaveCount(2);
  await page.getByRole("button", { name: "Export", exact: true }).click();
  await expect(page.getByRole("dialog").getByRole("link")).toHaveCount(3);
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Import", exact: true }).click();
  await expect(page.getByLabel("First revision")).toBeAttached();
  await expect(page.getByRole("dialog")).toHaveAccessibleName(
    "Import drawings",
  );
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
});

test("trace a difference to both sources without losing context", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .getByLabel("Projects", { exact: true })
    .selectOption({ label: "Fixture plate" });
  await page.getByText("Moved feature", { exact: true }).click();
  await expect(
    page.getByRole("region", { name: "Source comparison" }),
  ).toBeVisible({ timeout: 1800 });
  await page.getByRole("button", { name: "Split", exact: true }).click();
  await expect(page.locator(".chosen")).toHaveCount(2);
  await page.getByRole("button", { name: "Records", exact: true }).click();
  await page.getByText("Socket cap screw", { exact: true }).first().click();
  await page
    .getByRole("button", { name: "Review source", exact: true })
    .click();
  await expect(page.getByLabel("Qty", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(".row.selected")).toContainText("Socket cap screw");
  await page.getByRole("button", { name: "BOM", exact: true }).click();
  await page.getByLabel("Filter", { exact: true }).fill("xyzzy");
  await expect(page.getByText(/No matches/)).toBeVisible();
  await expect(page.locator(".mark")).toHaveCount(0);
});
test("overlay strength, keyboard focus and reversible viewing", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .getByLabel("Projects", { exact: true })
    .selectOption({ label: "Fixture plate" });
  await page.getByText("4 visual · 6 record changes").waitFor();
  const slider = page.getByRole("slider", { name: "Revision A opacity" });
  await slider.fill("0", { timeout: 2000 });
  await expect(page.getByAltText("Earlier revision")).toHaveCSS("opacity", "0");
  await slider.fill("50");
  await page.getByRole("button", { name: "Toggle highlights" }).click();
  await expect(page.locator(".mark")).toHaveCount(0);
  await page.getByRole("button", { name: "Zoom in" }).click();
  await expect(page.getByText("125%", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Fit drawing" }).click();
  await expect(page.getByText("100%", { exact: true })).toBeVisible();
  const button = page.getByRole("button", { name: "Import", exact: true });
  await button.focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("button", { name: "Close", exact: true }),
  ).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(button).toBeFocused();
});
