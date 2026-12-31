import { chromium, expect } from "@playwright/test";

const browser = await chromium.launch({ channel: "msedge", headless: true });
const url = process.env.TEST_URL;
if (!url || !["127.0.0.1", "localhost"].includes(new URL(url).hostname)) {
  await browser.close();
  throw Error("Set TEST_URL to an isolated local test server.");
}
async function scenario(name, run) {
  const page = await browser.newPage();
  page.setDefaultTimeout(6000);
  try {
    await page.goto(url);
    const send = async (text) => {
      await page.getByLabel("Message").fill(text);
      await page.getByRole("button", { name: "Send", exact: true }).click();
      await expect(page.locator(".user").last()).toHaveText(text);
    };
    await run(page, send);
    console.log("PASS", name);
  } finally {
    await page.context().close();
  }
}

try {
  for (const [reason, team] of [
    ["it stopped working", "product support"],
    ["I didn't receive the parcel", "logistics"],
  ]) {
    await scenario(team, async (page, send) => {
      await send("I want to return an item");
      await send("ORD-1001");
      await send(reason);
      await expect(page.locator("dialog")).toContainText(
        "Create one ticket for " + team,
      );
      await page.getByRole("button", { name: "Approve", exact: true }).click();
      await expect(page.getByText("1 TICKET", { exact: true })).toBeVisible();
      await expect(page.locator("tbody tr").first()).toContainText("delivered");
      await expect(page.getByRole("button", { name: /Refunds/ })).toContainText(
        "2",
      );
    });
  }
  await scenario("withdraw and switch", async (page, send) => {
    await send("Refund ORD-1001 changed mind");
    await page.keyboard.press("Escape");
    await send("Actually cancel the refund");
    await expect(
      page.getByText("Request cleared. No action taken."),
    ).toBeVisible();
    await expect(page.getByText("Review refund", { exact: true })).toHaveCount(
      0,
    );
    await send("What is the Premium refund threshold?");
    await expect(
      page
        .locator(".claim")
        .filter({ hasText: "day 21" })
        .locator(".source")
        .first(),
    ).toHaveText("Refund Addendum §1.1");
    await send("How do I get a refund on digital downloads?");
    await expect(page.locator("dialog")).toContainText("I don't know");
    await page.getByRole("button", { name: "Cancel", exact: true }).click();
    await expect(page.locator(".answer").last().locator(".trace")).toHaveCount(
      0,
    );
  });
  await scenario("overdue delivery", async (page, send) => {
    await send("When should ORD-1015 arrive?");
    await expect(page.locator("dialog")).toContainText("2026-12-17");
    await expect(page.locator("dialog")).toContainText("logistics");
  });
  await scenario(
    "small screen approval and nested evidence",
    async (page, send) => {
      await page.setViewportSize({ width: 320, height: 480 });
      await send("I want to return ORD-1002.");
      await send(
        "Actually, I meant ORD-1001. I changed my mind about keeping it.",
      );
      const dialog = page.getByRole("dialog", { name: "Approve refund?" });
      await expect(dialog).toContainText("4,500");
      await expect(dialog).toContainText("500.00");
      await expect(
        dialog.getByRole("button", { name: "Approve", exact: true }),
      ).toBeInViewport();
      expect(await dialog.evaluate((d) => d.scrollWidth <= d.clientWidth)).toBe(
        true,
      );
      await page.keyboard.press("Tab");
      await expect(dialog.locator(".source").first()).toBeFocused();
      await page.keyboard.press("Enter");
      await expect(page.locator("dialog")).toHaveCount(2);
      await page.keyboard.press("Escape");
      await expect(page.locator("dialog")).toHaveCount(1);
      await page.keyboard.press("Escape");
      await expect(page.locator("dialog")).toHaveCount(0);
      await page.getByText("Review refund", { exact: true }).click();
      await dialog.getByText("Approve", { exact: true }).click();
      await expect(page.locator("tbody tr").first()).toContainText("refunded");
      await page.getByRole("button", { name: /Refunds/ }).click();
      await expect(page.locator("tbody tr")).toHaveCount(3);
      await expect(page.locator("tbody tr").first()).toContainText("4,500.00");
      await page.getByLabel("Search the ledger").fill("absent");
      await page.getByText("Clear search").click();
      await expect(page.locator("tbody tr")).toHaveCount(3);
    },
  );
  await scenario(
    "independent policy, scrolling and sources",
    async (page, send) => {
      await page.setViewportSize({ width: 360, height: 640 });
      await send("Compare Standard and Enterprise returns on day 35");
      await send(
        "Explain the return windows and restocking fees for Standard, Premium and Enterprise customers, including all applicable exceptions and policy sources.",
      );
      const answer = page.locator(".answer").last();
      await expect(answer).toContainText("day 21");
      await expect(answer).not.toContainText("35");
      const sources = await answer.locator(".source").allTextContents();
      expect(new Set(sources).size).toEqual(sources.length);
      expect(sources.length).toBeGreaterThan(10);
      expect(
        await page.locator(".feed").evaluate((f) => {
          const y =
            Array.from(f.querySelectorAll(".answer"))
              .at(-1)
              .getBoundingClientRect().top - f.getBoundingClientRect().top;
          return y >= 0 && y < 30 && f.scrollWidth <= f.clientWidth;
        }),
      ).toBe(true);
      await send("Can I refund loyalty points?");
      await expect(page.locator("dialog p").first()).toHaveText(
        "Can I refund loyalty points?",
      );
      await page.keyboard.press("Escape");
    },
  );
  await scenario("busy state and duplicate submit", async (page) => {
    const message = page.getByLabel("Message");
    let calls = 0;
    let release;
    const wait = new Promise((resolve) => {
      release = resolve;
    });
    await page.route("**/api/chat", async (route) => {
      calls++;
      await wait;
      await route.continue();
    });
    await message.fill("Look up ORD-1001");
    await page.locator("form").evaluate((form) => {
      form.requestSubmit();
      form.requestSubmit();
    });
    await expect(page.getByText("Checking records…")).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Send", exact: true }),
    ).toBeDisabled();
    await expect(page.getByRole("switch")).toBeDisabled();
    await expect(
      page.getByRole("button", { name: "Standard refund" }),
    ).toBeDisabled();
    release();
    await expect(page.locator(".user")).toHaveCount(1);
    await expect(page.getByRole("switch")).toBeEnabled();
    expect(calls).toBe(1);
  });
  await scenario("failed request and retry", async (page, send) => {
    await page.route("**/api/chat", (route) => route.fulfill({ status: 503 }), {
      times: 1,
    });
    await page.getByLabel("Message").fill("Look up ORD-9999");
    await page.getByLabel("Message").press("Enter");
    await expect(page.getByRole("alert")).toContainText("unavailable");
    await expect(page.getByRole("switch")).toBeEnabled();
    await expect(page.getByLabel("Message")).toHaveValue("Look up ORD-9999");
    await send("Look up ORD-9999");
    await expect(page.locator(".answer").last()).toContainText(
      "Order not found",
    );
    await send("ORD-1001");
    await expect(page.locator(".answer").last()).toContainText(
      "Studio headphones",
    );
    await expect(page.getByRole("alert")).toHaveCount(0);
  });
} finally {
  await browser.close();
}
