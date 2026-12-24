import { z } from "zod";

// The fixture file lives outside `src`, where eslint-plugin-boundaries refuses imports, so
// it is loaded with Vite's glob import, as `golden-fixtures.ts` loads the goldens.
const fixtureFiles = import.meta.glob<unknown>(
  "../../../contracts/fixtures/protocol-messages.json",
  { eager: true, import: "default" },
);

/**
 * The golden protocol fixtures (BG-19) as decoded JSON: examples of every WebSocket
 * message, match event, decision kind and REST body, written by the server's mappers
 * from real engine states and shared with the backend's tests through
 * `contracts/fixtures/`. This loader is the only code in `src` that knows where the file
 * lives; production code never imports `src/fixtures`.
 */
export const RAW_PROTOCOL_FIXTURES: unknown = Object.values(fixtureFiles)[0];

/** One example: the value exactly as it travels, and the schema it validates against. */
export interface ProtocolFixture {
  /** Kebab-case and unique in the file, such as `decision-play`. */
  readonly id: string;
  /** What the example shows. */
  readonly description: string;
  /** The contract's name of the schema `value` validates against, such as `ServerMessage`. */
  readonly schema: string;
  /** The message or body; the generated schema named by `schema` reads it. */
  readonly value: unknown;
}

/** The fixture file (`contracts/README.md`, "Protocol message fixtures"). */
export interface ProtocolFixtureFile {
  readonly format: "backgammon-protocol-fixtures";
  readonly version: 1;
  /** The protocol version the messages belong to. */
  readonly protocol_version: number;
  readonly fixtures: readonly ProtocolFixture[];
}

// The file's own format, version 1; readers ignore the fields they do not know (`note`).
const PROTOCOL_FIXTURE_FILE = z.object({
  format: z.literal("backgammon-protocol-fixtures"),
  version: z.literal(1),
  protocol_version: z.int().positive(),
  fixtures: z
    .array(
      z.object({
        id: z.string().regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/),
        description: z.string().min(1),
        schema: z.string().min(1),
        value: z.unknown(),
      }),
    )
    .min(1),
});

function loadProtocolFixtures(): ProtocolFixtureFile {
  const result = PROTOCOL_FIXTURE_FILE.safeParse(RAW_PROTOCOL_FIXTURES);
  if (!result.success) {
    throw new Error(`Invalid protocol fixtures:\n${z.prettifyError(result.error)}`);
  }
  return result.data;
}

/** The golden protocol fixtures, checked and in file order. Importing this fails loudly on a bad file. */
export const PROTOCOL_FIXTURES: ProtocolFixtureFile = loadProtocolFixtures();
