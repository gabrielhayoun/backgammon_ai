// Base64 with the URL-safe alphabet and no padding (RFC 4648, section 5): the form of
// the payload in a theme link, which sits in a URL fragment as it is.
const ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
const SEXTET_BITS = 6;
const BYTE_BITS = 8;
const BYTE_MASK = 0xff;
const SEXTET_MASK = 0b111111;
// A last group of one character would carry fewer than eight bits: it cannot be data.
const LONE_CHARACTER = 1;
const GROUP_LENGTH = 4;

const SEXTET_OF = new Map(
  Array.from(ALPHABET, (character, index) => [character, index]),
);

/**
 * Writes bytes as URL-safe base64, without padding.
 *
 * @param bytes - Any bytes.
 * @returns Text of `A-Z`, `a-z`, `0-9`, `-` and `_`.
 */
export function encodeBase64Url(bytes: Uint8Array): string {
  let text = "";
  let buffer = 0;
  let bits = 0;
  for (const byte of bytes) {
    buffer = (buffer << BYTE_BITS) | byte;
    bits += BYTE_BITS;
    while (bits >= SEXTET_BITS) {
      bits -= SEXTET_BITS;
      text += ALPHABET.charAt((buffer >> bits) & SEXTET_MASK);
    }
    buffer &= (1 << bits) - 1;
  }
  if (bits > 0) {
    text += ALPHABET.charAt((buffer << (SEXTET_BITS - bits)) & SEXTET_MASK);
  }
  return text;
}

/**
 * Reads URL-safe base64 without padding.
 *
 * @param text - Text of `A-Z`, `a-z`, `0-9`, `-` and `_`.
 * @returns The bytes, or `null` when the text has another character, padding, or a
 *   length that no bytes encode to.
 */
export function decodeBase64Url(text: string): Uint8Array | null {
  if (text.length % GROUP_LENGTH === LONE_CHARACTER) {
    return null;
  }
  const bytes: number[] = [];
  let buffer = 0;
  let bits = 0;
  for (const character of text) {
    const sextet = SEXTET_OF.get(character);
    if (sextet === undefined) {
      return null;
    }
    buffer = (buffer << SEXTET_BITS) | sextet;
    bits += SEXTET_BITS;
    if (bits >= BYTE_BITS) {
      bits -= BYTE_BITS;
      bytes.push((buffer >> bits) & BYTE_MASK);
      buffer &= (1 << bits) - 1;
    }
  }
  return Uint8Array.from(bytes);
}
