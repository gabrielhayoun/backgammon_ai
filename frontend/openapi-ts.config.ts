import { defineConfig } from "@hey-api/openapi-ts";

// The TypeScript client of the wire contract (ADR-006, BG-25). `make gen-types` exports
// contracts/openapi.json from the server, then runs this generator on it (`npm run
// gen:api`); the output is committed and never edited by hand. `make check-types` sets
// GEN_API_INPUT and GEN_API_OUTPUT to generate from a fresh export into a temporary
// folder, and fails when the committed files differ. The generator's own --input and
// --output flags would replace the whole `output` object below, header included.
const input = process.env.GEN_API_INPUT ?? "../contracts/openapi.json";
const output = process.env.GEN_API_OUTPUT ?? "src/shared/api/generated";

export default defineConfig({
  input,
  output: {
    path: output,
    // The output depends on this file and the contract only, never on a tsconfig.
    tsConfigPath: null,
    header: (context) => [
      ...context.defaultValue,
      "// Regenerate it with `make gen-types`; never edit it by hand (ADR-006).",
    ],
  },
  plugins: [
    // The fetch client, bundled in the output: no runtime package.
    "@hey-api/client-fetch",
    // Types, with closed sets as unions of literals (TY109).
    "@hey-api/typescript",
    // Every response body is parsed with its Zod schema before a caller sees it (TY405).
    { name: "@hey-api/sdk", validator: { response: "zod" } },
    // A deadline may carry an offset, as RFC 3339 and Pydantic's AwareDatetime allow.
    { name: "zod", dates: { offset: true } },
    // Query options and keys for the reads, mutation options for the writes.
    "@tanstack/react-query",
  ],
});
