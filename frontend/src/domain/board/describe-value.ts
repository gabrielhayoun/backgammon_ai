/**
 * Describes an unexpected value for a validation message, so the message shows what was
 * found: numbers and booleans as written, strings quoted, and other values by kind.
 *
 * @param value - The value that failed validation.
 * @returns A short, human-readable description.
 */
export function describeValue(value: unknown): string {
  if (value === undefined) {
    return "nothing";
  }
  if (value === null) {
    return "null";
  }
  if (Array.isArray(value)) {
    return "an array";
  }
  if (typeof value === "string") {
    return JSON.stringify(value);
  }
  if (
    typeof value === "number" ||
    typeof value === "boolean" ||
    typeof value === "bigint"
  ) {
    return String(value);
  }
  return `a value of type ${typeof value}`;
}
