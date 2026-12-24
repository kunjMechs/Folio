import { test, expect, Page } from "@playwright/test";

const tab = (page: Page, name: string) =>
  page.getByRole("tab", { name: new RegExp("^" + name) });
const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });
const row = (page: Page, text: string | RegExp) =>
  page.locator("tr.row").filter({ hasText: text });
async function openExample(page: Page) {
  await page.goto("/");
  await page
    .getByLabel("Projects", { exact: true })
    .selectOption({ label: "Fixture plate" });
  await expect(tab(page, "Changes")).toContainText("10", { timeout: 10000 });
}
async function importFiles(
  page: Page,
  project: string,
  first: string,
  second?: string,
) {
  await button(page, "Import").click();
  await page.getByLabel("Project", { exact: true }).fill(project);
  await page.getByLabel("First revision").setInputFiles("../samples/" + first);
  if (second)
    await page
      .getByLabel("Second revision (optional)")
      .setInputFiles("../samples/" + second);
  await button(page, "Analyze drawings").click();
}
async function correct(page: Page, values: Record<string, string>) {
  await button(page, "Correct value").click();
  for (const [label, value] of Object.entries(values))
    await page.getByLabel(label, { exact: true }).fill(value);
  await button(page, "Save correction").click();
}

test("demo review", async ({ page }) => {
  await page.goto("/");
  await expect(row(page, "Socket cap screw").first()).toBeVisible({
    timeout: 10000,
  });
  await page.waitForLoadState("networkidle");
  await expect
    .poll(() =>
      page
        .locator(".ink img")
        .evaluateAll(
          (imgs) =>
            imgs.length === 2 &&
            imgs.every((i) => (i as HTMLImageElement).naturalWidth > 0),
        ),
    )
    .toBeTruthy();
  await page.screenshot({ path: "../.work/demo.png" });
  await tab(page, "BOM").click();
  await row(page, "Socket cap screw").click();
  // The form opens in the properties panel, not in a dialog.
  await button(page, "Correct value").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button(page, "Save correction").click();
  await expect(page.getByRole("alert")).toContainText("all required");
  await page.getByLabel("Qty", { exact: true }).fill("8");
  await page.getByLabel("Reviewer", { exact: true }).fill("R. Mehta");
  await page.getByLabel("Reason", { exact: true }).fill("Counted on the print");
  await button(page, "Save correction").click();
  await expect(row(page, "Socket cap screw")).toContainText("Corrected");
  await page.reload();
  await tab(page, "History").click();
  await expect(row(page, "R. Mehta")).toContainText(/qty.*8/);
});

test("single input and optional model", async ({ page }) => {
  await page.goto("/");
  await importFiles(page, "Check single", "Fixture-A.pdf");
  await expect(tab(page, "Fields")).toHaveAttribute("aria-selected", "true");
  await expect(tab(page, "Changes")).toHaveCount(0);
  await expect(row(page, "FP-120").first()).toContainText("Vector");
  await button(page, "STEP").click();
  await page.getByLabel("STEP file").setInputFiles("../samples/Plate-B.step");
  await expect(page.getByText(/120 × 60 × 10|requires FreeCAD/)).toBeVisible();
});

test("confirm pairing and register translated overlay", async ({ page }) => {
  await page.goto("/");
  await importFiles(page, "Shift control", "Scan-A.png", "Shifted.png");
  await expect(page.getByText("No changes detected")).toBeVisible({
    timeout: 12000,
  });
  await button(page, "Overlay").click();
  // Revision A is drawn in B's frame, so the shifted scan coincides.
  await expect(page.locator(".sheet .frame")).toHaveCSS("transform", /matrix/);
  await expect(page.locator(".sheet .frame")).not.toHaveCSS(
    "transform",
    "matrix(1, 0, 0, 1, 0, 0)",
  );
  await importFiles(page, "Manual pairing", "Mixed.pdf", "Heldout.pdf");
  await button(page, "Confirm pair").click({ timeout: 8000 });
  await expect(button(page, "Confirm pair")).toHaveCount(0);
  await expect(page.locator("#sheet")).not.toContainText("confirm pair");
});

