import { expect, type Locator, type Page } from "@playwright/test";

// How the stack suite (BG-30) plays: through what a person perceives, never through the
// app's internals (TY740). Every name below is one the game room shows: the board's
// buttons say which checker can move (`, can move`) and where it can go (`, highlighted`),
// the action bar says what the decision asks. The driver reads the legal moves the page
// offers and takes the first; it never assumes a roll and never knows a rule (spec Q003,
// Q004).

/** How a new game is set up on the play page. */
export interface NewGame {
  /**
   * The Random bot, the first of the ladder and the one the page chooses until told
   * otherwise (BG-68), or two players on this device.
   */
  readonly opponent?: "random" | "hot-seat";
  /** The match's length in points; the form's own default (5) when left out. */
  readonly points?: number;
}

/** A side, as the room names it. */
export type Side = "White" | "Black";

/** The most steps a turn can take: four moves of a double, each perhaps with a choice. */
const MOST_STEPS_IN_A_TURN = 12;

/**
 * The most rolls in a row that can leave no move to make. Such a roll is rare (a checker
 * on the bar against a closed board, or a blocked prime), and it passes the turn.
 */
const MOST_ROLLS_FOR_A_PLAY = 12;

/**
 * Opens the play page and starts a game with the form's choices.
 *
 * @param page - A fresh page.
 * @param game - The choices; a match of 5 points against the first bot (Random) by
 *   default. The button is off until the bots are listed, which the click waits for.
 * @returns The game room that opened.
 */
export async function startGame(page: Page, game: NewGame = {}): Promise<GameRoom> {
  await page.goto("/play");
  if (game.opponent === "hot-seat") {
    await page.getByRole("radio", { name: /hot-seat/ }).check();
  }
  if (game.points !== undefined) {
    await page
      .getByRole("spinbutton", { name: "Points to win" })
      .fill(String(game.points));
  }
  await page.getByRole("button", { name: "Start the game" }).click();
  const room = new GameRoom(page);
  await expect(room.title).toBeVisible();
  return room;
}

/** The three levels of a resignation, as the action bar names them. */
export type ResignLevel = "single game" | "gammon" | "backgammon";

/**
 * The game room of a page, and what a person does in it: roll, move checkers, confirm,
 * resign. Its locators find things by role and name; its actions wait for what they need,
 * so a test reads as a story.
 */
export class GameRoom {
  readonly page: Page;

  constructor(page: Page) {
    this.page = page;
  }

  /** The room's title, such as `5-point match: Guest 7F3A (White) against Random (Black)`. */
  get title(): Locator {
    return this.page.getByRole("heading", { level: 1, name: /match|Money game/ });
  }

  /** The board's accessible layer. */
  get board(): Locator {
    return this.page.getByRole("group", { name: "Backgammon board" });
  }

  /** The score line, such as `Score: White 0, Black 3, playing to 5`. */
  get score(): Locator {
    return this.page.getByText(/^Score: White \d+, Black \d+/);
  }

  /** The connection's status line in the header. */
  get connection(): Locator {
    return this.page.getByRole("status", { name: "Connection" });
  }

  /** The line under the board that says what the last event did. */
  get lastMove(): Locator {
    return this.page.getByRole("status", { name: "Last move" });
  }

  /** The match's events, oldest first, in the moves tab. */
  get moves(): Locator {
    return this.page.getByRole("tabpanel", { name: "Moves" }).getByRole("listitem");
  }

  /** The decision's prompt, in the action bar. */
  get decision(): Locator {
    return this.page.getByRole("region", { name: "Your decision" });
  }

  /**
   * Reads which side the decision is for from its prompt, such as `White to play: roll
   * the dice.`
   *
   * @returns `White` or `Black`.
   */
  async whoseTurn(): Promise<Side> {
    const prompt = this.decision.getByText(/^(White|Black) to play/);
    await expect(prompt).toBeVisible();
    return (await prompt.textContent())?.startsWith("White") === true
      ? "White"
      : "Black";
  }

  /** The player card of a side, which carries the "To play" badge while it must decide. */
  playerCard(side: Side): Locator {
    return this.page.getByRole("listitem", { name: new RegExp(`^${side}: `) });
  }

