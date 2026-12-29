import { test, expect, Page } from "@playwright/test";

test.beforeEach(({ page }) =>
  page.request.post("/api/login", {
    data: { email: "admin@gmail.com", password: "Admin@1234" },
  }),
);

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

test("keep a tab picked while the project list is still loading", async ({
  page,
}) => {
  await openExample(page);
  await page.route("**/api/projects", async (route) => {
    await new Promise((done) => setTimeout(done, 1000));
    await route.continue();
  });
  await page.reload();
  await tab(page, "BOM").click();
  await expect(row(page, "Socket cap screw").first()).toBeVisible();
  await expect(tab(page, "BOM")).toHaveAttribute("aria-selected", "true");
});

test("single input and optional model", async ({ page }) => {
  await page.goto("/");
  await importFiles(page, "Check single", "Fixture-A.pdf");
  await expect(tab(page, "Fields")).toHaveAttribute("aria-selected", "true");
  await expect(tab(page, "Changes")).toHaveCount(0);
  await expect(row(page, "FP-120").first()).toContainText("Vector");
  await button(page, "3D").click();
  await page.getByLabel("STEP file").setInputFiles("../samples/Plate-B.step");
  await expect(page.getByText(/120 × 60 × 10 mm · 1 solid/)).toBeVisible();
});

test("STEP revisions are compared and open in 3D", async ({ page }) => {
  await page.goto("/");
  await importFiles(page, "Plate model", "Plate-A.step", "Plate-B.step");
  await expect(row(page, "Moved").first()).toBeVisible({ timeout: 20000 });
  await button(page, "3D").click();
  const dialog = page.getByRole("dialog", { name: "3D model" });
  await expect(dialog.getByRole("status")).toContainText(
    "120 × 60 × 10 mm · 1 solid",
  );
  await expect(dialog.locator("canvas")).toBeVisible();
  const first = await dialog.getByRole("status").textContent();
  await dialog.getByRole("button", { name: "Revision B" }).click();
  await expect(dialog.getByRole("status")).not.toHaveText(first!);
  await expect(
    dialog.getByRole("button", { name: "Revision B" }),
  ).toHaveAttribute("aria-pressed", "true");
});

