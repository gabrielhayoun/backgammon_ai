import { z } from "zod";

import { describeValue } from "./describe-value";
import { HEX_COLOR_SCHEMA } from "./hex-color";
import { formatThemePath } from "./theme-paths";

/** The version a {@link ThemeV1} declares in its `version` field. */
export const THEME_V1_VERSION = 1;

/** The longest theme name, counted after surrounding spaces are trimmed. */
export const THEME_NAME_MAX_LENGTH = 40;

/** The shapes a side's checkers can carry, so the sides differ by more than colour. */
export const MARKER_SHAPES = Object.freeze([
  "none",
  "dot",
  "ring",
  "cross",
  "diamond",
] as const);

/** The kinds of page background a theme can have. */
export const BACKGROUND_KINDS = Object.freeze([
  "solid",
  "gradient",
  "pattern",
  "image",
] as const);

/** The patterns a `pattern` background draws with CSS gradients. */
export const BACKGROUND_PATTERNS = Object.freeze(["dots", "grid", "stripes"] as const);

/** The built-in textures an `image` background tints with its colour. */
export const BACKGROUND_IMAGES = Object.freeze(["felt", "walnut"] as const);

/** The angles, in whole degrees, a gradient background accepts. */
export const GRADIENT_ANGLE = Object.freeze({ min: 0, max: 359 });

/** How many colours a gradient background has, evenly spaced. */
export const GRADIENT_STOP_COUNT = Object.freeze({ min: 2, max: 5 });

/** The tile sizes, in whole pixels, a pattern background accepts. */
export const PATTERN_SIZE = Object.freeze({ min: 4, max: 64 });

const MISSING = "is missing";
const UNKNOWN_FIELD = "is not a ThemeV1 field";

/** The parts of a Zod issue the error messages need. */
interface IssueInput {
  readonly code?: string;
  readonly input?: unknown;
}

function expected(what: string): (issue: IssueInput) => string {
  return (issue) =>
    issue.input === undefined
      ? MISSING
      : `expected ${what}, got ${describeValue(issue.input)}`;
}

function oneOf(values: readonly string[]): (issue: IssueInput) => string {
  return expected(`one of ${values.join(", ")}`);
}

function objectError(issue: IssueInput): string | undefined {
  // Unknown fields get their own issues in parseTheme; only a wrong type is phrased here.
  return issue.code === "invalid_type" ? expected("an object")(issue) : undefined;
}

function closedObject<const Shape extends Parameters<typeof z.strictObject>[0]>(
  shape: Shape,
) {
  return z.strictObject(shape, { error: objectError }).readonly();
}

function wholeNumber(
  what: string,
  bounds: { readonly min: number; readonly max: number },
) {
  const error = expected(
    `a whole number of ${what} from ${String(bounds.min)} to ${String(bounds.max)}`,
  );
  return z.int({ error }).min(bounds.min, { error }).max(bounds.max, { error });
}

const STOP_COUNT = `${String(GRADIENT_STOP_COUNT.min)} to ${String(GRADIENT_STOP_COUNT.max)} colours`;

function stopCountError(issue: IssueInput): string {
  // A list is described by its length, anything else by its value.
  return Array.isArray(issue.input)
    ? `expected ${STOP_COUNT}, got ${String(issue.input.length)}`
    : expected(STOP_COUNT)(issue);
}

const nameError = expected(
  `a name of 1 to ${String(THEME_NAME_MAX_LENGTH)} characters`,
);

const CHECKER_MARKER_SCHEMA = closedObject({
  shape: z.enum(MARKER_SHAPES, { error: oneOf(MARKER_SHAPES) }),
  color: HEX_COLOR_SCHEMA,
});

const CHECKER_COLOURS_SCHEMA = closedObject({
  fill: HEX_COLOR_SCHEMA,
  edge: HEX_COLOR_SCHEMA,
  marker: CHECKER_MARKER_SCHEMA,
});

const DIE_COLOURS_SCHEMA = closedObject({
  face: HEX_COLOR_SCHEMA,
  pip: HEX_COLOR_SCHEMA,
  edge: HEX_COLOR_SCHEMA,
});

