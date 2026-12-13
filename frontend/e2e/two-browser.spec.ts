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

async function openGameLibrary(page: Page) {
  await page.getByRole("button", { name: "Chat options" }).click();
  await page.getByRole("menuitem", { name: "Games" }).click();
  return page.getByRole("dialog", { name: "Pick a game" });
}

async function inviteGame(page: Page, name: string) {
  const library = await openGameLibrary(page);
  await library.getByRole("button", { name }).click();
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
      await expect(
        page.getByRole("button", { name: "End chat", exact: true }),
      ).toHaveCount(1);
      await expect(page.getByRole("button", { name: /Open games/ })).toHaveCount(
        1,
      );
    }

    // A single curated prompt sits above the composer until the first message.
    const suggestion = a.getByRole("group", { name: "Icebreaker suggestion" });
    await expect(suggestion).toBeVisible();
    await expect(suggestion.locator(".composer-suggestion-text")).not.toHaveText(
      "",
    );
    await expect(a.locator(".composer-games-badge")).toHaveText(
      /^\d{2}:\d{2}$/,
    );

    const body = `hello from the two-browser test ${suffix}`;
    await a.getByRole("textbox", { name: "Message" }).fill(body);
    await a.getByRole("button", { name: "Send message" }).click();
    await expect(b.getByRole("log")).toContainText(body);
    await expect(a.getByRole("log")).toContainText(body);
    await expect(
      a.getByRole("group", { name: "Icebreaker suggestion" }),
    ).toHaveCount(0);

    // Connect 4 is server-authoritative and lives inside the chat. The gamepad
    // beside the composer and the menu both open the same library. The invite
    // is accepted from the compact bar, then the host's first move reaches the
    // other browser.
    await a.getByRole("button", { name: /Open games/ }).click();
    const library = a.getByRole("dialog", { name: "Pick a game" });
    await library.getByRole("button", { name: "Connect 4" }).click();
    // The host waits in the compact invite bar; the full board only opens once
    // the other person accepts.
    await expect(
      a.getByText(`Connect 4 invite sent. Waiting for ${nameB}.`),
    ).toBeVisible();
    await expect(a.locator(".composer-games.is-live")).toBeVisible();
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

    // Close the board so the pair can open the second game. A board is
    // optional and closing it never touches the conversation.
    const boardLibrary = await openGameLibrary(a);
    await boardLibrary.getByRole("button", { name: "Open Connect 4" }).click();
    await a
      .getByRole("dialog")
      .getByRole("button", { name: "Leave game" })
      .click();
    await expect(a.getByText(/Connect 4 ·/)).toHaveCount(0);

    // Truth or Dare: the launcher sets a tone, both people vote on the format,
    // the guest chooses truth or dare first, the host gives the prompt, and the
    // answer stays inside the panel.
    await inviteGame(a, "Truth or Dare");
    await expect(
      a.getByRole("dialog", { name: "Set the mood" }),
    ).toBeVisible();
    await a.getByRole("radio", { name: /Playful/ }).click();
    await a.getByRole("button", { name: "Send invite" }).click();
    await expect(
      a.getByText(/Truth or Dare · Playful invite sent/),
    ).toBeVisible();
    await expect(
      b.getByText(`${nameA} invited you to Truth or Dare · Playful.`),
    ).toBeVisible();
    await b.getByRole("button", { name: "Accept" }).click();

    const todA = a.getByRole("dialog", {
      name: `Truth or Dare with ${nameB}`,
    });
    const todB = b.getByRole("dialog", {
      name: `Truth or Dare with ${nameA}`,
    });
    await expect(todA).toBeVisible();
    await expect(todB).toBeVisible();
    await expect(
      todA.getByText("How should this game play?"),
    ).toBeVisible();

    // Both votes match, so the curated deck wins immediately.
    await todB.getByRole("button", { name: /Curated deck/ }).click();
    await todA.getByRole("button", { name: /Curated deck/ }).click();
    await expect(
      todB.getByText("Your turn to choose", { exact: true }),
    ).toBeVisible();
    await expect(
      todA.getByRole("heading", {
        name: `${nameB} is choosing truth or dare`,
      }),
    ).toBeVisible();

    // The guest picks the kind; the host sees the choice and deals the cards.
    await todB.getByRole("button", { name: "Choose truth" }).click();
    await expect(
      todA.getByText("Your turn to give", { exact: true }),
    ).toBeVisible();
    await expect(todA.locator(".tod-option")).toHaveCount(3);
    await todA.locator(".tod-option").first().click();

    // The answer is typed inside the panel. The dialog must not auto-close on
    // either screen, and the transcript stays in the panel.
    await expect(
      todB.getByText("Answer here, in the panel"),
    ).toBeVisible();
    const answer = `my truth is snacks ${suffix}`;
    await todB.getByRole("textbox", { name: "Your answer" }).fill(answer);
    await todB.getByRole("button", { name: "Send answer" }).click();
    await expect(todA).toBeVisible();
    await expect(todB).toBeVisible();
    await expect(
      todA.getByText("Your turn to choose", { exact: true }),
    ).toBeVisible();
    await expect(
      todB.getByRole("heading", {
        name: `${nameA} is choosing truth or dare`,
      }),
    ).toBeVisible();
    await expect(todB.locator(".tod-history")).toContainText(answer);
    await expect(todA.locator(".tod-history")).toContainText(answer);
    await expect(todB.getByRole("button", { name: "End game" })).toBeVisible();

    // Closing the panel never touches the game. Report stays one tap from the
    // active chat, and the strip reopens the same round afterwards.
    await todA.getByRole("button", { name: "Close", exact: true }).click();
    await expect(todA).toHaveCount(0);
    await a.getByRole("button", { name: "Chat options" }).click();
    await a.getByRole("menuitem", { name: "Report a problem" }).click();
    await expect(
      a.getByRole("dialog", { name: "Report this chat" }),
    ).toBeVisible();
    await a.getByRole("button", { name: "Cancel" }).click();
    await expect(a.getByRole("dialog")).toHaveCount(0);
    await a.getByRole("button", { name: "Choose truth or dare" }).click();
    await expect(todA).toBeVisible();
    await expect(
      todA.getByText("Your turn to choose", { exact: true }),
    ).toBeVisible();

    // Close Truth or Dare so the pair can start the third game. The other
    // browser lands on the same erased recap, never a frozen prompt.
    await todA.getByRole("button", { name: "End game" }).click();
    await expect(todA).toHaveCount(0);
    await expect(
      todB.getByRole("button", { name: "Play again" }),
    ).toBeVisible();
    await todB.getByRole("button", { name: "Close", exact: true }).click();

    // Red Flag / Green Flag: both people read the same statement and lock a
    // private answer inside the panel. The partner only sees that an answer
    // arrived, never the choice. Six matching calls end at 100%.
    await inviteGame(a, "Red Flag / Green Flag");
    await expect(
      a.getByText(/Red Flag \/ Green Flag invite sent\. Waiting for/),
    ).toBeVisible();
    await expect(
      b.getByText(`${nameA} invited you to Red Flag / Green Flag.`),
    ).toBeVisible();
    await b.getByRole("button", { name: "Accept" }).click();

    const rgfA = a.getByRole("dialog", {
      name: `Red Flag / Green Flag with ${nameB}`,
    });
    const rgfB = b.getByRole("dialog", {
      name: `Red Flag / Green Flag with ${nameA}`,
    });
    await expect(rgfA).toBeVisible();
    await expect(rgfB).toBeVisible();
    await expect(rgfA.getByText("The statement")).toBeVisible();
    await expect(rgfB.getByText("The statement")).toBeVisible();

    for (let round = 1; round <= 6; round += 1) {
      await expect(
        rgfA.getByText(`Statement ${round} / 6`),
      ).toBeVisible();
      await expect(
        rgfB.getByText(`Statement ${round} / 6`),
      ).toBeVisible();
      // A locks first; B must not see which flag A chose.
      await rgfA.getByRole("button", { name: /Red flag/ }).click();
      await expect(rgfB.getByText("Locked in")).toBeVisible();
      await rgfB.getByRole("button", { name: /Red flag/ }).click();
    }

    await expect(rgfA.getByText("100%")).toBeVisible();
    await expect(rgfB.getByText("100%")).toBeVisible();
    await expect(rgfA.getByText("Same wavelength")).toBeVisible();
    await expect(rgfB.getByText("Same wavelength")).toBeVisible();
    await expect(
      rgfA.getByText("You both answered 6 of 6 statements and matched on 6."),
    ).toBeVisible();

    // Closing the reveal leaves a quiet recap strip; it reopens the result.
    await rgfA.getByRole("button", { name: "Close", exact: true }).click();
    await expect(rgfA).toHaveCount(0);
    await a.getByRole("button", { name: "View recap" }).click();
    await expect(rgfA.getByText("100%")).toBeVisible();
    await rgfA.getByRole("button", { name: "Close", exact: true }).click();

    await rgfB.getByRole("button", { name: "Close", exact: true }).click();

    // One Truth, Two Lies: both people write three statements at the same
    // time, the partner's set stays hidden until both are in, and each round
    // gives one guess at the other person's truth.
    await inviteGame(a, "One Truth, Two Lies");
    await expect(
      a.getByText(/One Truth, Two Lies invite sent\. Waiting for/),
    ).toBeVisible();
    await expect(
      b.getByText(`${nameA} invited you to One Truth, Two Lies.`),
    ).toBeVisible();
    await b.getByRole("button", { name: "Accept" }).click();

    const tlA = a.getByRole("dialog", {
      name: `One Truth, Two Lies with ${nameB}`,
    });
    const tlB = b.getByRole("dialog", {
      name: `One Truth, Two Lies with ${nameA}`,
    });
    await expect(tlA).toBeVisible();
    await expect(tlB).toBeVisible();

    const writeRound = async (round: number, truth: string, lieOne: string, lieTwo: string) => {
      await expect(tlA.getByText(`Round ${round} / 3`)).toBeVisible();
      await expect(tlB.getByText(`Round ${round} / 3`)).toBeVisible();
      // Empty boxes cannot be sent; the button stays disabled until all three
      // inputs have content.
      const submitA = tlA.getByRole("button", { name: "Lock in my three" });
      await expect(submitA).toBeDisabled();
      await tlA.getByLabel("Statement 1: truth").fill(truth);
      await tlA.getByLabel("Statement 2: lie").fill(lieOne);
      await tlA.getByLabel("Statement 3: lie").fill(lieTwo);
      await expect(submitA).toBeEnabled();
      await submitA.click();
      await expect(tlA.getByText("Your three are in.")).toBeVisible();
      // B only learns that the set arrived, never any of its text.
      await expect(tlB.getByText(`${nameA} is in`)).toBeVisible();
      await expect(tlB.getByText(truth)).toHaveCount(0);

      await tlB.getByLabel("Statement 1: truth").fill(`b truth ${round}`);
      await tlB.getByLabel("Statement 2: lie").fill(`b lie one ${round}`);
      await tlB.getByLabel("Statement 3: lie").fill(`b lie two ${round}`);
      await tlB.getByRole("button", { name: "Lock in my three" }).click();

      await expect(tlA.getByText("One of these is true. You get one guess.")).toBeVisible();
      await expect(tlB.getByText("One of these is true. You get one guess.")).toBeVisible();
      await tlA.locator(".tl-guess").first().click();
      await tlA.getByRole("button", { name: "Lock my guess" }).click();
      // B sees that a guess arrived, never which statement it was.
      await expect(tlB.getByText(`${nameA}: locked in`)).toBeVisible();
      await tlB.locator(".tl-guess").first().click();
      await tlB.getByRole("button", { name: "Lock my guess" }).click();
    };

    await writeRound(1, "I can juggle", "I hate tea", "I own a goat");
    await writeRound(2, "I speak Dutch", "I broke a piano", "I met a goat");
    await writeRound(3, "I collect stamps", "I ran a marathon", "I own a boat");

    await expect(tlA.getByText("Final score")).toBeVisible();
    await expect(tlB.getByText("out of 3")).toBeVisible();
    // The recap keeps the scoreline only; the statements are erased.
    await expect(tlA.getByText("I can juggle")).toHaveCount(0);
    await expect(tlA.getByText("I speak Dutch")).toHaveCount(0);

    await tlA.getByRole("button", { name: "Close", exact: true }).click();
    await expect(tlA).toHaveCount(0);
    await a.getByRole("button", { name: "View recap" }).click();
    await expect(tlA.getByText("Final score")).toBeVisible();
    await tlA.getByRole("button", { name: "Close", exact: true }).click();
    await tlB.getByRole("button", { name: "Close", exact: true }).click();

    // Never Have I Ever: a curated prompt is shown to both people, each answer
    // is private until both are locked in, then both reveal together and either
    // person can deal the next prompt. Three prompts keep the E2E short.
    await inviteGame(a, "Never Have I Ever");
    await expect(a.getByRole("dialog", { name: "Pick a vibe" })).toBeVisible();
    await a.getByRole("radio", { name: /Playful/ }).click();
    await a.getByRole("button", { name: "Send invite" }).click();
    await expect(
      a.getByText(/Never Have I Ever · Playful invite sent\. Waiting for/),
    ).toBeVisible();
    await expect(
      b.getByText(`${nameA} invited you to Never Have I Ever · Playful.`),
    ).toBeVisible();
    await b.getByRole("button", { name: "Accept" }).click();

    const nhieA = a.getByRole("dialog", {
      name: `Never Have I Ever with ${nameB}`,
    });
    const nhieB = b.getByRole("dialog", {
      name: `Never Have I Ever with ${nameA}`,
    });
    await expect(nhieA).toBeVisible();
    await expect(nhieB).toBeVisible();
    await expect(nhieA.locator(".nhie-prompt-kicker")).toHaveText(
      "Never have I ever",
    );
    await expect(nhieB.locator(".nhie-prompt-kicker")).toHaveText(
      "Never have I ever",
    );

    const nhieRound = async (
      round: number,
      aAnswer: RegExp,
      bAnswer: RegExp,
      result: string,
      nextBy: "a" | "b",
      final = false,
    ) => {
      await expect(
        nhieA.getByText(`Prompt ${round} / 3`),
      ).toBeVisible();
      await nhieA.getByRole("button", { name: aAnswer }).click();
      // B only sees that A answered, never which answer was chosen.
      await expect(nhieB.getByText(`${nameA}: locked in`)).toBeVisible();
      await nhieB.getByRole("button", { name: bAnswer }).click();
      await expect(nhieA.getByText(result)).toBeVisible();
      await expect(nhieB.getByText(result)).toBeVisible();
      const next = final
        ? nhieA.getByRole("button", { name: "See recap" })
        : (nextBy === "a" ? nhieA : nhieB).getByRole("button", {
            name: "Next prompt",
          });
      await next.click();
    };

    await nhieRound(1, /I have/, /Never have I/, "One of you has.", "a");
    await nhieRound(2, /I have/, /I have/, "Both of you have.", "b");
    await nhieRound(3, /Never have I/, /Never have I/, "Neither of you has.", "a", true);

    await expect(nhieA.getByText("No winner. Just a conversation.")).toBeVisible();
    await expect(nhieA.locator(".nhie-count.is-shared strong")).toHaveText("1");
    await expect(nhieA.locator(".nhie-count.is-split strong")).toHaveText("1");
    await expect(nhieA.locator(".nhie-count.is-never strong")).toHaveText("1");
    await expect(nhieA.locator(".nhie-count.is-missed strong")).toHaveText("0");

    // Closing the recap leaves a quiet strip and the shared history stays
    // reviewable; prompts and answers are erased from storage.
    await nhieA.getByRole("button", { name: "Close", exact: true }).click();
    await expect(nhieA).toHaveCount(0);
    await expect(
      a.getByText(/Never Have I Ever · 3 of 3 revealed/),
    ).toBeVisible();
    await a.getByRole("button", { name: "View recap" }).click();
    await expect(nhieA.getByText("No winner. Just a conversation.")).toBeVisible();
    await nhieA.getByRole("button", { name: "Close", exact: true }).click();
    await nhieB.getByRole("button", { name: "Close", exact: true }).click();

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