test("confirm pairing and register translated overlay", async ({ page }) => {
  test.setTimeout(120000);
  await page.goto("/");
  await importFiles(page, "Shift control", "Scan-A.png", "Shifted.png");
  await expect(page.getByText("No changes detected")).toBeVisible({
    timeout: 90000,
  });
  await button(page, "Overlay").click();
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
  await expect(row(page, "FP-120").first()).toBeVisible({ timeout: 20000 });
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
  await expect(page.getByLabel("Projects", { exact: true })).toHaveValue(
    "Assembly review",
    { timeout: 20000 },
  );
  await expect(page.getByText("4 of 4 sheets read")).toBeVisible({
    timeout: 20000,
  });
  await expect(tab(page, "Changes")).toContainText("10", { timeout: 10000 });
  await tab(page, "BOM").click();
  const child = row(page, "Dowel pin");
  await child.click({ timeout: 1800 });
  await expect(page.getByLabel("Properties")).toContainText(
    "3 · Locator assembly",
  );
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
  await context.request.post("/api/login", {
    data: { email: "admin@gmail.com", password: "Admin@1234" },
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
  const after = (await pin.boundingBox())!;
  expect((after.x - x) / (before.x - x)).toBeCloseTo(3, 1);
  expect((after.y - y) / (before.y - y)).toBeCloseTo(3, 1);
  await context.close();
});
test("selected buttons stay blue under the pointer", async ({ page }) => {
  await page.goto("/");
  for (const name of ["Split", "Boxes"]) {
    const button = page.getByRole("button", { name, exact: true });
    await expect(button).toHaveAttribute("aria-pressed", "true");
    await button.hover();
    await expect(button).toHaveCSS("background-color", "rgb(8, 74, 140)");
    await expect(button).toHaveCSS("color", "rgb(255, 255, 255)");
  }
});
test("ask before sending to the cloud in the app's own dialog", async ({
  page,
}) => {
  await page.route("**/api/health", (route) =>
    route.fulfill({ json: { ocr: true, jobs: {}, vision_configured: true } }),
  );
  const sent: string[] = [];
  await page.route(/\/assist$|\/api\/vision\//, (route) => {
    sent.push(route.request().url());
    return route.fulfill({ json: { state: "done", text: "6" } });
  });
  let native = 0;
  page.on("dialog", (d) => {
    native++;
    return d.dismiss();
  });
  await openExample(page);
  const box = page.getByLabel("Cloud readings for regions that need review");
  const dialog = page.getByRole("dialog", { name: "Send to Gemini" });
  await box.click();
  await expect(dialog).toContainText("crops of uncertain regions");
  await page.screenshot({ path: "../.work/cloud-dialog.png" });
  await button(page, "Cancel").click();
  await expect(dialog).toHaveCount(0);
  await expect(box).toBeFocused();
  await box.click();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  expect(sent).toHaveLength(0);
  await box.click();
  await button(page, "Send").click();
  await expect(dialog).toHaveCount(0);
  await expect.poll(() => sent.length).toBe(1);
  await tab(page, "BOM").click();
  await row(page, "Socket cap screw").click();
  await button(page, "Correct value").click();
  await button(page, "Suggest from crop · cloud").click();
  await expect(dialog).toContainText("only the selected region");
  await button(page, "Send").click();
  await expect.poll(() => sent.length).toBe(2);
  await expect(page.getByText(/Unverified · 6/)).toBeVisible();
  expect(native).toBe(0);
});
test("review and correct with the mouse only", async ({ page }) => {
  await openExample(page);
  await expect(button(page, "Evidence")).toBeDisabled();
  await expect(button(page, "Correct")).toBeDisabled();
  await expect(button(page, "Clear selection")).toBeDisabled();
  await button(page, "Next row").click();
  await expect(page.locator("tr.sel")).toContainText("Removed");
  await button(page, "Next row").click();
  await expect(page.locator("tr.sel")).toContainText("Moved");
  await button(page, "Previous row").click();
  await expect(page.locator("tr.sel")).toContainText("Removed");
  await button(page, "Evidence").click();
  await expect(page.locator(".zoomv")).not.toHaveText("100%");
  await tab(page, "BOM").click();
  await row(page, "Socket cap screw").click();
  await button(page, "Correct").click();
  await expect(button(page, "Save correction")).toBeVisible();
  await button(page, "Cancel edit").click();
  await expect(button(page, "Save correction")).toHaveCount(0);
  await page.screenshot({ path: "../.work/mouse-controls.png" });
  await button(page, "Clear selection").click();
  await expect(page.locator("tr.sel")).toHaveCount(0);
  await page.setViewportSize({ width: 900, height: 800 });
  const box = (await button(page, "Clear selection").boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(900);
  await page.screenshot({ path: "../.work/mouse-controls-900.png" });
});
test("keep a dialog opened before the projects load", async ({ page }) => {
  let release = () => {};
  const held = new Promise<void>((r) => (release = r));
  await page.route("**/api/projects", async (route) => {
    await held;
    await route.continue();
  });
  await page.goto("/");
  await button(page, "Import").click();
  release();
  await expect(page.locator("tr.row").first()).toBeAttached({ timeout: 10000 });
  await expect(page.getByRole("dialog")).toBeVisible();
});
test("right-click and the actions column reach every row action", async ({
  page,
}) => {
  const menu = page.getByRole("menu");
  const item = (name: string) =>
    menu.getByRole("menuitem", { name, exact: true });
  await openExample(page);
  await row(page, /DetectedMoved/).click({ button: "right" });
  await expect(page.locator("tr.sel")).toContainText("Moved");
  await expect(item("Correct value")).toBeDisabled();
  await item("Show evidence").click();
  await expect(menu).toHaveCount(0);
  await expect(page.locator(".zoomv")).not.toHaveText("100%");
  await page
    .locator(".vp")
    .first()
    .click({ button: "right", position: { x: 5, y: 5 } });
  await page.screenshot({ path: "../.work/menu-sheet.png" });
  await item("Fit drawing").click();
  await expect(page.locator(".zoomv")).toHaveText("100%");
  await page
    .getByRole("button", { name: /Locate 3 .* on B/ })
    .click({ button: "right" });
  await expect(page.locator("tr.sel")).toContainText("upper middle");
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  await expect(page.locator("tr.sel")).toHaveCount(1);
  await tab(page, "BOM").click();
  await row(page, "Dowel pin")
    .getByRole("button", { name: /^Actions for/ })
    .click();
  const box = (await menu.boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(1440);
  expect(box.y + box.height).toBeLessThanOrEqual(900);
  await page.screenshot({ path: "../.work/menu-row.png" });
  await item("Correct value").click();
  await expect(page.getByLabel("Name", { exact: true })).toHaveValue(
    "Dowel pin",
  );
  await page.getByLabel("Reason", { exact: true }).fill("Draft");
  await row(page, "Locator assembly")
    .getByRole("button", { name: /^Correct / })
    .click();
  await expect(page.getByLabel("Name", { exact: true })).toHaveValue(
    "Locator assembly",
  );
  await expect(page.getByLabel("Reason", { exact: true })).toHaveValue("");
  await button(page, "Cancel").click();
  await row(page, "Dowel pin").click({ button: "right" });
  await item("Add source region").click();
  await expect(page.locator(".region-pick")).toHaveCount(1);
  await page.locator(".vp").last().click({ button: "right" });
  await item("Cancel drawing").click();
  await expect(page.locator(".region-pick")).toHaveCount(0);
});
test("motion marks saves and evidence, and respects reduced motion", async ({
  page,
}) => {
  await openExample(page);
  await page.evaluate(() => {
    const seen = ((window as any).seen = [] as string[]);
    const on = (e: any) =>
      seen.push((e.animationName || e.propertyName) + " " + e.target.className);
    document.addEventListener("animationstart", on);
    document.addEventListener("transitionrun", on);
  });
  const seen = () => page.evaluate(() => (window as any).seen.join("\n"));
  await tab(page, "BOM").click();
  await row(page, "Dowel pin").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Show evidence" }).click();
  expect(
    await page.locator(".pin.sel").evaluate((e) => e.getAnimations().length),
  ).toBeGreaterThan(0);
  await correct(page, { Qty: "3", Reviewer: "R. Mehta", Reason: "Checked" });
  await expect.poll(seen).toContain("saved ");
  expect(await seen()).toContain("transform menu");
  await expect(page.locator("tr.saved")).toHaveCount(0);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.evaluate(() => ((window as any).seen.length = 0));
  await button(page, "Import").click();
  await expect.poll(seen).toContain("opacity shade");
  expect(await seen()).not.toContain("transform");
});

test("correct a second change of the same record while its form is open", async ({
  page,
}) => {
  await page.goto("/");
  await importFiles(page, "Two changes", "Fixture-A.pdf", "Fixture-B.pdf");
  await expect(page.getByLabel("Projects", { exact: true })).toHaveValue(
    "Two changes",
  );
  await expect(tab(page, "Changes")).toContainText("10", { timeout: 15000 });
  await row(page, "Socket cap screw").click();
  await correct(page, {
    Material: "Brass",
    Reviewer: "R. Mehta",
    Reason: "Printed on the sheet",
  });
  await expect(tab(page, "Changes")).toContainText("11");
  const screws = row(page, "Socket cap screw");
  await expect(screws).toHaveCount(2);
  for (const n of [0, 1]) {
    await screws
      .nth(n)
      .getByRole("button", { name: /^Correct / })
      .click();
    await expect(screws.nth(n)).toHaveAttribute("aria-selected", "true");
    await expect(button(page, "Save correction")).toBeVisible();
  }
});

test("name limits, retries and unread sheets as they are", async ({ page }) => {
  await page.goto("/");
  await importFiles(page, "Reading states", "Fixture-A.pdf", "Fixture-B.pdf");
  await expect(page.getByLabel("Projects", { exact: true })).toHaveValue(
    "Reading states",
  );
  await expect(tab(page, "Changes")).toContainText("10", { timeout: 15000 });
  let state: Record<string, any> = {};
  await page.route(/\/api\/projects\/Reading%20states$/, async (route) => {
    const response = await route.fetch(),
      data = await response.json();
    for (const s of data.sheets) {
      Object.assign(s, state);
      for (const r of s.records)
        if (r.fields.text === "Ø12 ±0.05")
          r.detail = { ...r.detail, upper: -0.1, lower: -0.2 };
        else if (r.fields.text === "120")
          r.detail = { ...r.detail, upper: 120, lower: null };
    }
    await route.fulfill({ response, json: data });
  });
  const limits = page.locator("dt", { hasText: "Limits" }).locator("+ dd");
  await page.reload();
  await expect(tab(page, "Changes")).toContainText("10");
  await tab(page, "Fields").click();
  await row(page, "Ø12 ±0.05").click();
  await expect(limits).toHaveText("Ø 12 -0.1 -0.2");
  await row(page, /120/).filter({ hasText: "dimension" }).first().click();
  await expect(limits).toHaveText(/^max 120/);

  state = { state: "running", attempt: 2, retry_in: 0 };
  await page.reload();
  await expect(page.locator(".status .warn")).toContainText(
    "is being read, attempt 2 of 3",
  );
  await expect(button(page, "Export report")).toBeDisabled();
  await page.locator("#gridwrap").focus();
  await page.keyboard.press("e");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  state = { state: "queued", attempt: 1, retry_in: 4 };
  await expect(page.locator(".status .warn")).toContainText(
    "retrying in 4 s, attempt 2 of 3",
  );

  state = { state: "failed", attempt: 3, retry_in: 0, error: "Stopped" };
  await page.reload();
  await expect(page.locator(".notice").first()).toContainText(
    "could not be read after 3 attempts",
  );
  await tab(page, "Fields").click();
  await expect(page.locator("#gridwrap")).toContainText("could not be read");
  await expect(page.locator("#gridwrap")).not.toContainText("being read");
});

test("never show a guessed sheet pair while the server pairs sheets", async ({
  page,
}) => {
  await page.goto("/");
  await importFiles(page, "Slow pairing", "Fixture-A.pdf", "Fixture-B.pdf");
  await expect(page.getByLabel("Projects", { exact: true })).toHaveValue(
    "Slow pairing",
  );
  await expect(tab(page, "Changes")).toContainText("10", { timeout: 15000 });
  let release = () => {};
  const held = new Promise<void>((done) => (release = done));
  await page.route("**/changes", async (route) => {
    await held;
    await route.continue();
  });
  await page.reload();
  await tab(page, "Fields").click();
  await expect(page.locator(".status")).toContainText("4 of 4 sheets read");
  await expect(page.locator("tr.row")).toHaveCount(0);
  await expect(tab(page, "Changes")).toBeVisible();
  release();
  await row(page, "FP-120").first().click();
  await expect(page.getByLabel("Properties")).toContainText(
    "Fixture-B.pdf · page 2",
  );
  await page.unroute("**/changes");
  await page.route("**/changes", (route) => route.fulfill({ status: 500 }));
  await page.reload();
  await expect(page.locator(".world")).toHaveCount(2);
});

test("switch between light and dark and keep the choice", async ({ page }) => {
  await page.goto("/");
  const root = page.locator("html"),
    paper = page.locator(".sheet").first();
  await expect(root).toHaveAttribute("data-theme", "light");
  await button(page, "Switch to dark theme").click();
  await expect(root).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("body")).toHaveCSS(
    "background-color",
    "rgb(38, 44, 52)",
  );
  await expect(paper).toHaveCSS("background-color", "rgb(255, 255, 255)");
  await page.reload();
  await expect(root).toHaveAttribute("data-theme", "dark");
  await button(page, "Switch to light theme").click();
  await expect(root).toHaveAttribute("data-theme", "light");
  await page.reload();
  await expect(button(page, "Switch to dark theme")).toBeVisible();
});
