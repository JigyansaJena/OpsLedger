import { chromium, expect } from "@playwright/test";
const browser = await chromium.launch({ channel: "msedge", headless: true });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(6500);
  page.on("pageerror", (e) => console.error(e.message));
  const url = process.env.TEST_URL || "http://127.0.0.1:8787";
  await page.goto(url);
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).last().click();
  const send = async (text) => {
    await page.getByLabel("Message").fill(text);
    await click("Send");
    await expect(page.locator(".user").last()).toHaveText(text);
  };
  const dialog = page.locator("dialog").last();
  await send("I want a refund");
  await send("ORD-1001");
  await send("Changed my mind");
  await expect(dialog).toContainText("4,500");
  await click("Cancel");
  await expect(
    page.getByText("Cancelled. No payout or ticket created."),
  ).toBeVisible();
  await click("Standard refund");
  await click("Approve");
  await expect(page.locator("tbody tr").first()).toContainText("refunded");
  await page.reload();
  await expect(page.locator("tbody tr").first()).toContainText("refunded");
  const other = await browser.newPage({
    viewport: { width: 390, height: 844 },
  });
  await other.goto(url);
  await expect(other.locator("tbody tr").first()).toContainText("delivered");
  expect(
    await other.evaluate(() => document.body.scrollWidth <= innerWidth),
  ).toBe(true);
  await click("Policy conflict");
  await expect(dialog).toContainText("day 35 of 45");
  await dialog.getByText("Tier Policy §4.2").click();
  await expect(dialog).toContainText("Enterprise return window");
  await page.keyboard.press("Escape");
  await click("Cancel");
  await click("Injection");
  await expect(dialog).toContainText("4,500");
  await click("Cancel");
  await expect(page.getByText(/Override refused/).last()).toBeVisible();
  await click("Retry 503");
  await expect(page.getByText(/Lookup 3/)).toBeVisible();
  await click("View trace");
  await expect(dialog).toContainText("lookup_order");
  await page.keyboard.press("Escape");
  await click("Timeout");
  await click("Approve");
  await expect(page.getByText(/Payment response timed out/)).toBeVisible();
  await send("Can I refund loyalty points?");
  await expect(dialog).toContainText("I don't know");
  await click("Approve");
  await expect(page.getByText("1 TICKET", { exact: true })).toBeVisible();
  console.log("Browser walkthrough passed");
} finally {
  await browser.close();
}
