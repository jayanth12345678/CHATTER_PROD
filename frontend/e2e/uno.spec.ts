import { expect, test, type Page } from "@playwright/test";

const suffix = Date.now().toString(36).slice(-5).toUpperCase();
const nameA = `UNO-A-${suffix}`;
const nameB = `UNO-B-${suffix}`;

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

async function act(page: Page): Promise<boolean> {
  const dialog = page.getByRole("dialog");
  if ((await dialog.count()) === 0) return false;

  const askingColor = dialog.locator(".uno-color-ask");
  if ((await askingColor.count()) > 0) {
    await askingColor
      .getByRole("button", { name: /^Choose (red|yellow|green|blue)$/ })
      .first()
      .click();
    return true;
  }

  const playable = dialog.locator(".uno-hand-card.is-playable:not([disabled])");
  if ((await playable.count()) > 0) {
    await playable.first().click();
    return true;
  }

  for (const name of ["Take the pile", "Draw a card", "Keep card & pass"]) {
    const button = dialog.getByRole("button", { name, exact: true });
    if ((await button.count()) > 0 && (await button.isEnabled())) {
      await button.click();
      return true;
    }
  }
  return false;
}

test("two browsers vote, play a full UNO hand, and land on the recap", async ({
  browser,
}) => {
  test.setTimeout(600_000);
  const contextA = await browser.newContext();
  const contextB = await browser.newContext();
  const a = await contextA.newPage();
  const b = await contextB.newPage();

  try {
    await startAs(a, nameA);
    // A is alone in the queue; the searching screen proves the quick start
    // queued rather than dropping into the lobby.
    await expect(a.getByRole("button", { name: "Cancel search" })).toBeVisible();
    await startAs(b, nameB);
    await expect(a.getByRole("log")).toBeVisible({ timeout: 30_000 });
    await expect(b.getByRole("log")).toBeVisible({ timeout: 30_000 });

    // Host opens the game library and sends the UNO invite. The compact strip
    // is enough for the guest to accept; nothing covers the chat yet.
    await a.getByRole("button", { name: "Chat options" }).click();
    await a.getByRole("menuitem", { name: "Games" }).click();
    await a
      .getByRole("dialog", { name: "Pick a game" })
      .getByRole("button", { name: "UNO" })
      .click();
    await expect(
      a.getByText(`UNO invite sent. Waiting for ${nameB}.`),
    ).toBeVisible();
    await expect(b.getByText(`${nameA} invited you to UNO.`)).toBeVisible();
    await b.getByRole("button", { name: "Accept" }).click();

    const unoA = a.getByRole("dialog", { name: `UNO with ${nameB}` });
    const unoB = b.getByRole("dialog", { name: `UNO with ${nameA}` });
    await expect(unoA).toBeVisible();
    await expect(unoB).toBeVisible();
    await expect(unoA.getByText("How should this table play?")).toBeVisible();

    // Both pick Basic. The server locks the mode and deals private hands.
    await unoA.getByRole("button", { name: /Basic/ }).click();
    await unoB.getByRole("button", { name: /Basic/ }).click();
    await expect(unoA.locator(".uno-hand-card")).toHaveCount(7);
    await expect(unoB.locator(".uno-hand-card")).toHaveCount(7);
    await expect(unoA.getByText("Your hand · 7 cards")).toBeVisible();
    await expect(unoB.getByText("Your hand · 7 cards")).toBeVisible();

    // Play legal cards, draw when stuck, choose a colour for wilds. Each page
    // only acts when it owns the turn, so the loop cannot race the server.
    let finished = false;
    for (let step = 0; step < 2000; step += 1) {
      const recap = unoA.getByRole("button", { name: "Play again" });
      if ((await recap.count()) > 0) {
        finished = true;
        break;
      }
      const actedA = await act(a);
      const actedB = await act(b);
      if (!actedA && !actedB) {
        await a.waitForTimeout(120);
      }
    }

    expect(finished).toBe(true);
    await expect(unoA.getByText(/You won\.|won\./)).toBeVisible();
    await expect(unoB.getByText(/You won\.|won\./)).toBeVisible();
    await expect(unoA.locator(".uno-recap-grid")).toBeVisible();
    await expect(unoB.locator(".uno-recap-grid")).toBeVisible();
    await expect(
      unoA.getByText("Counts only. Both hands and the play log were erased"),
    ).toBeVisible();

    // The winner can restart with a fresh invite; the partner accepts again.
    await unoA.getByRole("button", { name: "Play again" }).click();
    await expect(
      unoA.getByText(`Waiting for ${nameB} to accept`),
    ).toBeVisible();
    await expect(
      unoB.getByRole("button", { name: "Accept", exact: true }),
    ).toBeVisible();
    await unoB.getByRole("button", { name: "Accept", exact: true }).click();
    await expect(unoA.getByText("How should this table play?")).toBeVisible({
      timeout: 15_000,
    });
    await expect(unoB.getByText("How should this table play?")).toBeVisible({
      timeout: 15_000,
    });

    // The chat stays quiet: one options menu, one composer, safety one tap.
    await expect(a.getByRole("textbox", { name: "Message" })).toHaveCount(1);
    await expect(
      a.getByRole("button", { name: "Chat options" }),
    ).toHaveCount(1);
    await expect(
      a.getByRole("button", { name: "Open safety panel" }),
    ).toHaveCount(1);
  } finally {
    await contextA.close();
    await contextB.close();
  }
});