const BACKGROUND_SCHEMA = z.discriminatedUnion(
  "kind",
  [
    closedObject({ kind: z.literal("solid"), color: HEX_COLOR_SCHEMA }),
    closedObject({
      kind: z.literal("gradient"),
      angle: wholeNumber("degrees", GRADIENT_ANGLE),
      stops: z
        .array(HEX_COLOR_SCHEMA, { error: stopCountError })
        .min(GRADIENT_STOP_COUNT.min, { error: stopCountError })
        .max(GRADIENT_STOP_COUNT.max, { error: stopCountError })
        .readonly(),
    }),
    closedObject({
      kind: z.literal("pattern"),
      pattern: z.enum(BACKGROUND_PATTERNS, { error: oneOf(BACKGROUND_PATTERNS) }),
      color: HEX_COLOR_SCHEMA,
      ink: HEX_COLOR_SCHEMA,
      size: wholeNumber("pixels", PATTERN_SIZE),
    }),
    closedObject({
      kind: z.literal("image"),
      image: z.enum(BACKGROUND_IMAGES, { error: oneOf(BACKGROUND_IMAGES) }),
      color: HEX_COLOR_SCHEMA,
    }),
  ],
  {
    error: (issue: IssueInput) => {
      if (issue.code === "invalid_type") {
        return expected("an object")(issue);
      }
      // No variant matches the discriminator: describe the `kind` that was found.
      const kind: unknown =
        typeof issue.input === "object" && issue.input !== null && "kind" in issue.input
          ? issue.input.kind
          : undefined;
      return oneOf(BACKGROUND_KINDS)({ input: kind });
    },
  },
);

/**
 * The versioned theme schema (ADR-008). Every object is closed, so an unknown field is an
 * error, and every colour is a {@link HexColor}. Parsing returns a deeply frozen theme.
 * Prefer {@link parseTheme}, which turns Zod's issues into {@link ThemeIssue}s.
 */
export const THEME_V1_SCHEMA = closedObject({
  version: z.literal(THEME_V1_VERSION, {
    error: expected(`version ${String(THEME_V1_VERSION)}`),
  }),
  name: z
    .string({ error: nameError })
    .trim()
    .min(1, { error: nameError })
    .max(THEME_NAME_MAX_LENGTH, { error: nameError }),
  ui: closedObject({
    surface: HEX_COLOR_SCHEMA,
    text: HEX_COLOR_SCHEMA,
    textMuted: HEX_COLOR_SCHEMA,
    accent: HEX_COLOR_SCHEMA,
    onAccent: HEX_COLOR_SCHEMA,
    border: HEX_COLOR_SCHEMA,
    focus: HEX_COLOR_SCHEMA,
  }),
  board: closedObject({
    frame: HEX_COLOR_SCHEMA,
    bed: HEX_COLOR_SCHEMA,
    bar: HEX_COLOR_SCHEMA,
    tray: HEX_COLOR_SCHEMA,
    highlight: HEX_COLOR_SCHEMA,
  }),
  points: closedObject({ odd: HEX_COLOR_SCHEMA, even: HEX_COLOR_SCHEMA }),
  checkers: closedObject({
    white: CHECKER_COLOURS_SCHEMA,
    black: CHECKER_COLOURS_SCHEMA,
  }),
  dice: closedObject({ white: DIE_COLOURS_SCHEMA, black: DIE_COLOURS_SCHEMA }),
  cube: closedObject({
    face: HEX_COLOR_SCHEMA,
    text: HEX_COLOR_SCHEMA,
    edge: HEX_COLOR_SCHEMA,
  }),
  background: BACKGROUND_SCHEMA,
});

/** A parsed, valid theme: deeply read-only, with lower-case hex colours. */
export type ThemeV1 = z.output<typeof THEME_V1_SCHEMA>;

/** A theme as JSON before parsing: colours are plain strings in any case. */
export type ThemeV1Input = z.input<typeof THEME_V1_SCHEMA>;

/** The page background of a theme: one of four kinds, told apart by `kind`. */
export type ThemeBackground = ThemeV1["background"];