  /** The dice on the board, such as `White's dice: 6 and 4`. */
  get dice(): Locator {
    return this.board.getByRole("img", { name: /'s dice: / });
  }

  /** The Roll button, while it can be pressed. */
  get roll(): Locator {
    return this.page.getByRole("button", { name: "Roll the dice", disabled: false });
  }

  /** The Confirm button, while a complete play can be sent. */
  get confirm(): Locator {
    return this.page.getByRole("button", { name: "Confirm the play", disabled: false });
  }

  /** The Confirm button, enabled or not: it is there while a play is pending. */
  get confirmShown(): Locator {
    return this.page.getByRole("button", { name: "Confirm the play" });
  }

  /** The checkers that can be picked up now. */
  get movable(): Locator {
    return this.board.getByRole("button", { name: /, can move/ });
  }

  /** The places the picked-up checker can go to. */
  get destinations(): Locator {
    return this.board.getByRole("button", { name: /, highlighted$/ });
  }

  /** The question that asks which way to go, when two routes end differently. */
  get routeChoice(): Locator {
    return this.page.getByRole("group", { name: /^Choose how to move from/ });
  }

  /**
   * What the person can do while a play is pending: confirm it, pick up a checker, or
   * choose a route. Several may show at once (a choice opens beside the movable
   * checkers), so it names the first.
   */
  get nextStepOfThePlay(): Locator {
    return this.confirm.or(this.movable.first()).or(this.routeChoice).first();
  }

  /** The button that starts a game in hot-seat, where the person says when to begin. */
  get startNextGame(): Locator {
    return this.page.getByRole("button", {
      name: "Start the next game",
      disabled: false,
    });
  }

  /** The button that takes a double the other side offered. */
  get takeTheDouble(): Locator {
    return this.page.getByRole("button", { name: "Take the double", disabled: false });
  }

  /**
   * What the person can do next: roll, pick up a checker, choose a route, confirm, start
   * the game, or answer a double.
   */
  get somethingToDo(): Locator {
    return this.roll
      .or(this.confirm)
      .or(this.movable.first())
      .or(this.routeChoice)
      .or(this.startNextGame)
      .or(this.takeTheDouble);
  }

  /** The events that say a side rolled, in the moves tab. */
  get rolls(): Locator {
    return this.moves.filter({ hasText: / rolled \d and \d\.$/ });
  }

  /**
   * The events that say a side could not move. The server passes a turn by itself when a
   * roll allows no move, so no play decision follows such a roll.
   */
  get passes(): Locator {
    return this.moves.filter({ hasText: / cannot move\.$/ });
  }

  /** The line that says the match is over, and who won it. */
  get matchResult(): Locator {
    return this.page.getByText(/ won the match, \d+ to \d+\.$/);
  }

  /**
   * Waits until the room is ready to be played: it is connected and the person has
   * something to do.
   */
  async untilPlayable(): Promise<void> {
    await expect(this.connection).toHaveText("Connected.");
    await expect(this.somethingToDo.first()).toBeVisible();
  }

  /** Starts the game in hot-seat, and waits until the server has rolled the opening. */
  async startTheGame(): Promise<void> {
    await this.startNextGame.click();
    await expect(this.startNextGame).toBeHidden();
  }

  /** Presses Roll, and waits until the server's roll is in the moves tab. */
  async rollTheDice(): Promise<void> {
    const rollsBefore = await this.rolls.count();
    await this.roll.click();
    await expect.poll(() => this.rolls.count()).toBeGreaterThan(rollsBefore);
  }

  /**
   * Waits for what a roll leads to: a play to make, or, when the roll allowed no move,
   * the pass of the turn. It plays and confirms the first, and leaves the second be.
   *
   * @param passesBefore - How many passes the moves tab listed before the roll.
   */
  async playWhatWasRolled(passesBefore: number): Promise<void> {
    await expect(
      this.nextStepOfThePlay.or(this.passes.nth(passesBefore)),
    ).toBeVisible();
    if ((await this.passes.count()) > passesBefore) {
      return;
    }
    await this.makeThePlay();
    await this.confirmThePlay();
  }

  /**
   * Plays the pending play: picks up a checker and puts it down, as often as the page
   * offers a move, choosing the first route when it asks, until a complete play can be
   * confirmed. It leaves the play unconfirmed.
   */
  async makeThePlay(): Promise<void> {
    for (let step = 0; step < MOST_STEPS_IN_A_TURN; step += 1) {
      await expect(this.nextStepOfThePlay).toBeVisible();
      if (await this.confirm.isVisible()) {
        return;
      }
      if (await this.routeChoice.isVisible()) {
        await this.routeChoice.getByRole("button").first().click();
      } else {
        await this.movable.first().click();
        await this.destinations.first().click();
      }
    }
    await expect(this.confirm).toBeVisible();
  }

  /**
   * Presses Confirm, and waits until the server has taken the play: the button has
   * left, or, when the next decision is a play again, it can no longer be pressed and
   * the play is in the moves tab. That happens when a game ends, by this play or by the
   * bot's reply, and the guest opens the next one: the Confirm button is on the page the
   * whole time (found by the manual 5-point match of BG-46: the stall that BG-30's plan
   * left unexplained).
   */
  async confirmThePlay(): Promise<void> {
    const eventsBefore = await this.moves.count();
    await this.confirm.click();
    await expect
      .poll(async () => {
        if (await this.confirm.isVisible()) {
          return false;
        }
        return (
          (await this.confirmShown.isHidden()) ||
          (await this.moves.count()) > eventsBefore
        );
      })
      .toBe(true);
  }

  /**
   * Waits until there is something to do, and takes a double if that is what is offered:
   * these tests never turn the cube, but a bot may.
   */
  async takeADoubleIfOffered(): Promise<void> {
    await expect(this.somethingToDo.first()).toBeVisible();
    if (await this.takeTheDouble.isVisible()) {
      await this.takeTheDouble.click();
      await expect(this.takeTheDouble).toBeHidden();
      await expect(this.somethingToDo.first()).toBeVisible();
    }
  }

  /**
   * Plays one whole turn for the side to act: rolls unless the dice are already rolled
   * (an opening roll), moves, and confirms. A roll that allows no move passes the turn
   * and there is nothing to confirm. It returns once the server has answered.
   */
  async playATurn(): Promise<void> {
    await this.takeADoubleIfOffered();
    const passesBefore = await this.passes.count();
    if (await this.roll.isVisible()) {
      await this.rollTheDice();
    }
    await this.playWhatWasRolled(passesBefore);
  }

  /**
   * Plays turns until the Roll button is offered with no play pending, which is where
   * a bot's reply leaves the person; the opening roll may have left a play to make first.
   */
  async untilRollIsOffered(): Promise<void> {
    await this.takeADoubleIfOffered();
    if (!(await this.roll.isVisible())) {
      await this.makeThePlay();
      await this.confirmThePlay();
      await expect(this.roll).toBeVisible();
    }
  }

  /**
   * Rolls until a roll leaves a play to make, and stops there with the play pending:
   * the state a test needs for a reconnect, a selection or a scan. A roll that allows no
   * move passes the turn, so it rolls again after the bot's reply.
   */
  async rollForAPlay(): Promise<void> {
    for (let roll = 0; roll < MOST_ROLLS_FOR_A_PLAY; roll += 1) {
      await this.untilRollIsOffered();
      const passesBefore = await this.passes.count();
      await this.rollTheDice();
      await expect(
        this.nextStepOfThePlay.or(this.passes.nth(passesBefore)),
      ).toBeVisible();
      if ((await this.passes.count()) === passesBefore) {
        return;
      }
    }
    throw new Error(`No roll in ${String(MOST_ROLLS_FOR_A_PLAY)} left a move to make.`);
  }

  /**
   * Resigns the game at a level, from the action bar.
   *
   * @param level - What the resignation concedes.
   */
  async resign(level: ResignLevel): Promise<void> {
    await this.page.getByRole("button", { name: "Resign", exact: true }).click();
    await this.page
      .getByRole("group", { name: "Resign levels" })
      .getByRole("button", { name: `Resign a ${level}` })
      .click();
  }

  /** Accepts a resignation that the other side of a hot-seat game offered. */
  async acceptTheResignation(): Promise<void> {
    await this.page.getByRole("button", { name: "Accept the resignation" }).click();
  }
}
