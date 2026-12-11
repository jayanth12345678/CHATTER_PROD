import { expect, test, type Page } from "@playwright/test";

const suffix = Date.now().toString(36).slice(-5).toUpperCase();
const nameA = `E2E-A-${suffix}`;
const nameB = `E2E-B-${suffix}`;

async function startAs(page: Page, name: string) {
  await page.goto("/chat?start=1");
  await expect(
    page.getByRole("heading", { name: "Pick a name. Start talking." }),
  ).toBeVisible();
  await page.locator(".name-field input").fill(name);
  const checks = page.locator(".gate-quick-checks input[type=checkbox]");
  await expect(checks).toHaveCount(2);
  await checks.nth(0).check();
  await checks.nth(1).check();
  await page.getByRole("button", { name: "Start chatting" }).click();
}

test("two anonymous people match, chat, play, and end safely", async ({
  browser,
}) => {
  const contextA = await browser.newContext();
  const contextB = await browser.newContext();
  const a = await contextA.newPage();
  const b = await contextB.newPage();

  try {
    await startAs(a, nameA);
    // A is alone in the queue at this point. Seeing the searching screen proves
    // the quick-start flag really queued them instead of dropping to a lobby.
    await expect(a.getByRole("button", { name: "Cancel search" })).toBeVisible();

    await startAs(b, nameB);

    await expect(a.getByRole("log")).toBeVisible({ timeout: 30_000 });
    await expect(b.getByRole("log")).toBeVisible({ timeout: 30_000 });

    // The active chat must stay one header, one menu, one composer.
    for (const page of [a, b]) {
      await expect(page.getByRole("button", { name: "Chat options" })).toHaveCount(
        1,
      );
      await expect(
        page.getByRole("button", { name: "Open safety panel" }),
      ).toHaveCount(1);
      await expect(page.getByRole("textbox", { name: "Message" })).toHaveCount(
        1,
      );
    }

    const body = `hello from the two-browser test ${suffix}`;
    await a.getByRole("textbox", { name: "Message" }).fill(body);
    await a.getByRole("button", { name: "Send message" }).click();
    await expect(b.getByRole("log")).toContainText(body);
    await expect(a.getByRole("log")).toContainText(body);

    // Connect 4 is server-authoritative and lives inside the chat. The invite
    // is accepted from the compact bar, then the host's first move reaches the
    // other browser.
    await a.getByRole("button", { name: "Chat options" }).click();
    await a.getByRole("menuitem", { name: "Play Connect 4" }).click();
    // The host waits in the compact invite bar; the full board only opens once
    // the other person accepts.
    await expect(
      a.getByText(`Connect 4 invite sent. Waiting for ${nameB}.`),
    ).toBeVisible();
    await expect(b.getByText(`${nameA} invited you to Connect 4.`)).toBeVisible();
    await b.getByRole("button", { name: "Accept" }).click();
    await expect(
      b.getByRole("dialog", { name: `Connect 4 with ${nameA}` }),
    ).toBeVisible();
    await expect(
      a.getByRole("dialog", { name: `Connect 4 with ${nameB}` }),
    ).toBeVisible();

    await a
      .getByRole("dialog")
      .getByRole("button", { name: "Column 4", exact: true })
      .last()
      .click();
    await expect(
      b
        .getByRole("dialog")
        .getByRole("button", { name: `Column 4, ${nameA}'s disc` }),
    ).toHaveCount(1);

    await a
      .getByRole("dialog")
      .getByRole("button", { name: "Close", exact: true })
      .click();
    await b
      .getByRole("dialog")
      .getByRole("button", { name: "Close", exact: true })
      .click();

    // Report stays one tap from the active chat; opening it must not send
    // anything, and cancel returns to the conversation.
    await a.getByRole("button", { name: "Chat options" }).click();
    await a.getByRole("menuitem", { name: "Report a problem" }).click();
    await expect(
      a.getByRole("dialog", { name: "Report this chat" }),
    ).toBeVisible();
    await a.getByRole("button", { name: "Cancel" }).click();
    await expect(a.getByRole("dialog")).toHaveCount(0);

    // Ending is explicit and both people see the same result.
    await b.getByRole("button", { name: "Chat options" }).click();
    await b.getByRole("menuitem", { name: "End chat" }).click();
    await expect(
      b.getByRole("dialog", { name: "End this chat?" }),
    ).toBeVisible();
    await b
      .getByRole("dialog")
      .getByRole("button", { name: "End chat" })
      .click();
    await expect(a.getByRole("button", { name: "Meet someone new" })).toBeVisible();
    await expect(b.getByRole("button", { name: "Meet someone new" })).toBeVisible();
  } finally {
    await contextA.close();
    await contextB.close();
  }
});