test("add missed evidence and reopen the source from history", async ({
  page,
}) => {
  await page.goto("/");
  await importFiles(page, "Manual notes", "Fixture-A.pdf");
  await expect(row(page, "FP-120").first()).toBeVisible();
  await button(page, "Add field").click({ timeout: 2500 });
  const paper = (await page.locator(".world").boundingBox())!;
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
  await page.getByLabel("Reviewer", { exact: true }).fill("R. Mehta");
  await page.getByLabel("Reason", { exact: true }).fill("Missed balloon");
  await button(page, "Save observation").click();
  await expect(row(page, "Balloon 2")).toContainText("Manual");
  await page.reload();
  await tab(page, "History").click();
  await expect(row(page, "Balloon 2")).toContainText("Fixture-A.pdf · page 1");
  await button(page, "View source").first().click();
  await expect(page.getByAltText("Original source region")).toBeVisible();
  await expect(row(page, "Balloon 2")).toHaveClass(/sel/);
  await page.keyboard.press("Escape");
  await expect(page.locator("tr.sel")).toHaveCount(0);
});

test("reject both revisions when the second input is invalid", async ({
  page,
}) => {
  await page.goto("/");
  await button(page, "Import").click();
  await page.getByLabel("Project", { exact: true }).fill("Rejected pair");
  await page
    .getByLabel("First revision")
    .setInputFiles("../samples/Fixture-A.pdf");
  await page.getByLabel("Second revision (optional)").setInputFiles({
    name: "empty.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.alloc(0),
  });
  await button(page, "Analyze drawings").click();
  await expect(page.getByRole("alert")).toContainText(/empty file/i, {
    timeout: 3000,
  });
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
  await tab(page, "BOM").click();
  await row(page, "Socket cap screw").click();
  await button(page, "Correct value").click();
  await expect(page.getByText(/Set GEMINI_API_KEY/)).toBeVisible();
  await expect(button(page, "Save correction")).toBeEnabled();
});

test("compare with keyboard, sheet navigation, boxes and the splitter", async ({
  page,
}) => {
  await openExample(page);
  // Split view: 8 boxes on A (one removed, one moved, six records), 9 on B.
  await expect(page.locator(".pin")).toHaveCount(17);
  await page.keyboard.press("ArrowDown");
  await expect(page.locator("tr.sel")).toContainText("Removed");
  await expect(page.locator(".pin.sel")).toHaveCount(1);
  await page.keyboard.press("ArrowDown");
  await expect(page.locator("tr.sel")).toContainText("Moved");
  await expect(page.locator(".pin.sel")).toHaveCount(2);
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("region", { name: "Source comparison" }),
  ).toBeFocused();
  await expect(page.locator(".zoomv")).not.toHaveText("100%");
  await page.keyboard.press("f");
  await expect(page.locator(".zoomv")).toHaveText("100%");
  await page.keyboard.press("o");
  await expect(button(page, "Overlay")).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".pane")).toHaveCount(1);
  await page.locator("#sheet").selectOption({ index: 1 });
  await expect(page.locator("#sheet")).toContainText("02 · 5 changes");
  await expect(tab(page, "Changes")).toContainText("5");
  await page.locator("#sheet").selectOption({ index: 0 });
  await button(page, "Boxes").click();
  await expect(page.locator(".pin")).toHaveCount(0);
  await button(page, "Boxes").click();
  const grid = page.locator(".gridpane");
  const before = (await grid.boundingBox())!.height;
  await page.getByRole("separator").focus();
  await page.keyboard.press("ArrowUp");
  expect((await grid.boundingBox())!.height).toBe(before + 24);
});

test("compact screens retain access to comparison, uploads and export", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 760 });
  await openExample(page);
  await button(page, "Split").click();
  await expect(page.locator(".world")).toHaveCount(2);
  await row(page, /DetectedMoved/).click();
  await expect(page.getByAltText(/Source region/)).toHaveCount(2);
  await button(page, "Export report").click();
  await expect(page.getByRole("dialog").getByRole("link")).toHaveCount(3);
  await page.keyboard.press("Escape");
  await button(page, "Import").click();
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
  await openExample(page);
  await row(page, /DetectedMoved/).click();
  const sources = page.getByRole("region", { name: "Source comparison" });
  await expect(sources).toBeVisible({ timeout: 1800 });
  await expect(sources).toContainText("Fixture-A.pdf · page 1");
  await expect(sources).toContainText("Fixture-B.pdf · page 2");
  await expect(page.locator(".pin.sel")).toHaveCount(2);
  // A box on the drawing selects the same change in the grid.
  await page.getByRole("button", { name: /Locate 9 .* on B/ }).click();
  await expect(page.locator("tr.sel")).toContainText("Socket cap screw");
  await button(page, "Correct value").click();
  await expect(page.getByLabel("Qty", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("form.corr")).toHaveCount(0);
  await expect(page.locator("tr.sel")).toContainText("Socket cap screw");
  await tab(page, "BOM").click();
  await page.getByLabel("Filter", { exact: true }).fill("xyzzy");
  await expect(page.getByText(/No matches/)).toBeVisible();
  await expect(page.locator(".pin")).toHaveCount(0);
});

