import { test, expect } from "@playwright/test";

test("sign in is checked by the server", async ({ page }) => {
  await page.goto("/");
  const email = page.getByLabel("Email");
  const password = page.getByLabel("Password");
  const submit = page.getByRole("button", { name: "Sign in" });
  await expect(email).toBeFocused();
  await expect(page.getByRole("button", { name: "Import" })).toHaveCount(0);
  await email.fill("admin@gmail.com");
  await password.fill("wrong");
  await submit.click();
  await expect(page.getByRole("alert")).toHaveText(
    "Email or password is incorrect.",
  );
  await password.fill("Admin@1234");
  await password.press("Enter");
  await expect(
    page.getByRole("button", { name: "Import", exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Import", exact: true }),
  ).toBeVisible();
  await page.context().clearCookies();
  await page.reload();
  await expect(email).toBeVisible();
});
