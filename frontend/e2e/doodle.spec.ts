import { expect, test, type Page } from "@playwright/test";

const suffix = Date.now().toString(36).slice(-5).toUpperCase();
const nameA = `Doodle-A-${suffix}`;
const nameB = `Doodle-B-${suffix}`;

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

async function drawLine(page: Page) {
  const canvas = page.locator(".doodle-canvas");
  await canvas.scrollIntoViewIfNeeded();
  const box = await canvas.boundingBox();
  if (!box) throw new Error("Canvas has no box");
  const startX = box.x + box.width * 0.28;
  const startY = box.y + box.height * 0.62;
  const endX = box.x + box.width * 0.66;
  const endY = box.y + box.height * 0.34;
  await page.mouse.move(startX, startY);
  await page.mouse.down();
  await page.mouse.move((startX + endX) / 2, endY, { steps: 6 });
  await page.mouse.move(endX, endY, { steps: 6 });
  await page.mouse.up();
}

async function nextRound(page: Page, label: "Next round" | "See final scores") {
  await page.getByRole("button", { name: label }).click();
}

test("two people draw, guess and finish a full game", async ({ browser }) => {
  const contextA = await browser.newContext();
  const contextB = await browser.newContext();
  const a = await contextA.newPage();
  const b = await contextB.newPage();

  try {
    await startAs(a, nameA);
    await startAs(b, nameB);
    await expect(a.getByRole("log")).toBeVisible({ timeout: 30_000 });
    await expect(b.getByRole("log")).toBeVisible({ timeout: 30_000 });

    // The host invites from the quiet menu; the guest accepts from the strip.
    await a.getByRole("button", { name: "Chat options" }).click();
    await a.getByRole("menuitem", { name: "Games" }).click();
    await a
      .getByRole("dialog", { name: "Pick a game" })
      .getByRole("button", { name: "Guess the Drawing" })
      .click();
    await expect(
      a.getByText(`Guess the Drawing invite sent. Waiting for ${nameB}.`),
    ).toBeVisible();
    await expect(
      b.getByText(`${nameA} invited you to Guess the Drawing.`),
    ).toBeVisible();
    await b.getByRole("button", { name: "Accept" }).click();

    const doodleA = a.getByRole("dialog", { name: "Guess the Drawing" });
    const doodleB = b.getByRole("dialog", { name: "Guess the Drawing" });
    await expect(doodleA).toBeVisible();
    await expect(doodleB).toBeVisible();

    // The host draws first and only the host sees the secret word.
    const wordField = doodleA.locator(".doodle-word");
    await expect(wordField).toBeVisible();
    await expect.poll(async () => (await wordField.innerText()).trim()).not.toBe("…");
    const word = (await wordField.innerText()).trim();
    expect(word.length).toBeGreaterThan(1);
    await expect(doodleB.locator(".doodle-word")).toHaveCount(0);
    await expect(doodleB.locator(".doodle-hint")).toBeVisible();

    // A committed stroke is replayed on the partner's canvas by the server.
    await drawLine(a);
    await expect(a.locator('[data-strokes="1"]')).toBeVisible();
    await expect(b.locator('[data-strokes="1"]')).toBeVisible();

    // The guesser decides the round by typing the word; the server scores it.
    await doodleB.getByRole("textbox", { name: "Your guess" }).fill(word);
    await doodleB.getByRole("button", { name: "Guess" }).click();
    await expect(doodleB.locator(".doodle-reveal-word")).toHaveText(word);
    await expect(doodleA.locator(".doodle-reveal-word")).toHaveText(word);
    await expect(doodleB.getByText(/You guessed it for \d+ points\./)).toBeVisible();
    await nextRound(doodleA, "Next round");

    // Round 2 rotates the pen to the guest. Giving up reveals the word for
    // both people without awarding points.
    await expect(doodleA.getByText("Round 2 of 4")).toBeVisible();
    await expect(doodleB.locator(".doodle-word")).toBeVisible();
    await doodleB.getByRole("button", { name: "Give up" }).click();
    await expect(doodleA.getByText("The artist gave up")).toBeVisible();
    await expect(doodleB.getByText("The artist gave up")).toBeVisible();
    await nextRound(doodleB, "Next round");

    // Rounds 3 and 4 are skipped quickly so the recap proves the full lifecycle.
    await expect(doodleA.getByText("Round 3 of 4")).toBeVisible();
    await doodleA.getByRole("button", { name: "Give up" }).click();
    await nextRound(doodleA, "Next round");

    await expect(doodleB.getByText("Round 4 of 4")).toBeVisible();
    await doodleB.getByRole("button", { name: "Give up" }).click();
    await nextRound(doodleB, "See final scores");

    // B scored the only guessed round, so the guesser wins. The recap keeps
    // scores and round results but erases the secret words and the drawing.
    await expect(doodleB.getByText("You win the sketchbook.")).toBeVisible();
    await expect(
      doodleA.getByText(`${nameB} takes the sketchbook.`),
    ).toBeVisible();
    await expect(doodleA.getByText("Round by round")).toBeVisible();
    await expect(doodleA.locator(".doodle-reveal-word")).toHaveCount(0);
    await expect(doodleA.locator(".doodle-canvas")).toHaveCount(0);

    // Closing the recap leaves one quiet strip that can reopen the result.
    await doodleA.getByRole("button", { name: "Close dialog" }).click();
    await expect(doodleA).toHaveCount(0);
    await expect(
      a.getByText(new RegExp(`Guess the Drawing · ${nameB} won`)),
    ).toBeVisible();
    await a.getByRole("button", { name: "View results" }).click();
    await expect(doodleA.getByText(`${nameB} takes the sketchbook.`)).toBeVisible();

    // Safety stays one tap away once the game panel is closed.
    await expect(
      a.getByRole("button", { name: "Open safety panel" }),
    ).toBeVisible();
    await a.keyboard.press("Escape");
    await expect(doodleA).toHaveCount(0);
    await expect(
      a.getByRole("button", { name: "Open safety panel" }),
    ).toBeVisible();
  } finally {
    await contextA.close();
    await contextB.close();
  }
});