test("zoom toward the cursor, pan, and return focus from a dialog", async ({
  page,
}) => {
  await openExample(page);
  await button(page, "Overlay").click();
  await button(page, "Zoom in").click();
  await expect(page.locator(".zoomv")).toHaveText("125%");
  await button(page, "Fit drawing").click();
  await expect(page.locator(".zoomv")).toHaveText("100%");
  // The point under the cursor stays put while the wheel zooms.
  await page.waitForTimeout(300);
  const pin = page.getByRole("button", { name: /Locate 3 .* on B/ });
  const at = (await pin.boundingBox())!;
  await page.mouse.move(at.x, at.y);
  await page.mouse.wheel(0, -400);
  await expect(page.locator(".zoomv")).not.toHaveText("100%");
  const zoomed = (await pin.boundingBox())!;
  expect(Math.abs(zoomed.x - at.x)).toBeLessThan(1.5);
  expect(Math.abs(zoomed.y - at.y)).toBeLessThan(1.5);
  expect(zoomed.width).toBeGreaterThan(at.width * 1.5);
  await page.mouse.move(at.x + 150, at.y + 150);
  await page.mouse.down();
  await page.mouse.move(at.x + 210, at.y + 170, { steps: 4 });
  await page.mouse.up();
  const panned = (await pin.boundingBox())!;
  // A drag pans even when it starts on a change box.
  expect(Math.round(panned.x - zoomed.x)).toBe(60);
  expect(Math.round(panned.y - zoomed.y)).toBe(20);
  await expect(page.locator("tr.sel")).toHaveCount(0);
  const opener = button(page, "Import");
  await opener.focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(button(page, "Close")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(opener).toBeFocused();
});

test("import both revisions, trace assemblies, correct and verify all downloads", async ({
  page,
}) => {
  await openExample(page);
  await importFiles(page, "Assembly review", "Fixture-A.pdf", "Fixture-B.pdf");
  await expect(tab(page, "Changes")).toContainText("10", { timeout: 10000 });
  await tab(page, "BOM").click();
  const child = row(page, "Dowel pin");
  await child.click({ timeout: 1800 });
  await expect(page.getByLabel("Properties")).toContainText(
    "3 · Locator assembly",
  );
  // Item 3.1 folds away under its parent.
  await button(page, "Item 3 sub-items").click();
  await expect(child).toHaveCount(0);
  await button(page, "Item 3 sub-items").click();
  await child.click();
  await expect(page.getByAltText("Original source region")).toBeVisible();
  await correct(page, {
    Qty: "12",
    Reviewer: "Demo engineer",
    Reason: "Traceability check",
  });
  await expect(child).toContainText("12");
  await expect(child).toContainText("Corrected");
  await page.reload();
  await expect(tab(page, "Changes")).toContainText("11");
  await tab(page, "History").click();
  await expect(row(page, "Demo engineer")).toContainText("Traceability check");
  await button(page, "Export report").click();
  for (const fmt of ["json", "csv", "html"]) {
    const download = page.waitForEvent("download");
    await page.getByRole("link", { name: new RegExp(fmt, "i") }).click();
    const file = await download;
    expect(file.suggestedFilename()).toBe("review." + fmt);
    const body = await (
      await import("node:fs/promises")
    ).readFile(await file.path(), "utf8");
    expect(body).toContain("Dowel pin");
    if (fmt === "json") {
      const d = JSON.parse(body);
      expect(d.comparison.changes).toHaveLength(7);
      const log = d.history[0];
      const sheet = d.sheets.find((s: any) => s.id === log.sheet);
      const part = sheet.records.find((r: any) => r.id === log.record);
      expect(part.box).toEqual(log.box);
      expect(part.fields.qty).toBe("12");
      expect(
        sheet.records.find((r: any) => r.id === part.parent).fields.name,
      ).toBe("Locator assembly");
    } else if (fmt === "csv")
      expect(body).toContain("3.1,Dowel pin,12,Hardened steel");
    else expect(body).toContain("Demo engineer");
  }
});

test("accept an uncertain reading as read and keep the audit trail", async ({
  page,
}) => {
  await openExample(page);
  await page.locator("#sheet").selectOption({ index: 1 });
  await tab(page, "Fields").click();
  const heading = row(page, "SECTION");
  await expect(heading).toContainText("Needs review");
  await heading.click();
  await button(page, "Mark confirmed").click();
  // Nothing is accepted without a name and a reason.
  await button(page, "Save confirmation").click();
  await expect(page.getByRole("alert")).toContainText("required");
  await page.getByLabel("Reviewer", { exact: true }).fill("R. Mehta");
  await page
    .getByLabel("Reason", { exact: true })
    .fill("Heading matches print");
  await button(page, "Save confirmation").click();
  await expect(heading).toContainText("Confirmed");
  await expect(heading).not.toContainText("Needs review");
  await expect(button(page, "Mark confirmed")).toHaveCount(0);
  await page.reload();
  await page.locator("#sheet").selectOption({ index: 1 });
  await tab(page, "Fields").click();
  await expect(heading).toContainText("Confirmed");
  await tab(page, "History").click();
  await expect(row(page, "Heading matches print")).toContainText(
    "Confirmed as read",
  );
});

test("attach a second source region to a record", async ({ page }) => {
  await openExample(page);
  await tab(page, "Fields").click();
  const part = row(page, "FP-120").first();
  await part.click();
  const boxes = await page.locator(".pin").count();
  await button(page, "Add source region").click();
  const paper = (await page.locator(".world").last().boundingBox())!;
  await page.mouse.move(
    paper.x + paper.width * 0.03,
    paper.y + paper.height * 0.04,
  );
  await page.mouse.down();
  await page.mouse.move(
    paper.x + paper.width * 0.1,
    paper.y + paper.height * 0.09,
    { steps: 3 },
  );
  await page.mouse.up();
  const props = page.getByLabel("Properties");
  const sign = async (action: string, reason: string) => {
    await page.getByLabel("Reviewer", { exact: true }).fill("R. Mehta");
    await page.getByLabel("Reason", { exact: true }).fill(reason);
    await button(page, action).click();
  };
  // The region is not kept until someone signs for it.
  await button(page, "Save source region").click();
  await expect(page.getByRole("alert")).toContainText("required");
  await sign("Save source region", "Part number repeats here");
  await expect(props).toContainText("Source 2");
  await expect(page.locator(".pin")).toHaveCount(boxes + 1);
  await page.reload();
  await tab(page, "Fields").click();
  await part.click();
  await expect(props).toContainText("Source 2");
  await expect(props.getByAltText(/Source region/)).toHaveCount(1);
  await button(page, "Remove source 2").click();
  // The form opens below the crops and must come into view by itself.
  await expect(button(page, "Remove source region")).toBeInViewport({
    ratio: 1,
  });
  await sign("Remove source region", "Wrong place");
  await expect(props).not.toContainText("Source 2");
  await expect(page.locator(".pin")).toHaveCount(boxes);
  await page.reload();
  await tab(page, "Fields").click();
  await part.click();
  await expect(props.getByAltText(/Source region/)).toHaveCount(0);
  await tab(page, "History").click();
  await expect(row(page, "Part number repeats here")).toContainText(
    "Source region added",
  );
  await expect(row(page, "Wrong place")).toContainText("Source region removed");
});

test("pinch with two fingers to zoom between them", async ({ browser }) => {
  const context = await browser.newContext({
    hasTouch: true,
    viewport: { width: 1180, height: 820 },
  });
  const page = await context.newPage();
  await openExample(page);
  await page.waitForTimeout(300);
  const pane = (await page.locator(".vp").last().boundingBox())!;
  const x = pane.x + pane.width / 2,
    y = pane.y + pane.height / 2;
  const pin = page.locator(".vp").last().locator(".pin").first();
  const before = (await pin.boundingBox())!;
  const cdp = await context.newCDPSession(page);
  const touch = (type: string, gap: number) =>
    cdp.send("Input.dispatchTouchEvent", {
      type: type as any,
      touchPoints:
        type === "touchEnd"
          ? []
          : [
              { x: x - gap, y, id: 0 },
              { x: x + gap, y, id: 1 },
            ],
    });
  await touch("touchStart", 40);
  for (const gap of [60, 80, 100, 120]) await touch("touchMove", gap);
  await touch("touchEnd", 0);
  await expect(page.locator(".zoomv")).toHaveText("300%");
  // The sheet grows away from the midpoint of the two fingers.
  const after = (await pin.boundingBox())!;
  expect((after.x - x) / (before.x - x)).toBeCloseTo(3, 1);
  expect((after.y - y) / (before.y - y)).toBeCloseTo(3, 1);
  await context.close();
});
