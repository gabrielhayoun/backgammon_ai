/**
 * Helpers for tests that change plain JSON values (such as a theme before parsing)
 * without mutating them: each returns a new value and copies only the containers on the
 * path.
 */

/** A path into a JSON value: object keys and array indexes. */
export type JsonPath = readonly (string | number)[];

type JsonObject = Readonly<Record<string, unknown>>;

function isJsonArray(value: unknown): value is readonly unknown[] {
  return Array.isArray(value);
}

function isJsonObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function childOf(container: unknown, key: string | number): unknown {
  if (isJsonArray(container)) {
    return container[Number(key)];
  }
  if (isJsonObject(container)) {
    return container[String(key)];
  }
  throw new TypeError(`Cannot step into ${JSON.stringify(container)}.`);
}

function withChild(container: unknown, key: string | number, child: unknown): unknown {
  if (isJsonArray(container)) {
    return container.map((item, index) => (index === Number(key) ? child : item));
  }
  return { ...(isJsonObject(container) ? container : {}), [String(key)]: child };
}

function withoutChild(container: unknown, key: string | number): unknown {
  if (!isJsonObject(container)) {
    throw new TypeError("removeAt removes object fields, not array items.");
  }
  return Object.fromEntries(
    Object.entries(container).filter(([name]) => name !== String(key)),
  );
}

function update(
  value: unknown,
  path: JsonPath,
  atLeaf: (container: unknown, key: string | number) => unknown,
): unknown {
  const [key, ...rest] = path;
  if (key === undefined) {
    throw new RangeError("A JSON path needs at least one key.");
  }
  if (rest.length === 0) {
    return atLeaf(value, key);
  }
  return withChild(value, key, update(childOf(value, key), rest, atLeaf));
}

/**
 * Replaces the value at a path.
 *
 * @param value - A JSON value, left unchanged.
 * @param path - Where to write; every step but the last must exist.
 * @param replacement - The new value.
 * @returns A copy of `value` with `replacement` at `path`.
 */
export function replaceAt(
  value: unknown,
  path: JsonPath,
  replacement: unknown,
): unknown {
  return update(value, path, (container, key) =>
    withChild(container, key, replacement),
  );
}

/**
 * Removes the field at a path.
 *
 * @param value - A JSON value, left unchanged.
 * @param path - The field to remove; its parent must be an object.
 * @returns A copy of `value` without the field.
 */
export function removeAt(value: unknown, path: JsonPath): unknown {
  return update(value, path, withoutChild);
}

/**
 * Reads the value at a path.
 *
 * @param value - A JSON value.
 * @param path - Where to read; every step but the last must exist.
 * @returns The value found there, or `undefined` for a missing last step.
 */
export function readAt(value: unknown, path: JsonPath): unknown {
  return path.reduce<unknown>(childOf, value);
}

/**
 * Lists the paths of every string leaf of a JSON value that matches a pattern, in
 * document order.
 *
 * @param value - A JSON value.
 * @param pattern - What the strings must match.
 * @returns The paths, each as a list of keys and indexes.
 */
export function findStringPaths(value: unknown, pattern: RegExp): readonly JsonPath[] {
  if (typeof value === "string") {
    return pattern.test(value) ? [[]] : [];
  }
  const entries: readonly (readonly [string | number, unknown])[] = isJsonArray(value)
    ? value.map((item, index) => [index, item] as const)
    : isJsonObject(value)
      ? Object.entries(value)
      : [];
  return entries.flatMap(([key, child]) =>
    findStringPaths(child, pattern).map((rest) => [key, ...rest]),
  );
}