test("two people play a full Tic Tac Toe board", async ({ browser }) => {
  const contextA = await browser.newContext();
  const contextB = await browser.newContext();
  const a = await contextA.newPage();
  const b = await contextB.newPage();

  try {
    await startAs(a, nameA);
    await startAs(b, nameB);
    await expect(a.getByRole("log")).toBeVisible({ timeout: 30_000 });
    await expect(b.getByRole("log")).toBeVisible({ timeout: 30_000 });

    await inviteGame(a, "Tic Tac Toe");
    await expect(
      a.getByText(`Tic Tac Toe invite sent. Waiting for ${nameB}.`),
    ).toBeVisible();
    await expect(
      b.getByText(`${nameA} invited you to Tic Tac Toe.`),
    ).toBeVisible();
    await b.getByRole("button", { name: "Accept" }).click();

    const tttA = a.getByRole("dialog", {
      name: `Tic Tac Toe with ${nameB}`,
    });
    const tttB = b.getByRole("dialog", {
      name: `Tic Tac Toe with ${nameA}`,
    });
    await expect(tttA).toBeVisible();
    await expect(tttB).toBeVisible();
    await expect(tttA.getByText("Your turn. Draw your mark.")).toBeVisible();
    await expect(
      tttB.getByText(`${nameA} is taking their turn.`),
    ).toBeVisible();

    // The host draws X first. A mark appears on both screens and the turn
    // passes to the guest without either client sending a board.
    await tttA
      .getByRole("button", { name: /Row 1, column 1, empty, tap to draw/ })
      .click();
    await expect(
      tttB.getByRole("button", {
        name: `Row 1, column 1, ${nameA}'s X`,
      }),
    ).toBeVisible();
    await expect(tttB.getByText("Your turn. Draw your mark.")).toBeVisible();

    await tttB
      .getByRole("button", { name: /Row 2, column 1, empty, tap to draw/ })
      .click();
    await expect(
      tttA.getByRole("button", {
        name: `Row 2, column 1, ${nameB}'s O`,
      }),
    ).toBeVisible();

    await tttA
      .getByRole("button", { name: /Row 1, column 2, empty, tap to draw/ })
      .click();
    await tttB
      .getByRole("button", { name: /Row 2, column 2, empty, tap to draw/ })
      .click();
    await tttA
      .getByRole("button", { name: /Row 1, column 3, empty, tap to draw/ })
      .click();

    // Three X in the top row: the server closes the board and the winning line
    // is rendered on both sides. No client-side win can decide this.
    await expect(tttA.getByText("You won.")).toBeVisible();
    await expect(tttB.getByText(`${nameA} won.`)).toBeVisible();
    await expect(tttA.locator(".ttt-cell.is-winning")).toHaveCount(3);
    await expect(tttB.locator(".ttt-cell.is-winning")).toHaveCount(3);
    await expect(tttA.locator(".ttt-win-swipe path")).toHaveCount(1);

    // Closing the finished board leaves a quiet strip; the board reopens from
    // there without touching the conversation.
    await tttA.getByRole("button", { name: "Close", exact: true }).click();
    await expect(tttA).toHaveCount(0);
    await expect(
      a.getByText(/Tic Tac Toe · you won · 5 marks/),
    ).toBeVisible();
    await a.getByRole("button", { name: "View board" }).click();
    await expect(tttA.getByText("You won.")).toBeVisible();
    await tttA.getByRole("button", { name: "Close", exact: true }).click();
    await tttB.getByRole("button", { name: "Close", exact: true }).click();
  } finally {
    await contextA.close();
    await contextB.close();
  }
});