/** One of the kinds of page background: `solid`, `gradient`, `pattern` or `image`. */
export type BackgroundKind = ThemeBackground["kind"];

/**
 * Tells whether a value names a kind of page background, such as a form field's value.
 *
 * @param value - Any value.
 * @returns `true` for `solid`, `gradient`, `pattern` and `image`.
 */
export function isBackgroundKind(value: unknown): value is BackgroundKind {
  return BACKGROUND_KINDS.some((kind) => kind === value);
}

/** A marker shape that a side's checkers carry; `none` draws nothing. */
export type MarkerShape = (typeof MARKER_SHAPES)[number];

/** A pattern a `pattern` background can draw. */
export type BackgroundPattern = (typeof BACKGROUND_PATTERNS)[number];

/** A built-in texture an `image` background can show. */
export type BackgroundImage = (typeof BACKGROUND_IMAGES)[number];

/** One problem found in a theme: the faulty field and what was wrong with it. */
export interface ThemeIssue {
  /** The field, such as `checkers.white.fill` or `background.stops[1]`; `theme` is the root. */
  readonly path: string;
  /** What was expected and what was found, or `is missing`, or `is not a ThemeV1 field`. */
  readonly message: string;
}

/** The outcome of {@link parseTheme}: the theme, or at least one issue. */
export type ThemeParseResult =
  | { readonly ok: true; readonly theme: ThemeV1 }
  | { readonly ok: false; readonly issues: readonly ThemeIssue[] };

function toThemeIssues(issue: z.core.$ZodIssue): readonly ThemeIssue[] {
  if (issue.code === "unrecognized_keys") {
    return issue.keys.map((key) => ({
      path: formatThemePath([...issue.path, key]),
      message: UNKNOWN_FIELD,
    }));
  }
  return [{ path: formatThemePath(issue.path), message: issue.message }];
}

function isFirstOccurrence(
  issue: ThemeIssue,
  index: number,
  issues: readonly ThemeIssue[],
): boolean {
  // Zod still runs the length checks of a list that is not a list, which repeats the
  // type issue; report each field and message once.
  return (
    issues.findIndex(
      (other) => other.path === issue.path && other.message === issue.message,
    ) === index
  );
}

/**
 * Parses untrusted data, such as an imported or stored theme, into a {@link ThemeV1}.
 *
 * @param input - Any value; typically parsed JSON.
 * @returns The frozen theme, or every issue found, each naming its field.
 */
export function parseTheme(input: unknown): ThemeParseResult {
  const result = THEME_V1_SCHEMA.safeParse(input);
  if (result.success) {
    return { ok: true, theme: result.data };
  }
  return {
    ok: false,
    issues: result.error.issues.flatMap(toThemeIssues).filter(isFirstOccurrence),
  };
}

/**
 * Formats an issue as one line, `<path>: <message>`.
 *
 * @param issue - An issue returned by {@link parseTheme}.
 * @returns The line to show in an error or a log.
 */
export function formatThemeIssue(issue: ThemeIssue): string {
  return `${issue.path}: ${issue.message}`;
}

/** Thrown by {@link parseThemeOrThrow} for a theme that must be valid but is not. */
export class InvalidThemeError extends Error {
  /** Where the theme came from, such as `preset midnight`. */
  readonly source: string;
  /** Every issue found, each naming its field. */
  readonly issues: readonly ThemeIssue[];

  constructor(source: string, issues: readonly ThemeIssue[]) {
    super(
      `${source} is not a valid ThemeV1: ${issues.map(formatThemeIssue).join("; ")}`,
    );
    this.name = "InvalidThemeError";
    this.source = source;
    this.issues = issues;
  }
}

/**
 * Parses a theme that must be valid, such as a built-in preset, so that a mistake fails
 * loudly where the theme is defined.
 *
 * @param input - The theme as JSON.
 * @param source - Where it comes from, for the error message.
 * @returns The frozen theme.
 * @throws InvalidThemeError naming the source and every faulty field.
 */
export function parseThemeOrThrow(input: unknown, source: string): ThemeV1 {
  const result = parseTheme(input);
  if (!result.ok) {
    throw new InvalidThemeError(source, result.issues);
  }
  return result.theme;
}
