import { test, expect } from "@playwright/test";

// Runs on WebKit with phone and tablet profiles: touch input, mobile viewport and device pixel ratio.
test("review a change and sign a confirmation by touch", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  // Earlier runs may have signed the flagged reading. Start from the untouched example.
  await page.getByRole("button", { name: "Import", exact: true }).tap();
  await page.getByRole("button", { name: "Load fresh example" }).tap();
  const changes = page.getByRole("tab", { name: /^Changes/ });
  await expect(changes).toContainText("10", { timeout: 15000 });
  const fits = () =>
    page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    );
  expect(await fits()).toBe(true);
  await expect
    .poll(() =>
      page
        .locator(".ink img")
        .evaluateAll(
          (i) => i.length > 0 && i.every((x: any) => x.naturalWidth > 0),
        ),
    )
    .toBe(true);

  await page
    .locator("tr.row")
    .filter({ hasText: /DetectedMoved/ })
    .tap();
  const props = page.getByLabel("Properties");
  await expect(props.locator("figure")).toHaveCount(2);
  await page.getByRole("button", { name: "Overlay", exact: true }).tap();
  await page.getByRole("button", { name: "Zoom in", exact: true }).tap();
  await expect(page.locator(".zoomv")).toHaveText("125%");

  // One finger drags the sheet.
  const box = page.locator(".vp .pin").first();
  await box.scrollIntoViewIfNeeded();
  const at = (await box.boundingBox())!;
  const pane = (await page.locator(".vp").first().boundingBox())!;
  const x = pane.x + pane.width / 2,
    y = pane.y + pane.height * 0.3;
  await page
    .locator(".vp")
    .first()
    .evaluate(
      (el, [x, y]) => {
        const fire = (type: string, dx: number) =>
          el.dispatchEvent(
            new PointerEvent(type, {
              pointerId: 7,
              pointerType: "touch",
              isPrimary: true,
              bubbles: true,
              clientX: x + dx,
              clientY: y,
            }),
          );
        fire("pointerdown", 0);
        for (const dx of [10, 20, 30, 40]) fire("pointermove", dx);
        fire("pointerup", 40);
      },
      [x, y],
    );
  await expect
    .poll(async () => Math.round((await box.boundingBox())!.x - at.x))
    .toBe(40);

  // Every control a finger must hit is at least 24 px in both directions.
  const small = await page
    .locator(
      "header button, header select, .tab, .acts button, .tools button, .hints button, .act button",
    )
    .evaluateAll((els) =>
      els
        .filter((e) => (e as HTMLElement).offsetParent)
        .map((e) => [e.textContent, e.getBoundingClientRect()] as const)
        .filter(([, r]) => r.width < 24 || r.height < 24)
        .map(([t]) => t),
    );
  expect(small).toEqual([]);

  await page.locator("#sheet").selectOption({ index: 1 });
  await page.getByRole("tab", { name: /^Fields/ }).tap();
  await page.locator("tr.row").filter({ hasText: "SECTION" }).tap();
  await page.getByRole("button", { name: "Mark confirmed" }).tap();
  await page.getByRole("button", { name: "Save confirmation" }).tap();
  await expect(page.getByRole("alert")).toContainText("required");
  const reviewer = page.getByLabel("Reviewer", { exact: true });
  await reviewer.fill("R. Mehta");
  // Text below 16 px makes iOS zoom the page when a field takes focus.
  expect(
    await reviewer.evaluate((e) => parseFloat(getComputedStyle(e).fontSize)),
  ).toBeGreaterThanOrEqual(16);
  await page.getByRole("button", { name: "Cancel", exact: true }).tap();
  expect(await fits()).toBe(true);
  expect(errors).toEqual([]);
});
